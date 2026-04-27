"""
播客语音转文字提取器
使用 OpenAI Whisper API 进行语音识别
"""
import re
import hashlib
import time
import tempfile
import os
import subprocess
import json
import uuid
from typing import Optional
from .base import BaseExtractor, VideoInfo

import feedparser
import requests
from urllib.parse import urlparse
from dotenv import load_dotenv

load_dotenv()

# 代理设置 - 从环境变量读取，没有则不用代理
proxy_raw = os.getenv('HTTP_PROXY') or os.getenv('http_proxy')
PROXY = proxy_raw if proxy_raw and proxy_raw.strip() else None

# 腾讯云 ASR（录音文件识别，异步 URL 提交）
TENCENT_SECRET_ID  = os.getenv('TENCENT_SECRET_ID', '')
TENCENT_SECRET_KEY = os.getenv('TENCENT_SECRET_KEY', '')

# 火山引擎 TOS 对象存储（音频中转，供 ASR 服务器下载）
TOS_ACCESS_KEY = os.getenv('TOS_ACCESS_KEY', '')
TOS_SECRET_KEY = os.getenv('TOS_SECRET_KEY', '')
TOS_REGION     = os.getenv('TOS_REGION', 'cn-beijing')
TOS_ENDPOINT   = os.getenv('TOS_ENDPOINT', 'tos-cn-beijing.volces.com').replace('https://', '').replace('http://', '')
TOS_BUCKET     = os.getenv('TOS_BUCKET', 'vbook-audio-temp')


class PodcastExtractor(BaseExtractor):
    """播客语音转文字提取器（OpenAI Whisper API）"""

    # 常见播客 RSS 后缀
    PATTERNS = [
        r'\.rss$',
        r'\.xml$',
        r'feeds\.buzzsprout\.com',
        r'feeds\.megaphone\.fm',
        r'anchor\.fm/s/',
        r'podcasts\.apple\.com',
        r'open\.spotify\.com/show',
        r'xiaoyuzhou\.fm',
        r'xiaoyuzhoufm\.com',  # 小宇宙播客
        r'podcast\.index',
        r'feeds\.listennotes\.com',  # Listen Notes RSS feeds
        r'ximalaya\.com',  # 喜马拉雅
        r'jt\.ximalaya\.com',  # 喜马拉雅音频CDN
        r'substack\.com',  # Substack 播客
        r'lennysnewsletter\.com',  # Lenny's Newsletter (Substack)
        r'etw\.fm',  # 耳朵里的博物馆
        r'x\.com',  # Twitter/X 视频
        r'twitter\.com',  # Twitter 视频
    ]

    def __init__(self):
        if not TENCENT_SECRET_ID or not TENCENT_SECRET_KEY:
            print("  ⚠ TENCENT_SECRET_ID / TENCENT_SECRET_KEY 未配置")

    def can_handle(self, url: str) -> bool:
        """判断是否为播客链接"""
        # 检查是否是 RSS feed
        if any(re.search(p, url, re.IGNORECASE) for p in self.PATTERNS):
            return True
        # 检查是否是音频文件（忽略查询参数）
        path = urlparse(url).path
        if path.lower().endswith(('.mp3', '.m4a', '.wav', '.ogg', '.flac')):
            return True
        return False

    def _detect_platform(self, url: str) -> str:
        """检测播客平台类型"""
        url_lower = url.lower()

        if 'ximalaya.com' in url_lower:
            return 'ximalaya'
        elif 'xiaoyuzhoufm.com' in url_lower or 'xiaoyuzhou.fm' in url_lower:
            return 'xiaoyuzhou'
        elif any(pattern in url_lower for pattern in ['.rss', '.xml', 'feeds.', 'feed', 'podcast']):
            return 'rss'
        else:
            # 其他平台（Substack、Apple Podcasts 等）尝试用 yt-dlp 通用提取
            return 'yt_dlp_generic'

    def extract(self, url: str) -> Optional[VideoInfo]:
        """提取播客信息和转录文本"""
        print(f"  正在处理播客: {url}")

        # 如果是音频文件直接处理
        path = urlparse(url).path
        if path.lower().endswith(('.mp3', '.m4a', '.wav', '.ogg', '.flac')):
            return self._process_audio_file(url)

        # 检测平台类型
        platform = self._detect_platform(url)

        if platform == 'ximalaya':
            return self._process_ximalaya_episode(url)
        elif platform == 'xiaoyuzhou':
            return self._process_xiaoyuzhou_episode(url)
        elif platform == 'rss':
            # 如果是 RSS feed，获取最新一集
            return self._process_rss_feed(url)
        elif platform == 'yt_dlp_generic':
            return self._process_via_yt_dlp_generic(url)

    def _run_yt_dlp(self, url: str, extra_args: list = None) -> dict:
        """运行 yt-dlp 命令"""
        cmd = ['yt-dlp', '--quiet', '--no-warnings', '--dump-json']
        if PROXY:
            cmd.extend(['--proxy', PROXY])
        if extra_args:
            cmd.extend(extra_args)
        cmd.append(url)

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            if result.returncode == 0:
                return json.loads(result.stdout)
            else:
                print(f"  yt-dlp 返回错误: {result.stderr[:200] if result.stderr else 'Unknown error'}")
        except Exception as e:
            print(f"  yt-dlp error: {e}")
        return {}

    def _process_ximalaya_episode(self, url: str) -> Optional[VideoInfo]:
        """处理喜马拉雅剧集页面 - 使用 yt-dlp 提取音频信息"""
        try:
            print(f"  正在解析喜马拉雅剧集: {url}")

            # 使用 yt-dlp 提取音频信息
            print(f"  使用 yt-dlp 提取音频信息...")
            info = self._run_yt_dlp(url)

            if not info or not info.get('url'):
                print(f"  ⚠ yt-dlp 无法提取音频信息")
                return None

            # 获取音频URL和元数据
            audio_url = info.get('url')
            title = info.get('title', 'Unknown')
            uploader = info.get('uploader', '喜马拉雅')
            description = info.get('description', '')
            duration = info.get('duration', 0)

            print(f"  ✓ yt-dlp 提取成功")
            print(f"     标题: {title}")
            print(f"     上传者: {uploader}")
            print(f"     音频URL: {audio_url[:80]}...")
            print(f"     时长: {duration} 秒")

            # 创建 VideoInfo
            video = VideoInfo(
                id=hashlib.md5(audio_url.encode()).hexdigest()[:11],
                title=title,
                url=audio_url,
                channel=uploader,
                description=description,
                source_type='podcast'
            )

            # 转录音频
            transcript = self._transcribe_audio(audio_url)
            video.transcript = transcript

            return video

        except Exception as e:
            print(f"  处理喜马拉雅剧集失败: {e}")
            return None

    def _process_xiaoyuzhou_episode(self, url: str) -> Optional[VideoInfo]:
        """处理小宇宙剧集页面"""
        try:
            print(f"  正在解析小宇宙剧集: {url}")

            # 设置请求头
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                'Accept-Encoding': 'gzip, deflate, br',
                'Referer': 'https://www.xiaoyuzhoufm.com/',
            }

            # 尝试多种网络配置：带代理和不带代理
            html_content = None
            proxy_configs = []

            if PROXY:
                proxy_configs.append({'http': PROXY, 'https': PROXY})
            proxy_configs.append(None)  # 无代理

            for proxies in proxy_configs:
                try:
                    config_desc = "使用代理" if proxies else "直接连接"
                    print(f"  尝试 {config_desc}...")
                    response = requests.get(url, headers=headers, proxies=proxies, timeout=45)
                    response.raise_for_status()
                    html_content = response.text
                    print(f"  ✓ {config_desc} 成功")
                    break
                except Exception as e:
                    print(f"  ⚠ {config_desc} 失败: {e}")
                    continue

            if html_content is None:
                print(f"  ✗ 所有网络连接尝试均失败")
                return None

            # 尝试查找音频URL
            audio_url = None

            # 模式1：查找 JSON-LD 数据
            import json
            import re

            json_ld_pattern = r'<script type="application/ld\+json">(.*?)</script>'
            json_ld_matches = re.findall(json_ld_pattern, html_content, re.DOTALL)

            for json_ld in json_ld_matches:
                try:
                    data = json.loads(json_ld.strip())
                    # 检查是否包含音频内容
                    if isinstance(data, dict) and 'contentUrl' in data:
                        content_url = data['contentUrl']
                        if content_url and any(ext in content_url.lower() for ext in ['.mp3', '.m4a', '.wav', '.ogg', '.flac']):
                            audio_url = content_url
                            break
                except json.JSONDecodeError:
                    continue

            # 模式2：查找音频标签
            if not audio_url:
                audio_tag_pattern = r'<audio[^>]+src="([^"]+)"'
                audio_matches = re.findall(audio_tag_pattern, html_content, re.IGNORECASE)
                for match in audio_matches:
                    if any(ext in match.lower() for ext in ['.mp3', '.m4a', '.wav', '.ogg', '.flac']):
                        audio_url = match
                        break

            # 模式3：查找音频文件URL模式
            if not audio_url:
                audio_patterns = [
                    r'https?://[^"\'\s]+\.(?:mp3|m4a|wav|ogg|flac)[^"\'\s]*',
                    r'https?://cdn\.xiaoyuzhoufm\.com/[^"\'\s]+\.(?:mp3|m4a)[^"\'\s]*',
                    r'https?://media\.xiaoyuzhoufm\.com/[^"\'\s]+\.(?:mp3|m4a)[^"\'\s]*',
                ]

                for pattern in audio_patterns:
                    matches = re.findall(pattern, html_content, re.IGNORECASE)
                    for match in matches:
                        if any(ext in match.lower() for ext in ['.mp3', '.m4a']):
                            audio_url = match
                            break
                    if audio_url:
                        break

            # 模式4：查找包含音频URL的脚本变量
            if not audio_url:
                script_pattern = r'<script[^>]*>(.*?)</script>'
                script_matches = re.findall(script_pattern, html_content, re.DOTALL | re.IGNORECASE)
                for script in script_matches:
                    # 查找包含音频URL的变量
                    url_patterns = [
                        r'audioUrl["\']?\s*:\s*["\']([^"\']+)["\']',
                        r'src["\']?\s*:\s*["\']([^"\']+)["\']',
                        r'url["\']?\s*:\s*["\']([^"\']+)["\']',
                    ]
                    for pattern in url_patterns:
                        matches = re.findall(pattern, script, re.IGNORECASE)
                        for match in matches:
                            if any(ext in match.lower() for ext in ['.mp3', '.m4a', '.wav', '.ogg', '.flac']):
                                audio_url = match
                                break
                        if audio_url:
                            break
                    if audio_url:
                        break

            if not audio_url:
                print(f"  ⚠ 无法从小宇宙页面提取音频链接")
                return None

            print(f"  ✓ 找到音频链接: {audio_url[:80]}...")

            # 提取标题
            title = "Unknown"
            title_pattern = r'<title>([^<]+)</title>'
            title_match = re.search(title_pattern, html_content)
            if title_match:
                title = title_match.group(1).strip()
                # 清理标题
                title = re.sub(r' - 小宇宙| \| 小宇宙| - 小宇宙播客', '', title)

            # 创建 VideoInfo
            video = VideoInfo(
                id=hashlib.md5(audio_url.encode()).hexdigest()[:11],
                title=title,
                url=audio_url,
                channel='小宇宙',
                description='',
                source_type='podcast'
            )

            # 转录音频
            transcript = self._transcribe_audio(audio_url)
            video.transcript = transcript

            return video

        except Exception as e:
            print(f"  处理小宇宙剧集失败: {e}")
            return None

    def _process_rss_feed(self, rss_url: str) -> Optional[VideoInfo]:
        """处理 RSS feed"""
        try:
            feed = feedparser.parse(rss_url)
            if not feed.entries:
                print(f"  ⚠ RSS feed 没有内容")
                return None

            # 获取最新一集
            episode = feed.entries[0]
            audio_url = None

            for enclosure in episode.get('enclosures', []):
                if enclosure.get('type', '').startswith('audio/'):
                    audio_url = enclosure.get('href')
                    break

            if not audio_url:
                print(f"  ⚠ 没有找到音频链接")
                return None

            # 创建 VideoInfo
            video = VideoInfo(
                id=hashlib.md5(audio_url.encode()).hexdigest()[:11],
                title=episode.get('title', 'Unknown'),
                url=audio_url,
                channel=feed.feed.get('title', 'Unknown'),
                description=episode.get('description', episode.get('summary', '')),
                source_type='podcast'
            )

            # 转录音频
            transcript = self._transcribe_audio(audio_url)
            video.transcript = transcript

            return video

        except Exception as e:
            print(f"  处理 RSS feed 失败: {e}")
            return None

    @staticmethod
    def _detect_lang_from_title(title: str) -> str:
        """根据标题中汉字数量判断语言"""
        chinese_chars = sum(1 for c in title if '\u4e00' <= c <= '\u9fff')
        return 'zh' if chinese_chars > 3 else 'en'

    def _process_via_yt_dlp_generic(self, url: str) -> Optional[VideoInfo]:
        """使用 yt-dlp 处理通用播客页面（Substack、lennysnewsletter、etw.fm 等）"""
        try:
            print(f"  使用 yt-dlp 提取播客音频: {url}")
            # 优先获取直接 HTTP URL（Tencent ASR 不支持 HLS/m3u8）
            info = self._run_yt_dlp(url, extra_args=['--format', 'worst[protocol=https]/best[protocol=https]/bestaudio'])
            if not info:
                info = self._run_yt_dlp(url)

            if not info or not info.get('url'):
                print(f"  ⚠ yt-dlp 无法提取音频信息")
                return None

            audio_url = info['url']
            title = info.get('title', 'Unknown')
            uploader = info.get('uploader', 'Unknown')
            description = info.get('description', '')
            lang = self._detect_lang_from_title(title)

            print(f"  ✓ yt-dlp 提取成功: {title[:60]}")
            print(f"     上传者: {uploader} | 语言: {lang}")

            # 跟随重定向以获取最终 CDN 直链（如 Substack → CloudFront）
            try:
                proxies = {'http': PROXY, 'https': PROXY} if PROXY else None
                resp = requests.head(audio_url, allow_redirects=True, proxies=proxies, timeout=30)
                if resp.url != audio_url:
                    print(f"  → 重定向到: {resp.url[:80]}...")
                    audio_url = resp.url
            except Exception:
                pass  # 保持原 URL

            video = VideoInfo(
                id=hashlib.md5(url.encode()).hexdigest()[:11],
                title=title,
                url=url,
                channel=uploader,
                description=description,
                source_type='podcast'
            )

            transcript = self._transcribe_audio(audio_url, lang=lang)
            video.transcript = transcript

            return video

        except Exception as e:
            print(f"  yt-dlp 通用提取失败: {e}")
            return None

    def _process_audio_file(self, audio_url: str) -> Optional[VideoInfo]:
        """处理单个音频文件"""
        video = VideoInfo(
            id=hashlib.md5(audio_url.encode()).hexdigest()[:11],
            title=os.path.basename(audio_url).split('?')[0],
            url=audio_url,
            channel='Unknown',
            description='',
            source_type='podcast'
        )

        transcript = self._transcribe_audio(audio_url)
        video.transcript = transcript

        return video

    def _transcribe_audio(self, audio_url: str, lang: str = 'zh') -> Optional[str]:
        """下载音频 → 上传到火山引擎 TOS → 提交豆包 ASR → 轮询结果 → 清理 TOS"""
        if not TENCENT_SECRET_ID or not TENCENT_SECRET_KEY:
            print("  ⚠ 腾讯云 ASR 未配置，无法转录")
            return None

        proxies = {'http': PROXY, 'https': PROXY} if PROXY else None

        # 从 URL 推断音频格式
        path = audio_url.lower().split('?')[0]
        if path.endswith('.m4a'):
            fmt = 'm4a'
        elif path.endswith('.wav'):
            fmt = 'wav'
        elif path.endswith('.ogg'):
            fmt = 'ogg'
        else:
            fmt = 'mp3'

        # ── Step 1: 下载音频到本地临时文件 ──────────────────────────────────
        print(f"  ⬇️ 正在下载音频（{fmt}）...")
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=f'.{fmt}', delete=False) as f:
                tmp_path = f.name
            dl_headers = {
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
                'Referer': audio_url,
            }
            r = requests.get(audio_url, headers=dl_headers, proxies=proxies,
                             stream=True, timeout=180)
            r.raise_for_status()
            size = 0
            with open(tmp_path, 'wb') as f:
                for chunk in r.iter_content(65536):
                    f.write(chunk)
                    size += len(chunk)
            print(f"  ✓ 下载完成（{size / 1024 / 1024:.1f} MB）")
        except Exception as e:
            print(f"  ⚠ 音频下载失败: {e}")
            if tmp_path and os.path.exists(tmp_path):
                os.unlink(tmp_path)
            return None

        # ── Step 1b: ffmpeg 转码为 16kHz 单声道 MP3（确保与 ASR 参数匹配）──
        converted_path = tmp_path + '.mp3'
        try:
            conv = subprocess.run(
                ['ffmpeg', '-y', '-i', tmp_path,
                 '-ar', '16000', '-ac', '1', '-ab', '32k', '-f', 'mp3',
                 converted_path],
                capture_output=True, timeout=300
            )
            if conv.returncode == 0:
                os.unlink(tmp_path)
                tmp_path = converted_path
                fmt = 'mp3'
                size2 = os.path.getsize(tmp_path)
                print(f"  ✓ 转码完成（{size2 / 1024 / 1024:.1f} MB，16kHz 单声道 MP3）")
            else:
                print(f"  ⚠ ffmpeg 转码失败，使用原始文件: {conv.stderr[-200:].decode()}")
                if os.path.exists(converted_path):
                    os.unlink(converted_path)
        except Exception as e:
            print(f"  ⚠ ffmpeg 异常，使用原始文件: {e}")
            if os.path.exists(converted_path):
                os.unlink(converted_path)

        # ── Step 2: 上传到火山引擎 TOS（与 ASR 同网络，保证可达）────────────
        print(f"  ⬆️ 上传到 TOS...")
        import tos as tos_sdk
        tos_key = f"audio/{uuid.uuid4()}.{fmt}"
        hosted_url = None
        tos_client = None
        try:
            # TOS 是国内服务，直连即可，绕过代理避免超时
            _saved_proxies = {}
            for var in ('HTTP_PROXY', 'http_proxy', 'HTTPS_PROXY', 'https_proxy'):
                if var in os.environ:
                    _saved_proxies[var] = os.environ.pop(var)
            try:
                tos_client = tos_sdk.TosClientV2(
                    ak=TOS_ACCESS_KEY, sk=TOS_SECRET_KEY,
                    endpoint=TOS_ENDPOINT, region=TOS_REGION,
                    socket_timeout=300, request_timeout=300,
                )
                with open(tmp_path, 'rb') as f:
                    tos_client.put_object(bucket=TOS_BUCKET, key=tos_key, content=f)
            finally:
                os.environ.update(_saved_proxies)  # 恢复代理设置
            pre = tos_client.pre_signed_url(tos_sdk.HttpMethodType.Http_Method_Get, bucket=TOS_BUCKET, key=tos_key, expires=7200)
            hosted_url = pre.signed_url
            print(f"  ✓ 上传成功（TOS）")
        except Exception as e:
            print(f"  ⚠ TOS 上传失败: {e}")
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.unlink(tmp_path)

        if not hosted_url:
            return None

        # ── Step 3 & 4: 腾讯云 ASR 提交 + 轮询，结束后清理 TOS ─────────────
        from tencentcloud.common import credential as tc_cred
        from tencentcloud.asr.v20190614 import asr_client, models as asr_models

        engine = '16k_zh' if lang == 'zh' else '16k_en'
        print(f"  🎙️ 腾讯云 ASR 提交任务（引擎: {engine}）...")
        t0 = time.time()
        result_text = None

        try:
            cred = tc_cred.Credential(TENCENT_SECRET_ID, TENCENT_SECRET_KEY)
            client = asr_client.AsrClient(cred, 'ap-guangzhou')

            req = asr_models.CreateRecTaskRequest()
            req.EngineModelType = engine
            req.ChannelNum = 1
            req.ResTextFormat = 0
            req.SourceType = 0   # URL 模式
            req.Url = hosted_url

            resp = client.CreateRecTask(req)
            task_id = resp.Data.TaskId
            print(f"  ✓ 任务已提交（TaskId: {task_id}）")

            for i in range(240):  # 最多等 20 分钟
                time.sleep(5)
                sr = asr_models.DescribeTaskStatusRequest()
                sr.TaskId = task_id
                sr_resp = client.DescribeTaskStatus(sr)
                status = sr_resp.Data.Status  # 0=等待 1=处理中 2=成功 3=失败

                if status == 2:
                    text = sr_resp.Data.Result or ''
                    elapsed = time.time() - t0
                    if text:
                        print(f"  ✓ 转录完成（{elapsed:.0f}s），共 {len(text)} 字符")
                        result_text = text
                    else:
                        print(f"  ⚠ 转录完成但结果为空")
                    break
                elif status == 3:
                    print(f"  ✗ ASR 任务失败: {sr_resp.Data.ErrorMsg}")
                    break

                if i % 6 == 5:
                    print(f"  ⏳ 转录处理中...（{time.time() - t0:.0f}s）")
            else:
                print(f"  ⚠ 转录超时（20 分钟）")

        except Exception as e:
            print(f"  ⚠ 腾讯云 ASR 失败: {e}")
        finally:
            # 清理 TOS 临时文件
            if tos_client and tos_key:
                try:
                    _saved = {}
                    for var in ('HTTP_PROXY', 'http_proxy', 'HTTPS_PROXY', 'https_proxy'):
                        if var in os.environ:
                            _saved[var] = os.environ.pop(var)
                    tos_client.delete_object(bucket=TOS_BUCKET, key=tos_key)
                    os.environ.update(_saved)
                except Exception:
                    pass

        return result_text
    def get_channel_videos(self, channel_url: str, limit: int = 10) -> list[VideoInfo]:
        """获取播客最近的节目列表"""
        print(f"  正在获取播客节目列表: {channel_url}")

        try:
            feed = feedparser.parse(channel_url)
            if not feed.entries:
                return []

            videos = []
            for i, entry in enumerate(feed.entries[:limit]):
                audio_url = None
                for enclosure in entry.get('enclosures', []):
                    if enclosure.get('type', '').startswith('audio/'):
                        audio_url = enclosure.get('href')
                        break

                if audio_url:
                    video = VideoInfo(
                        id=hashlib.md5(audio_url.encode()).hexdigest()[:11],
                        title=entry.get('title', 'Unknown'),
                        url=audio_url,
                        channel=feed.feed.get('title', 'Unknown'),
                        source_type='podcast'
                    )
                    videos.append(video)

            print(f"  ✓ 获取到 {len(videos)} 个节目")
            return videos

        except Exception as e:
            print(f"  获取播客节目失败: {e}")
            return []

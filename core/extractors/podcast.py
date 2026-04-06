"""
播客语音转文字提取器
使用 Groq Whisper API 进行语音识别（极速，免费）
"""
import re
import hashlib
import time
import tempfile
import os
import subprocess
import json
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

# Groq Whisper API
GROQ_API_KEY = os.getenv('GROQ_API_KEY', '')
GROQ_WHISPER_MODEL = 'whisper-large-v3-turbo'  # 最快，中文效果好
GROQ_MAX_FILE_MB = 25  # Groq 单文件上限


class PodcastExtractor(BaseExtractor):
    """播客语音转文字提取器（Groq Whisper API）"""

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
        if not GROQ_API_KEY:
            print("  ⚠ GROQ_API_KEY 未配置")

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
        """下载音频并通过 Groq Whisper API 转录

        Args:
            audio_url: 音频 URL（http/https 直链）
            lang: 语言提示，'zh' 中文，'en' 英文
        """
        if not GROQ_API_KEY:
            print("  ⚠ GROQ_API_KEY 未配置，无法转录")
            return None

        # 1. 下载音频
        print(f"  📥 下载音频文件...")
        tmp_path = None
        try:
            proxies = {'http': PROXY, 'https': PROXY} if PROXY else None
            resp = requests.get(audio_url, proxies=proxies, timeout=120, stream=True)
            resp.raise_for_status()
            content_type = resp.headers.get('Content-Type', '')
            if 'm4a' in content_type or 'm4a' in audio_url:
                suffix = '.m4a'
            elif 'mpeg' in content_type or 'mp3' in audio_url:
                suffix = '.mp3'
            else:
                suffix = '.mp3'
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
                tmp_path = tmp.name
                for chunk in resp.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        tmp.write(chunk)
            file_size_mb = os.path.getsize(tmp_path) / (1024 * 1024)
            print(f"  ✓ 下载完成 ({file_size_mb:.1f} MB)")
        except Exception as e:
            print(f"  ⚠ 音频下载失败: {e}")
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)
            return None

        # 2. 若文件超过 Groq 25MB 限制，用 ffmpeg 压缩到 64kbps
        try:
            file_size_mb = os.path.getsize(tmp_path) / (1024 * 1024)
            if file_size_mb > GROQ_MAX_FILE_MB:
                print(f"  📦 文件 {file_size_mb:.1f}MB 超限，压缩中...")
                compressed = tmp_path + '_compressed.mp3'
                result = subprocess.run(
                    ['ffmpeg', '-y', '-i', tmp_path, '-ar', '16000', '-ac', '1',
                     '-b:a', '32k', compressed],
                    capture_output=True, timeout=120
                )
                if result.returncode == 0:
                    os.remove(tmp_path)
                    tmp_path = compressed
                    new_mb = os.path.getsize(tmp_path) / (1024 * 1024)
                    print(f"  ✓ 压缩后 {new_mb:.1f}MB")
                else:
                    print(f"  ⚠ ffmpeg 压缩失败，尝试直接上传")

            # 3. 调用 Groq Whisper API（带 retry，应对 429 限流）
            whisper_lang = 'zh' if lang == 'zh' else 'en'
            print(f"  🎙️ Groq Whisper 转录中（语言: {whisper_lang}）...")
            t0 = time.time()
            max_retries = 3
            for attempt in range(max_retries):
                with open(tmp_path, 'rb') as f:
                    groq_resp = requests.post(
                        'https://api.groq.com/openai/v1/audio/transcriptions',
                        headers={'Authorization': f'Bearer {GROQ_API_KEY}'},
                        files={'file': (os.path.basename(tmp_path), f, 'audio/mpeg')},
                        data={
                            'model': GROQ_WHISPER_MODEL,
                            'language': whisper_lang,
                            'response_format': 'text',
                        },
                        timeout=180,
                    )
                if groq_resp.status_code == 429:
                    wait = 30 * (attempt + 1)
                    print(f"  ⏳ Groq 限流，等待 {wait}s 后重试 ({attempt+1}/{max_retries})...")
                    time.sleep(wait)
                    continue
                groq_resp.raise_for_status()
                break
            else:
                print(f"  ⚠ Groq 限流，{max_retries} 次重试均失败")
                return None
            transcript = groq_resp.text.strip()
            elapsed = time.time() - t0
            print(f"  ✓ 转录完成 ({elapsed:.0f}s)，共 {len(transcript)} 字符")
            return transcript if transcript else None
        except Exception as e:
            print(f"  ⚠ Groq 转录失败: {e}")
            return None
        finally:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except:
                    pass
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

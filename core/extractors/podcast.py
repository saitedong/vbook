"""
播客语音转文字提取器
使用腾讯云 ASR 服务
"""
import re
import hashlib
import time
import tempfile
import os
from typing import Optional
from .base import BaseExtractor, VideoInfo

try:
    from tencentcloud.common import credential
    from tencentcloud.common.exception.tencent_cloud_sdk_exception import TencentCloudSDKException
    from tencentcloud.asr.v20190614 import asr_client, models
    TENCENT_SDK_AVAILABLE = True
except ImportError:
    TENCENT_SDK_AVAILABLE = False

import feedparser
import requests
from urllib.parse import urlparse

# 代理设置 - 从环境变量读取，默认使用 127.0.0.1:7890
PROXY = os.getenv('HTTP_PROXY') or os.getenv('http_proxy') or 'http://127.0.0.1:7890'


class PodcastExtractor(BaseExtractor):
    """播客语音转文字提取器"""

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
    ]

    def __init__(self, secret_id: str = None, secret_key: str = None):
        """初始化腾讯云 ASR 客户端"""
        self.secret_id = secret_id or os.getenv('TENCENT_SECRET_ID')
        self.secret_key = secret_key or os.getenv('TENCENT_SECRET_KEY')
        self.client = None

        if TENCENT_SDK_AVAILABLE and self.secret_id and self.secret_key:
            try:
                cred = credential.Credential(self.secret_id, self.secret_key)
                self.client = asr_client.AsrClient(cred, "ap-shanghai")
                print(f"  ✓ 腾讯云 ASR 客户端已初始化")
            except Exception as e:
                print(f"  腾讯云 ASR 初始化失败: {e}")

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
            return 'unknown'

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

    def _process_ximalaya_episode(self, url: str) -> Optional[VideoInfo]:
        """处理喜马拉雅剧集页面"""
        try:
            print(f"  正在解析喜马拉雅剧集: {url}")

            # 设置请求头，模拟浏览器
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                'Accept-Encoding': 'gzip, deflate, br',
                'Referer': 'https://www.ximalaya.com/',
            }

            # 设置代理
            proxies = None
            if PROXY:
                proxies = {
                    'http': PROXY,
                    'https': PROXY
                }

            response = requests.get(url, headers=headers, proxies=proxies, timeout=30)
            response.raise_for_status()

            html_content = response.text

            # 尝试查找音频URL
            audio_url = None

            # 模式1：查找 JSON-LD 数据（包含音频信息）
            import json
            import re

            # 查找 JSON-LD 脚本标签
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

            # 模式3：查找常见的音频CDN URL
            if not audio_url:
                cdn_patterns = [
                    r'https?://[^"\'\s]+\.(?:mp3|m4a|wav|ogg|flac)[^"\'\s]*',
                    r'https?://(?:jt|audio)\.ximalaya\.com/[^"\'\s]+\.(?:mp3|m4a)[^"\'\s]*',
                    r'https?://aod\.cos\.tx\.xmcdn\.com/[^"\'\s]+\.(?:mp3|m4a)[^"\'\s]*',
                ]

                for pattern in cdn_patterns:
                    matches = re.findall(pattern, html_content, re.IGNORECASE)
                    for match in matches:
                        if 'ximalaya' in match.lower() or any(ext in match.lower() for ext in ['.mp3', '.m4a']):
                            audio_url = match
                            break
                    if audio_url:
                        break

            # 模式4：查找JavaScript变量中的音频URL（喜马拉雅常见）
            if not audio_url:
                script_pattern = r'<script[^>]*>(.*?)</script>'
                script_matches = re.findall(script_pattern, html_content, re.DOTALL | re.IGNORECASE)
                for script in script_matches:
                    # 查找包含音频URL的变量
                    url_patterns = [
                        r'audioUrl["\']?\s*:\s*["\']([^"\']+)["\']',
                        r'src["\']?\s*:\s*["\']([^"\']+)["\']',
                        r'url["\']?\s*:\s*["\']([^"\']+)["\']',
                        r'sound["\']?\s*:\s*["\']([^"\']+)["\']',
                        r'playUrl["\']?\s*:\s*["\']([^"\']+)["\']',
                        r'play_url["\']?\s*:\s*["\']([^"\']+)["\']',
                        r'xmSoundUrl["\']?\s*:\s*["\']([^"\']+)["\']',
                    ]
                    for pattern in url_patterns:
                        matches = re.findall(pattern, script, re.IGNORECASE)
                        for match in matches:
                            if any(ext in match.lower() for ext in ['.mp3', '.m4a', '.wav', '.ogg', '.flac']):
                                audio_url = match
                                # 如果是相对路径，添加域名
                                if audio_url.startswith('//'):
                                    audio_url = 'https:' + audio_url
                                elif audio_url.startswith('/'):
                                    audio_url = 'https://www.ximalaya.com' + audio_url
                                break
                        if audio_url:
                            break
                    if audio_url:
                        break

            if not audio_url:
                print(f"  ⚠ 无法从喜马拉雅页面提取音频链接")
                return None

            print(f"  ✓ 找到音频链接: {audio_url[:80]}...")

            # 提取标题
            title = "Unknown"
            title_pattern = r'<title>([^<]+)</title>'
            title_match = re.search(title_pattern, html_content)
            if title_match:
                title = title_match.group(1).strip()
                # 清理标题
                title = re.sub(r' - 喜马拉雅| - 听故事就上喜马拉雅| \| 喜马拉雅', '', title)

            # 创建 VideoInfo
            video = VideoInfo(
                id=hashlib.md5(audio_url.encode()).hexdigest()[:11],
                title=title,
                url=audio_url,
                channel='喜马拉雅',
                description='',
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

            # 设置代理
            proxies = None
            if PROXY:
                proxies = {
                    'http': PROXY,
                    'https': PROXY
                }

            response = requests.get(url, headers=headers, proxies=proxies, timeout=30)
            response.raise_for_status()

            html_content = response.text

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

    def _transcribe_audio(self, audio_url: str) -> Optional[str]:
        """使用腾讯云 ASR 转录音频"""
        if not self.client:
            print(f"  ⚠ 腾讯云 ASR 未配置，无法转录播客")
            print(f"  请在 .env 中配置 TENCENT_SECRET_ID 和 TENCENT_SECRET_KEY")
            return None

        print(f"  正在转录音频，这可能需要几分钟...")

        try:
            # 下载音频文件
            with tempfile.NamedTemporaryFile(suffix='.mp3', delete=False) as tmp:
                print(f"  下载音频文件...")
                # 设置代理
                proxies = None
                if PROXY:
                    proxies = {
                        'http': PROXY,
                        'https': PROXY
                    }
                response = requests.get(audio_url, proxies=proxies, timeout=300, stream=True)
                for chunk in response.iter_content(chunk_size=8192):
                    tmp.write(chunk)
                tmp_path = tmp.name

            # 上传到腾讯云 COS 或使用 URL 方式
            # 这里使用录音文件识别 API（需要音频 URL 可公网访问）
            req = models.CreateRecTaskRequest()
            req.EngineModelType = "16k_zh"
            req.ChannelNum = 1
            req.ResTextFormat = 0
            req.SourceType = 0  # URL 方式
            req.Url = audio_url

            # 创建任务
            resp = self.client.CreateRecTask(req)
            task_id = resp.Data.TaskId
            print(f"  已创建转录任务: {task_id}")

            # 轮询结果
            describe_req = models.DescribeTaskStatusRequest()
            describe_req.TaskId = task_id

            max_wait = 600  # 最多等待 10 分钟
            waited = 0
            while waited < max_wait:
                time.sleep(5)
                waited += 5

                result = self.client.DescribeTaskStatus(describe_req)
                status = result.Data.Status

                if status == 2:  # 完成
                    print(f"  ✓ 转录完成")
                    # 清理临时文件
                    try:
                        os.unlink(tmp_path)
                    except:
                        pass
                    return result.Data.Result

                elif status == 3:  # 失败
                    print(f"  ✗ 转录失败")
                    break

                else:
                    print(f"  转录中... ({waited}s)")

            # 清理临时文件
            try:
                os.unlink(tmp_path)
            except:
                pass

            return None

        except TencentCloudSDKException as e:
            print(f"  腾讯云 ASR 错误: {e}")
            return None
        except Exception as e:
            print(f"  转录失败: {e}")
            return None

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

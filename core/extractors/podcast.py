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
        r'podcast\.index',
    ]

    def __init__(self, secret_id: str = None, secret_key: str = None):
        """初始化腾讯云 ASR 客户端"""
        self.secret_id = secret_id
        self.secret_key = secret_key
        self.client = None

        if TENCENT_SDK_AVAILABLE and secret_id and secret_key:
            try:
                cred = credential.Credential(secret_id, secret_key)
                self.client = asr_client.AsrClient(cred, "ap-shanghai")
            except Exception as e:
                print(f"  腾讯云 ASR 初始化失败: {e}")

    def can_handle(self, url: str) -> bool:
        """判断是否为播客链接"""
        # 检查是否是 RSS feed
        if any(re.search(p, url, re.IGNORECASE) for p in self.PATTERNS):
            return True
        # 检查是否是音频文件
        if url.endswith(('.mp3', '.m4a', '.wav', '.ogg', '.flac')):
            return True
        return False

    def extract(self, url: str) -> Optional[VideoInfo]:
        """提取播客信息和转录文本"""
        print(f"  正在处理播客: {url}")

        # 如果是音频文件直接处理
        if url.endswith(('.mp3', '.m4a', '.wav', '.ogg', '.flac')):
            return self._process_audio_file(url)

        # 如果是 RSS feed，获取最新一集
        return self._process_rss_feed(url)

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
                response = requests.get(audio_url, timeout=300, stream=True)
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

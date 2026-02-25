"""
字幕提取器统一入口
"""
from typing import Optional
import os
from dotenv import load_dotenv

from .base import BaseExtractor, VideoInfo
from .youtube import YouTubeExtractor
from .bilibili import BilibiliExtractor
from .podcast import PodcastExtractor

load_dotenv()


class ExtractorManager:
    """字幕提取器管理器"""

    def __init__(self):
        self.extractors: list[BaseExtractor] = []

        # 注册提取器
        self.extractors.append(YouTubeExtractor())
        self.extractors.append(BilibiliExtractor())

        # 播客提取器需要腾讯云凭证
        podcast_extractor = PodcastExtractor(
            secret_id=os.getenv('TENCENT_SECRET_ID'),
            secret_key=os.getenv('TENCENT_SECRET_KEY')
        )
        self.extractors.append(podcast_extractor)

    def get_extractor(self, url: str) -> Optional[BaseExtractor]:
        """根据 URL 获取对应的提取器"""
        for extractor in self.extractors:
            if extractor.can_handle(url):
                return extractor
        return None

    def extract(self, url: str) -> Optional[VideoInfo]:
        """提取视频信息和字幕"""
        extractor = self.get_extractor(url)
        if not extractor:
            print(f"  ⚠ 不支持的链接类型: {url}")
            return None
        return extractor.extract(url)

    def get_channel_videos(self, channel_url: str, limit: int = 10) -> list[VideoInfo]:
        """获取频道视频列表"""
        extractor = self.get_extractor(channel_url)
        if not extractor:
            print(f"  ⚠ 不支持的频道类型: {channel_url}")
            return []
        return extractor.get_channel_videos(channel_url, limit)

    def get_source_type(self, url: str) -> str:
        """获取 URL 对应的源类型"""
        extractor = self.get_extractor(url)
        if isinstance(extractor, YouTubeExtractor):
            return 'youtube'
        elif isinstance(extractor, BilibiliExtractor):
            return 'bilibili'
        elif isinstance(extractor, PodcastExtractor):
            return 'podcast'
        return 'unknown'


# 全局实例
_manager = None


def get_manager() -> ExtractorManager:
    """获取全局提取器管理器"""
    global _manager
    if _manager is None:
        _manager = ExtractorManager()
    return _manager

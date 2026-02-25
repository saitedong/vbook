"""
字幕提取器基类
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class VideoInfo:
    """视频/音频信息"""
    id: str                    # 视频 ID
    title: str                 # 标题
    url: str                   # 原始链接
    channel: str               # 频道/作者名称
    description: str = ""      # 描述
    transcript: Optional[str] = None  # 字幕/转录文本
    source_type: str = "unknown"      # youtube/bilibili/podcast


class BaseExtractor(ABC):
    """字幕提取器基类"""

    @abstractmethod
    def can_handle(self, url: str) -> bool:
        """判断是否能处理这个 URL"""
        pass

    @abstractmethod
    def extract(self, url: str) -> Optional[VideoInfo]:
        """提取视频信息和字幕"""
        pass

    @abstractmethod
    def get_channel_videos(self, channel_url: str, limit: int = 10) -> list[VideoInfo]:
        """获取频道最近的视频列表（不含字幕）"""
        pass

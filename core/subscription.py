"""
订阅管理模块
管理频道订阅和已处理视频记录
"""
import os
import json
from datetime import datetime
from typing import Optional
from dataclasses import dataclass, asdict


@dataclass
class Subscription:
    """订阅信息"""
    url: str
    name: str
    source_type: str  # youtube/bilibili/podcast
    last_check: Optional[str] = None
    last_video_id: Optional[str] = None


@dataclass
class ProcessedVideo:
    """已处理视频记录"""
    video_id: str
    title: str
    channel: str
    processed_at: str


class SubscriptionManager:
    """订阅管理器"""

    def __init__(self, base_dir: str = None):
        if base_dir is None:
            base_dir = os.path.join(os.path.dirname(__file__), '..')

        self.channels_file = os.path.join(base_dir, 'channels.txt')
        self.pending_file = os.path.join(base_dir, 'pending_videos.txt')
        self.processed_file = os.path.join(base_dir, 'processed.json')

        self.subscriptions: list[Subscription] = []
        self.pending_videos: list[str] = []
        self.processed_videos: list[dict] = []

        self._load_all()

    def _load_all(self):
        """加载所有数据"""
        self._load_subscriptions()
        self._load_pending()
        self._load_processed()

    def _load_subscriptions(self):
        """加载订阅列表"""
        self.subscriptions = []
        if not os.path.exists(self.channels_file):
            return

        with open(self.channels_file, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                # 跳过空行和注释
                if not line or line.startswith('#'):
                    continue

                # 解析来源类型
                source_type = self._detect_source_type(line)
                self.subscriptions.append(Subscription(
                    url=line,
                    name=self._extract_name(line),
                    source_type=source_type
                ))

    def _detect_source_type(self, url: str) -> str:
        """检测 URL 类型"""
        if 'youtube.com' in url or 'youtu.be' in url:
            return 'youtube'
        elif 'bilibili.com' in url or 'b23.tv' in url:
            return 'bilibili'
        elif any(p in url for p in ['.rss', '.xml', 'podcast', 'anchor.fm', 'buzzsprout', 'listennotes']):
            return 'podcast'
        return 'unknown'

    def _extract_name(self, url: str) -> str:
        """从 URL 提取名称"""
        # 简单提取，实际名称会在获取频道信息时更新
        return url.split('/')[-1].split('?')[0] or 'Unknown'

    def _load_pending(self):
        """加载待处理视频列表"""
        self.pending_videos = []
        if not os.path.exists(self.pending_file):
            return

        with open(self.pending_file, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#'):
                    self.pending_videos.append(line)

    def _load_processed(self):
        """加载已处理视频记录"""
        self.processed_videos = []
        if not os.path.exists(self.processed_file):
            return

        try:
            with open(self.processed_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                self.processed_videos = data.get('processed_videos', [])
        except:
            pass

    def save_processed(self):
        """保存已处理记录"""
        data = {
            'processed_videos': self.processed_videos,
            'last_run': datetime.now().isoformat()
        }
        with open(self.processed_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def clear_pending(self):
        """清空待处理视频列表"""
        with open(self.pending_file, 'w', encoding='utf-8') as f:
            f.write("# ===========================================\n")
            f.write("# 待处理视频列表\n")
            f.write("# 处理完成后会自动清空此文件\n")
            f.write("# ===========================================\n")
        self.pending_videos = []

    def is_processed(self, video_id: str) -> bool:
        """检查视频是否已处理"""
        return any(v.get('video_id') == video_id for v in self.processed_videos)

    def mark_processed(self, video):
        """标记视频为已处理"""
        self.processed_videos.append({
            'video_id': video.id,
            'title': video.title,
            'channel': video.channel,
            'processed_at': datetime.now().isoformat()
        })
        self.save_processed()

    def add_pending(self, url: str):
        """添加待处理视频"""
        if url not in self.pending_videos:
            self.pending_videos.append(url)
            # 追加到文件
            with open(self.pending_file, 'a', encoding='utf-8') as f:
                f.write(f"{url}\n")

    def get_subscriptions(self) -> list[Subscription]:
        """获取所有订阅"""
        return self.subscriptions

    def get_pending_videos(self) -> list[str]:
        """获取待处理视频列表"""
        return self.pending_videos

    def get_processed_count(self) -> int:
        """获取已处理视频数量"""
        return len(self.processed_videos)

    def add_subscription(self, url: str, name: str = None, source_type: str = None):
        """添加订阅"""
        if source_type is None:
            source_type = self._detect_source_type(url)
        if name is None:
            name = self._extract_name(url)

        # 检查是否已存在
        for sub in self.subscriptions:
            if sub.url == url:
                return False

        # 添加到文件
        with open(self.channels_file, 'a', encoding='utf-8') as f:
            f.write(f"{url}\n")

        self.subscriptions.append(Subscription(
            url=url,
            name=name,
            source_type=source_type
        ))
        return True

    def remove_subscription(self, url: str) -> bool:
        """移除订阅"""
        self.subscriptions = [s for s in self.subscriptions if s.url != url]

        # 重写文件
        with open(self.channels_file, 'w', encoding='utf-8') as f:
            f.write("# ===========================================\n")
            f.write("# 订阅频道列表\n")
            f.write("# ===========================================\n")
            for sub in self.subscriptions:
                f.write(f"{sub.url}\n")

        return True

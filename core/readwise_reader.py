"""
Readwise Reader API 客户端
用于从 Reader 的 Later 列表获取视频和播客内容，并为已处理的内容打标签
"""
import os
import time
import requests
from typing import Optional
from dotenv import load_dotenv

load_dotenv()

READWISE_TOKEN = os.getenv('READWISE_TOKEN')
READWISE_EMAIL = os.getenv('READWISE_EMAIL', 'saitedong@library.readwise.io')


class ReadwiseReaderClient:
    """Readwise Reader v3 API 客户端"""

    BASE_URL = "https://readwise.io/api/v3"

    def __init__(self, token: str = None):
        self.token = token or READWISE_TOKEN
        if not self.token:
            raise ValueError("READWISE_TOKEN 未配置，请在 .env 中设置")
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Token {self.token}",
            "User-Agent": "VBook-Reader-Sync/1.0",
        })

    def fetch_items(self, category: str, location: str = "later") -> list[dict]:
        """
        从 Reader 获取指定类别和位置的内容

        Args:
            category: 内容类别 ("video", "podcast")
            location: 内容位置 ("new", "later", "shortlist", "archive")

        Returns:
            文档列表
        """
        params = {
            "category": category,
            "location": location,
            "withHtmlContent": "false",
        }

        items = []
        next_cursor = None

        while True:
            if next_cursor:
                params["pageCursor"] = next_cursor

            try:
                response = self.session.get(
                    f"{self.BASE_URL}/list/",
                    params=params,
                    timeout=30,
                )
                response.raise_for_status()
                data = response.json()
            except requests.exceptions.HTTPError as e:
                if response.status_code == 429:
                    print("  ⚠ API 请求过于频繁，等待 5 秒后重试...")
                    time.sleep(5)
                    continue
                print(f"  ⚠ Readwise API 错误: {e}")
                break
            except requests.exceptions.RequestException as e:
                print(f"  ⚠ 网络错误: {e}")
                break

            results = data.get("results", [])
            items.extend(results)

            next_cursor = data.get("nextPageCursor")
            if not next_cursor:
                break

            time.sleep(0.5)

        return items

    def fetch_video_and_podcast_items(self, location: str = "later") -> list[dict]:
        """
        获取 Reader 中的视频和播客内容

        Args:
            location: 内容位置

        Returns:
            合并后的文档列表（已排除 YouTube Shorts）
        """
        print(f"\n  📥 获取 Reader {location} 列表中的视频...")
        videos = self.fetch_items("video", location)
        print(f"     找到 {len(videos)} 个视频")

        print(f"  📥 获取 Reader {location} 列表中的播客...")
        podcasts = self.fetch_items("podcast", location)
        print(f"     找到 {len(podcasts)} 个播客")

        # rss 类别中可能包含通过 RSS 订阅保存的 YouTube 视频（Reader 会将其归类为 rss 而非 video）
        rss_items = self.fetch_items("rss", location)
        youtube_from_rss = [
            item for item in rss_items
            if 'youtube.com/watch' in (item.get('source_url') or '')
            or 'youtu.be/' in (item.get('source_url') or '')
        ]
        if youtube_from_rss:
            print(f"     另找到 {len(youtube_from_rss)} 个 RSS 来源的 YouTube 视频")

        all_items = videos + podcasts + youtube_from_rss

        # 过滤 YouTube Shorts
        before_count = len(all_items)
        all_items = [item for item in all_items if not is_youtube_short(item.get("source_url", ""))]
        shorts_count = before_count - len(all_items)
        if shorts_count > 0:
            print(f"  🔇 已排除 {shorts_count} 个 YouTube Shorts")

        return all_items

    def tag_document(self, doc_id: str, tag: str = "vbook") -> bool:
        """
        为 Reader 中的文档添加标签

        Args:
            doc_id: 文档 ID
            tag: 标签名

        Returns:
            是否成功
        """
        try:
            response = self.session.patch(
                f"{self.BASE_URL}/update/{doc_id}/",
                json={"tags": [tag]},
                timeout=30,
            )
            response.raise_for_status()
            return True
        except Exception as e:
            print(f"  ⚠ 打标签失败 (doc_id={doc_id}): {e}")
            return False

    @staticmethod
    def has_tag(doc: dict, tag: str = "vbook") -> bool:
        """检查文档是否已有指定标签"""
        tags = doc.get("tags", {})
        # Reader v3 返回的 tags 格式: {"tag_name": {"name": "tag_name"}}
        if isinstance(tags, dict):
            return tag in tags
        # 也可能是列表格式
        if isinstance(tags, list):
            return any(
                (t.get("name") == tag if isinstance(t, dict) else t == tag)
                for t in tags
            )
        return False


def is_youtube_short(url: str) -> bool:
    """检查是否为 YouTube Shorts 链接"""
    return '/shorts/' in (url or '')

"""
Video to Ebook 核心模块
"""

from .extractors import get_manager, VideoInfo
from .article_writer import get_writer, ArticleWriter
from .epub_generator import create_epub
from .email_sender import send_newsletter
from .subscription import SubscriptionManager

__all__ = [
    'get_manager',
    'VideoInfo',
    'get_writer',
    'ArticleWriter',
    'create_epub',
    'send_newsletter',
    'SubscriptionManager',
]

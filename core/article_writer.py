"""
文章生成模块
使用 DeepSeek API 将字幕转换为杂志风格文章
Prompt 来自 zara 的 youtube-to-ebook 项目
"""
import os
import requests
from typing import Optional
from dotenv import load_dotenv

load_dotenv()

# 代理设置
PROXY = os.getenv('HTTP_PROXY') or os.getenv('http_proxy') or 'http://127.0.0.1:7890'
PROXIES = {
    'http': PROXY,
    'https': PROXY
}

# DeepSeek API 配置
DEEPSEEK_API_KEY = os.getenv('DEEPSEEK_API_KEY')
DEEPSEEK_API_URL = 'https://api.deepseek.com/v1/chat/completions'
MODEL = 'deepseek-reasoner'


class ArticleWriter:
    """文章生成器"""

    def __init__(self, api_key: str = None):
        """初始化"""
        self.api_key = api_key or DEEPSEEK_API_KEY
        if not self.api_key:
            print("  ⚠ DEEPSEEK_API_KEY 未配置")
        else:
            print("  ✓ DeepSeek API 已配置")

    def write_article(self, video) -> Optional[str]:
        """
        使用 DeepSeek 将视频字幕转换为杂志风格文章
        Prompt 来自 zara 的 youtube-to-ebook 项目，一个字不改
        """
        if not self.api_key:
            print("  ⚠ DeepSeek API 未配置")
            return None

        if not video.transcript:
            print(f"  ⚠ 视频没有字幕，无法生成文章: {video.title}")
            return None

        print(f"  正在生成文章: {video.title[:50]}...")

        # zara 的 prompt，一个字不改
        prompt = f"""You are a skilled magazine writer. Transform this YouTube video transcript into a well-written, engaging article.

VIDEO TITLE: {video.title}
CHANNEL: {video.channel}
VIDEO URL: {video.url}

VIDEO DESCRIPTION:
{video.description}

TRANSCRIPT:
{video.transcript}

---

Remix this YouTube transcript into a magazine article. Guidelines:
- Use the video title and description to correct any transcription errors, especially names of people, companies, or technical terms. The description often contains the correct spellings.
- Start with an engaging headline (different from the video title)
- The audience is a curious individual who is generally smart but not a specialist or expert in the area mentioned in the video
- Highly engaging and readable. Wherever jargon or obscure references appear, explain them. Extremely well-written; think New Yorker or the Atlantic
- Capture the key insights, especially contrarian viewpoints, memorable anecdotes, and surprising insights. Preserve key quotes (clean up filler words or transcription errors).
- There's no fixed length requirement; it depends on the length of the original article as well as the insight density. Make your own judgment. This should be a satisfying long-read.
- Do NOT include phrases like "In this video" - write it as a standalone article. Assume the reader has not watched the video and has zero context about it. This article is meant to be as a replacement, not complement, for watching the video.

Format the article in clean markdown."""

        try:
            headers = {
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {self.api_key}'
            }
            data = {
                "model": MODEL,
                "messages": [
                    {"role": "user", "content": prompt}
                ],
                "max_tokens": 8192
            }

            response = requests.post(
                DEEPSEEK_API_URL,
                headers=headers,
                json=data,
                proxies=PROXIES,
                timeout=180
            )

            if response.status_code == 200:
                result = response.json()
                article = result['choices'][0]['message']['content']
                print(f"  ✓ 文章生成完成")
                return article
            else:
                print(f"  ✗ API 错误: {response.status_code} - {response.text[:200]}")
                return None

        except Exception as e:
            print(f"  ✗ 文章生成失败: {e}")
            return None

    def write_articles(self, videos: list) -> list[dict]:
        """批量生成文章"""
        print(f"\n正在生成 {len(videos)} 篇文章...")
        print("=" * 60)

        articles = []
        for video in videos:
            article = self.write_article(video)
            if article:
                articles.append({
                    "title": video.title,
                    "channel": video.channel,
                    "url": video.url,
                    "article": article,
                    "source_type": video.source_type
                })

        print("=" * 60)
        print(f"成功生成 {len(articles)} 篇文章")

        return articles


# 全局实例
_writer = None


def get_writer() -> ArticleWriter:
    """获取全局文章生成器"""
    global _writer
    if _writer is None:
        _writer = ArticleWriter()
    return _writer

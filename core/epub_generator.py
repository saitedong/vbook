"""
EPUB 生成模块
复用 zara 的 youtube-to-ebook 项目代码
"""
import os
from datetime import datetime
from ebooklib import epub
import markdown


def create_epub(articles: list[dict], output_dir: str = None) -> str:
    """
    创建 EPUB 电子书
    复用 zara 的代码，稍作调整以支持多来源

    Args:
        articles: 文章列表，每篇包含 title, channel, url, article, source_type
        output_dir: 输出目录，默认为 newsletters/

    Returns:
        生成的 EPUB 文件路径
    """
    if output_dir is None:
        output_dir = os.path.join(os.path.dirname(__file__), '..', 'newsletters')

    os.makedirs(output_dir, exist_ok=True)

    today = datetime.now().strftime("%B %d, %Y")
    filename = f"weekly_digest_{datetime.now().strftime('%Y%m%d')}.epub"
    filepath = os.path.join(output_dir, filename)

    # 创建电子书
    book = epub.EpubBook()

    # 设置元数据
    book.set_identifier(f"weekly-digest-{datetime.now().strftime('%Y%m%d%H%M%S')}")
    book.set_title(f"VBook Digest - {today}")
    book.set_language("en")
    book.add_author("VBook")

    # CSS 样式（来自 zara 项目）
    style = """
    body {
        font-family: Georgia, serif;
        line-height: 1.6;
        padding: 1em;
    }
    h1 {
        font-size: 1.5em;
        margin-top: 1em;
        border-bottom: 1px solid #ccc;
        padding-bottom: 0.3em;
    }
    h2 {
        font-size: 1.3em;
        margin-top: 1em;
    }
    h3 {
        font-size: 1.1em;
    }
    .intro {
        background: #f5f5f5;
        padding: 1em;
        border-left: 3px solid #666;
        margin-bottom: 1.5em;
        font-size: 0.95em;
    }
    .source-tag {
        font-size: 0.8em;
        color: #666;
        margin-bottom: 0.5em;
    }
    .watch-link {
        margin-top: 1.5em;
        padding: 0.5em;
        background: #f0f0f0;
        display: block;
    }
    """

    nav_css = epub.EpubItem(
        uid="style_nav",
        file_name="style/nav.css",
        media_type="text/css",
        content=style
    )
    book.add_item(nav_css)

    chapters = []

    # 为每篇文章创建章节
    for i, article in enumerate(articles):
        # 转换 markdown 为 HTML
        article_html = markdown.markdown(article['article'])

        # 来源标签
        source_tag = {
            'youtube': 'YouTube',
            'bilibili': 'B站',
            'podcast': '播客'
        }.get(article.get('source_type', ''), '视频')

        chapter_content = f"""
        <html>
        <head>
            <link rel="stylesheet" type="text/css" href="style/nav.css"/>
        </head>
        <body>
            <div class="source-tag">来源: {source_tag}</div>
            <div class="intro">
                <p><em>本文基于 "<strong>{article['title']}</strong>" ({article['channel']})</em></p>
            </div>
            {article_html}
            <p class="watch-link">原链接: {article['url']}</p>
        </body>
        </html>
        """

        chapter = epub.EpubHtml(
            title=article['title'][:50],
            file_name=f"chapter_{i+1}.xhtml",
            lang="en"
        )
        chapter.content = chapter_content
        chapter.add_item(nav_css)

        book.add_item(chapter)
        chapters.append(chapter)

    # 创建目录
    book.toc = tuple(chapters)

    # 添加导航文件
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())

    # 设置阅读顺序
    book.spine = ["nav"] + chapters

    # 写入 EPUB 文件
    epub.write_epub(filepath, book)

    print(f"  ✓ EPUB 已创建: {filename}")
    return filepath

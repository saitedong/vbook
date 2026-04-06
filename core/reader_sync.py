"""
Readwise Reader 自动同步模块
自动从 Reader 的 Later 列表获取视频/播客 → 提取字幕 → 生成文章 → 制作 EPUB → 发送回 Reader
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.readwise_reader import ReadwiseReaderClient, READWISE_EMAIL
from core.extractors import get_manager, VideoInfo
from core.article_writer import get_writer
from core.epub_generator import create_epub
from core.email_sender import send_newsletter
from core.subscription import SubscriptionManager


def run_reader_sync(dry_run: bool = False, limit: int = None):
    """
    从 Readwise Reader 的 Later 列表同步视频和播客内容

    Args:
        dry_run: 仅列出待处理项目，不实际处理
        limit: 限制处理数量
    """
    print("=" * 60)
    print("  VBOOK - READWISE READER 自动同步")
    print("=" * 60)

    # 初始化
    try:
        reader_client = ReadwiseReaderClient()
    except ValueError as e:
        print(f"\n  ❌ {e}")
        return

    extractor_manager = get_manager()
    article_writer = get_writer()
    sub_manager = SubscriptionManager()

    # 获取 New 和 Later 列表中的视频和播客
    all_items = []
    for loc in ["new", "later"]:
        items = reader_client.fetch_video_and_podcast_items(location=loc)
        all_items.extend(items)
    # 去重（同一文档可能在多个位置出现）
    seen_ids = set()
    deduped = []
    for item in all_items:
        doc_id = item.get("id", "")
        if doc_id not in seen_ids:
            seen_ids.add(doc_id)
            deduped.append(item)
    all_items = deduped

    if not all_items:
        print("\n  Reader Later 列表中没有视频或播客内容。")
        print("=" * 60)
        return

    # 过滤已处理的项目
    pending_items = []
    for item in all_items:
        source_url = item.get("source_url", "")
        doc_id = item.get("id", "")
        title = item.get("title", "未知标题")

        # 检查是否已有 vbook 或 vbook-skip 标签
        if ReadwiseReaderClient.has_tag(item, "vbook") or ReadwiseReaderClient.has_tag(item, "vbook-skip"):
            continue

        # 检查本地是否已处理（通过 URL 匹配）
        if _is_url_processed(sub_manager, source_url):
            continue

        pending_items.append(item)

    print(f"\n  📋 待处理: {len(pending_items)} 个项目（已过滤已处理内容）")

    if limit and len(pending_items) > limit:
        pending_items = pending_items[:limit]
        print(f"  📋 已限制为前 {limit} 个")

    if not pending_items:
        print("\n  没有新内容需要处理。")
        print("=" * 60)
        return

    # 列出待处理项目
    print("\n  待处理列表:")
    print("-" * 60)
    for i, item in enumerate(pending_items, 1):
        category = item.get("category", "unknown")
        title = item.get("title", "未知标题")
        source_url = item.get("source_url", "")
        print(f"  {i}. [{category}] {title[:50]}")
        print(f"     {source_url[:70]}")
    print("-" * 60)

    if dry_run:
        print("\n  🔍 Dry run 模式，不执行实际操作。")
        print("=" * 60)
        return

    # 逐条处理
    success_count = 0
    fail_count = 0

    for i, item in enumerate(pending_items, 1):
        title = item.get("title", "未知标题")
        source_url = item.get("source_url", "")
        doc_id = item.get("id", "")
        category = item.get("category", "unknown")

        print(f"\n{'='*60}")
        print(f"  [{i}/{len(pending_items)}] 处理: {title[:50]}")
        print(f"  类型: {category} | URL: {source_url[:60]}")
        print(f"{'='*60}")

        success = _process_single_item(
            item=item,
            extractor_manager=extractor_manager,
            article_writer=article_writer,
            reader_client=reader_client,
            sub_manager=sub_manager,
        )

        if success:
            success_count += 1
            print(f"  ✅ 处理成功")
        else:
            fail_count += 1
            print(f"  ❌ 处理失败，下次运行将重试")

    # 总结
    print(f"\n{'='*60}")
    print(f"  同步完成!")
    print(f"  成功: {success_count} | 失败: {fail_count} | 总计: {len(pending_items)}")
    print(f"{'='*60}")


def _process_single_item(
    item: dict,
    extractor_manager,
    article_writer,
    reader_client: ReadwiseReaderClient,
    sub_manager: SubscriptionManager,
) -> bool:
    """
    处理单个 Readwise Reader 项目

    Returns:
        是否处理成功
    """
    source_url = item.get("source_url", "")
    doc_id = item.get("id", "")
    title = item.get("title", "未知标题")
    author = item.get("author", "未知作者")

    # 1. 检查链接类型是否支持（不支持则打 vbook-skip 标签，避免每天无效重试）
    if not extractor_manager.get_extractor(source_url):
        print(f"  ⚠ 不支持的链接类型，标记为 vbook-skip 以停止重试")
        reader_client.tag_document(doc_id, "vbook-skip")
        return False

    # 2. 提取字幕/转录
    print(f"\n  🎬 提取字幕...")
    try:
        video = extractor_manager.extract(source_url)
    except Exception as e:
        print(f"  ⚠ 字幕提取异常: {e}")
        return False

    if not video:
        print(f"  ⚠ 无法提取视频信息")
        return False

    if not video.transcript:
        print(f"  ⚠ 该内容没有可用字幕/转录")
        return False

    print(f"  ✓ 字幕提取成功 ({len(video.transcript)} 字符)")

    # 2. 生成文章
    print(f"\n  ✍️ 生成文章 (DeepSeek)...")
    result = article_writer.write_article(video)
    if not result:
        print(f"  ⚠ 文章生成失败")
        return False

    # 构建文章列表（write_article 返回 list[str]）
    detected_lang = getattr(video, '_detected_lang', 'en')
    articles = []

    if isinstance(result, str):
        articles.append({
            "title": video.title,
            "channel": video.channel,
            "url": video.url,
            "article": result,
            "source_type": video.source_type,
            "lang": detected_lang,
            "video_id": video.id,
        })
    elif isinstance(result, list):
        for idx, article_text in enumerate(result, 1):
            part_title = f"{video.title} 第{idx}部分" if len(result) > 1 and detected_lang == 'zh' else \
                         f"{video.title} Part {idx}" if len(result) > 1 else video.title
            articles.append({
                "title": part_title,
                "channel": video.channel,
                "url": video.url,
                "article": article_text,
                "source_type": video.source_type,
                "lang": detected_lang,
                "video_id": video.id,
            })

    if not articles:
        print(f"  ⚠ 未生成任何文章")
        return False

    print(f"  ✓ 生成 {len(articles)} 篇文章")

    # 3. 创建 EPUB
    print(f"\n  📚 创建 EPUB...")
    try:
        epub_path = create_epub(articles)
    except Exception as e:
        print(f"  ⚠ EPUB 创建失败: {e}")
        return False

    if not os.path.exists(epub_path):
        print(f"  ⚠ EPUB 文件不存在")
        return False

    print(f"  ✓ EPUB 创建成功 ({os.path.getsize(epub_path)} bytes)")

    # 4. 发送到 Readwise Reader
    print(f"\n  📧 发送到 Readwise Reader ({READWISE_EMAIL})...")
    try:
        success = send_newsletter(
            articles,
            epub_path,
            recipient_email=READWISE_EMAIL,
        )
    except Exception as e:
        print(f"  ⚠ 邮件发送异常: {e}")
        success = False

    # 清理临时 EPUB 文件
    try:
        os.remove(epub_path)
    except:
        pass

    if not success:
        print(f"  ⚠ 邮件发送失败")
        return False

    print(f"  ✓ 邮件发送成功")

    # 5. 给 Reader 中的文档打标签
    print(f"\n  🏷️ 给 Reader 文档打 vbook 标签...")
    reader_client.tag_document(doc_id, "vbook")

    # 6. 标记为本地已处理
    sub_manager.mark_processed(video)

    return True


def _is_url_processed(sub_manager: SubscriptionManager, url: str) -> bool:
    """通过 URL 检查是否已在本地处理过"""
    for record in sub_manager.processed_videos:
        # processed.json 中没有直接存 URL，但可以通过 video_id 间接匹配
        # 这里简单地通过 video_id 在 URL 中出现来做模糊匹配
        video_id = record.get('video_id', '')
        if video_id and video_id in url:
            return True
    return False

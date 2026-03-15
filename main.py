"""
主流程模块
整合所有组件：获取视频 → 提取字幕 → 生成文章 → 制作 EPUB → 发送邮件
"""
import os
import sys
from datetime import datetime

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.extractors import get_manager, VideoInfo
from core.article_writer import get_writer
from core.epub_generator import create_epub
from core.email_sender import send_newsletter, test_email_configuration, RECIPIENT_EMAIL
from core.subscription import SubscriptionManager
from core.md_generator import generate_md_files_for_articles


def get_download_folder() -> str:
    """
    获取用户下载文件夹路径
    跨平台支持: macOS, Windows, Linux
    """
    import os
    import platform

    system = platform.system()

    if system == "Windows":
        # Windows: 使用 USERPROFILE 环境变量
        user_profile = os.environ.get("USERPROFILE", "")
        if user_profile:
            download_folder = os.path.join(user_profile, "Downloads")
            if os.path.exists(download_folder):
                return download_folder
    elif system == "Darwin":  # macOS
        # macOS: ~/Downloads
        home = os.path.expanduser("~")
        download_folder = os.path.join(home, "Downloads")
        if os.path.exists(download_folder):
            return download_folder
    else:  # Linux 或其他 Unix-like 系统
        home = os.path.expanduser("~")
        download_folder = os.path.join(home, "Downloads")
        if os.path.exists(download_folder):
            return download_folder

    # 如果找不到下载文件夹，使用当前目录
    print(f"⚠ 未找到下载文件夹，使用当前目录: {os.getcwd()}")
    return os.getcwd()

def run_weekly_digest():
    """
    运行周刊生成流程
    """
    print("=" * 60)
    print("  VBOOK - WEEKLY DIGEST GENERATOR")
    print("=" * 60)
    
    # 初始化
    extractor_manager = get_manager()
    article_writer = get_writer()
    sub_manager = SubscriptionManager()
    
    print(f"  已处理视频: {sub_manager.get_processed_count()} 个")
    print(f"  订阅频道: {len(sub_manager.get_subscriptions())} 个")
    print(f"  待处理视频: {len(sub_manager.get_pending_videos())} 个")
    
    # 收集所有待处理的视频
    all_videos: list[VideoInfo] = []
    
    # 1. 从订阅频道获取新视频
    print("\n📺 STEP 1: 获取订阅频道新视频...\n")
    for sub in sub_manager.get_subscriptions():
        print(f"  检查频道: {sub.name or sub.url}")
        try:
            videos = extractor_manager.get_channel_videos(sub.url, limit=5)
            for video in videos:
                # 过滤已处理的视频
                if not sub_manager.is_processed(video.id):
                    all_videos.append(video)
        except Exception as e:
            print(f"  ⚠ 获取失败: {e}")
    
    # 2. 添加手动提交的视频
    print("\n📝 STEP 2: 处理手动添加的视频...\n")
    for url in sub_manager.get_pending_videos():
        print(f"  处理: {url[:60]}...")
        try:
            video = extractor_manager.extract(url)
            if video and video.transcript:
                # 对于手动添加的视频，不检查是否已处理，强制重新生成
                all_videos.append(video)
                print(f"  ✓ 已添加（强制重新生成）")
            elif video:
                print(f"  ⚠ 视频没有字幕，跳过: {video.title}")
        except Exception as e:
            print(f"  ⚠ 处理失败: {e}")
    
    if not all_videos:
        print("\n没有新视频需要处理。")
        print("=" * 60)
        return None
    
    print(f"\n  → 共 {len(all_videos)} 个新视频待处理\n")
    
    # 3. 提取字幕
    print("\n🎬 STEP 3: 提取字幕...\n")
    videos_with_transcripts = []
    
    for video in all_videos:
        if video.transcript:
            # 已经有字幕的（手动添加的视频）
            videos_with_transcripts.append(video)
        else:
            # 需要提取字幕的
            print(f"  提取字幕: {video.title[:50]}...")
            full_video = extractor_manager.extract(video.url)
            if full_video and full_video.transcript:
                videos_with_transcripts.append(full_video)
                print(f"  ✓ 字幕提取成功")
            else:
                print(f"  ⚠ 该视频没有可用字幕，跳过")
    
    if not videos_with_transcripts:
        print("\n没有视频有可用字幕。")
        return None
    
    print(f"\n  → {len(videos_with_transcripts)} 个视频有字幕\n")
    
    # 4. 生成文章
    print("\n✍️ STEP 4: 生成文章 (DeepSeek)...\n")
    articles = article_writer.write_articles(videos_with_transcripts)
    
    if not articles:
        print("\n文章生成失败。")
        # 诊断每个视频
        print("诊断失败原因:")
        for i, video in enumerate(videos_with_transcripts, 1):
            print(f"\n  {i}. {video.title[:60]}...")
            print(f"     频道: {video.channel}")
            print(f"     转录长度: {len(video.transcript) if video.transcript else 0} 字符")
            if not video.transcript:
                print(f"     ⚠ 无转录文本")
            else:
                # 尝试单独生成以获取更多错误信息
                print(f"     尝试单独生成文章...")
                try:
                    result = article_writer.write_article(video)
                    if result:
                        if isinstance(result, str):
                            # 单个文章字符串
                            print(f"     ✓ 单独生成成功 ({len(result)} 字符)")
                        elif isinstance(result, list):
                            # 多个文章字符串（转录被分割）
                            total_chars = sum(len(article) for article in result)
                            print(f"     ✓ 单独生成成功 ({len(result)} 个部分, 共 {total_chars} 字符)")
                        else:
                            print(f"     ✓ 单独生成成功 (未知类型)")
                    else:
                        print(f"     ✗ 单独生成失败")
                except Exception as e:
                    print(f"     ✗ 异常: {e}")
        return None
    
    # 5. 为文章添加视频ID信息
    print("\n📝 STEP 5: 增强文章数据...\n")

    # 创建URL到VideoInfo的映射以获取video_id
    videos_by_url = {video.url: video for video in videos_with_transcripts}

    # 为每篇文章添加video_id
    enhanced_articles = []
    for article in articles:
        enhanced_article = article.copy()
        video_info = videos_by_url.get(article['url'])
        if video_info:
            enhanced_article['video_id'] = video_info.id
        enhanced_articles.append(enhanced_article)

    articles = enhanced_articles
    print(f"  ✓ 为 {len(articles)} 篇文章添加了视频ID")

    # 6. 生成MD文件
    print("\n📄 STEP 6: 生成Markdown文件...\n")
    md_files = generate_md_files_for_articles(articles)
    print(f"  ✓ 生成 {len(md_files)} 个MD文件")

    # 7. 生成 EPUB
    print("\n📚 STEP 7: 生成 EPUB...\n")
    epub_path = create_epub(articles)
    print(f"  EPUB 文件路径: {epub_path}")
    print(f"  EPUB 文件存在: {os.path.exists(epub_path)}")
    if os.path.exists(epub_path):
        print(f"  EPUB 文件大小: {os.path.getsize(epub_path)} bytes")
    
    # 8. 发送邮件
    print("\n📧 STEP 8: 发送邮件...\n")
    print(f"  文章数量: {len(articles)}")
    print(f"  Markdown文件: {len(md_files)} 个")
    print(f"  收件人: {RECIPIENT_EMAIL}")
    success = send_newsletter(articles, epub_path, md_files=md_files)
    
    # 7. 更新状态
    if success:
        for video in videos_with_transcripts:
            sub_manager.mark_processed(video)
        sub_manager.clear_pending()
        print(f"\n  ✓ 已标记 {len(videos_with_transcripts)} 个视频为已处理")
    
        # 清理临时 EPUB 文件（只在成功时）
        try:
            os.remove(epub_path)
            print(f"  ✓ 已清理临时 EPUB 文件")
        except:
            pass
    else:
        print(f"\n  ⚠ 邮件发送失败")
        print("  正在将 EPUB 文件保存到下载文件夹...")
    
        try:
            # 获取下载文件夹路径
            download_folder = get_download_folder()
            # 生成新的文件名，包含时间戳
            import datetime
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"vbook_newsletter_{timestamp}.epub"
            destination = os.path.join(download_folder, filename)
    
            # 复制文件到下载文件夹
            import shutil
            shutil.copy(epub_path, destination)
            print(f"  ✓ EPUB 文件已保存到: {destination}")
            print(f"    原始文件: {epub_path}")
    
        except Exception as e:
            print(f"  ⚠ 无法保存到下载文件夹: {e}")
            print(f"  EPUB 文件保留在: {epub_path}")
    
    print("\n" + "=" * 60)
    print("  完成!")
    print("=" * 60)
    
    return articles
    
    
def add_video(url: str) -> bool:
    """
    添加单个视频到待处理列表

    Args:
        url: 视频链接

    Returns:
        是否添加成功
    """
    extractor_manager = get_manager()

    # 检查链接是否支持
    if not extractor_manager.get_extractor(url):
        print(f"不支持的链接类型: {url}")
        return False

    sub_manager = SubscriptionManager()
    sub_manager.add_pending(url)
    print(f"✓ 已添加到待处理列表: {url}")
    print("  下次运行周刊时会一起处理")
    return True


def add_subscription(url: str) -> bool:
    """
    添加订阅

    Args:
        url: 频道链接

    Returns:
        是否添加成功
    """
    extractor_manager = get_manager()

    # 检查链接是否支持
    if not extractor_manager.get_extractor(url):
        print(f"不支持的链接类型: {url}")
        return False

    sub_manager = SubscriptionManager()
    if sub_manager.add_subscription(url):
        print(f"✓ 已添加订阅: {url}")
        return True
    else:
        print(f"该订阅已存在: {url}")
        return False


def list_subscriptions():
    """列出所有订阅"""
    sub_manager = SubscriptionManager()
    subs = sub_manager.get_subscriptions()

    print("\n订阅列表:")
    print("-" * 60)
    for i, sub in enumerate(subs, 1):
        print(f"{i}. [{sub.source_type}] {sub.name or sub.url}")
    print("-" * 60)
    print(f"共 {len(subs)} 个订阅")


def list_pending():
    """列出待处理视频"""
    sub_manager = SubscriptionManager()
    pending = sub_manager.get_pending_videos()

    print("\n待处理视频:")
    print("-" * 60)
    for i, url in enumerate(pending, 1):
        print(f"{i}. {url}")
    print("-" * 60)
    print(f"共 {len(pending)} 个待处理视频")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="VBook - 视频转电子书")
    parser.add_argument('command', nargs='?', default='run',
                        choices=['run', 'list', 'pending', 'add', 'test-email', 'reader-sync'],
                        help='命令: run=生成周刊, list=列出订阅, pending=列出待处理, add=添加视频, test-email=测试邮件配置, reader-sync=从Readwise Reader同步')
    parser.add_argument('url', nargs='?', help='视频URL (用于 add 命令)')
    parser.add_argument('--dry-run', action='store_true', help='仅列出待处理项目，不实际处理')
    parser.add_argument('--limit', type=int, help='限制处理数量')

    args = parser.parse_args()

    if args.command == 'run':
        run_weekly_digest()
    elif args.command == 'list':
        list_subscriptions()
    elif args.command == 'pending':
        list_pending()
    elif args.command == 'add':
        if args.url:
            add_video(args.url)
        else:
            print("请提供视频URL")
    elif args.command == 'test-email':
        print("测试邮件配置...")
        print("=" * 60)
        success, message = test_email_configuration()
        if success:
            print("\n✅ 邮件配置测试成功！")
        else:
            print(f"\n❌ 邮件配置测试失败: {message}")
    elif args.command == 'reader-sync':
        from core.reader_sync import run_reader_sync
        run_reader_sync(dry_run=args.dry_run, limit=args.limit)

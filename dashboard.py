"""
VBook - Web Dashboard
将 YouTube、B站视频和播客转换为精美的 EPUB 电子书
"""
import streamlit as st
import os
import sys
import json
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.extractors import get_manager
from core.subscription import SubscriptionManager
from main import run_weekly_digest, add_video, add_subscription
from core.opml_parser import parse_opml_file, extract_rss_links, validate_opml_content, parse_text_rss_links, batch_add_subscriptions
from core.obsidian_integration import validate_obsidian_config, send_to_obsidian
from core.md_generator import generate_md_files_for_articles

# 页面配置
st.set_page_config(
    page_title="VBook",
    page_icon="📖",
    layout="wide"
)

# 自定义样式 - 深色背景适配
st.markdown("""
<style>
    .main-title {
        font-size: 2.5rem;
        font-weight: 700;
        color: #ffffff;
        margin-bottom: 0.5rem;
    }
    .sub-title {
        font-size: 1.1rem;
        color: #a0a0a0;
        margin-bottom: 2rem;
    }
    .section-header {
        font-size: 1.25rem;
        font-weight: 600;
        color: #ffffff;
        margin-top: 1.5rem;
        margin-bottom: 1rem;
        border-bottom: 2px solid #3b82f6;
        padding-bottom: 0.5rem;
    }
    .stat-card {
        background: linear-gradient(135deg, #3b82f6 0%, #2563eb 100%);
        border-radius: 12px;
        padding: 1.5rem;
        text-align: center;
        color: white;
        box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.3);
    }
    .stat-number {
        font-size: 2.5rem;
        font-weight: 700;
        color: #fff;
    }
    .stat-label {
        color: rgba(255, 255, 255, 0.9);
        font-size: 0.95rem;
        font-weight: 500;
    }
    .video-item {
        background: rgba(255, 255, 255, 0.1);
        border-radius: 8px;
        padding: 1rem 1.25rem;
        margin-bottom: 0.75rem;
        border-left: 4px solid #3b82f6;
    }
    .video-title {
        font-weight: 600;
        color: #ffffff;
        font-size: 0.95rem;
    }
    .video-url {
        font-size: 0.85rem;
        color: #a0a0a0;
        margin-top: 0.25rem;
    }
    .stButton>button {
        border-radius: 8px;
        font-weight: 500;
    }
    .stTextInput>div>div>input {
        border-radius: 6px;
    }
    .stTextArea>div>div>textarea {
        border-radius: 6px;
    }
    /* 深色背景适配 */
    .stMarkdown, .stText {
        color: #e0e0e0 !important;
    }
    label {
        color: #c0c0c0 !important;
        font-weight: 500;
    }
    /* 列表和段落 */
    .stMarkdown p, .stMarkdown li {
        color: #d0d0d0;
    }
    /* expander */
    .streamlit-expanderHeader {
        color: #e0e0e0 !important;
    }
</style>
""", unsafe_allow_html=True)


def get_video_title(url: str) -> tuple:
    """获取视频标题"""
    try:
        manager = get_manager()
        extractor = manager.get_extractor(url)
        if extractor:
            import subprocess
            proxy = os.getenv('HTTP_PROXY') or 'http://127.0.0.1:7890'
            cmd = ['yt-dlp', '--get-title', '--proxy', proxy, url]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if result.returncode == 0:
                return result.stdout.strip(), None
    except Exception as e:
        pass
    return None, url


def get_pending_with_titles() -> list:
    """获取待处理视频列表（包含标题）"""
    sub_manager = SubscriptionManager()
    pending = sub_manager.get_pending_videos()

    result = []
    for url in pending:
        title, _ = get_video_title(url)
        result.append({
            'url': url,
            'title': title or '加载中...'
        })
    return result


def get_newsletter_archive():
    """获取归档的周刊列表"""
    archive_dir = os.path.join(os.path.dirname(__file__), 'newsletters')
    if not os.path.exists(archive_dir):
        return []

    archives = []
    for filename in os.listdir(archive_dir):
        if filename.endswith('.json'):
            filepath = os.path.join(archive_dir, filename)
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    archives.append(data)
            except:
                pass

    archives.sort(key=lambda x: x.get('timestamp', ''), reverse=True)
    return archives


def load_env_config():
    """加载当前环境变量配置"""
    env_path = os.path.join(os.path.dirname(__file__), '.env')
    config = {}

    if os.path.exists(env_path):
        with open(env_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    config[key.strip()] = value.strip()

    return config


def save_env_config(config: dict):
    """保存环境变量配置"""
    env_path = os.path.join(os.path.dirname(__file__), '.env')

    with open(env_path, 'w', encoding='utf-8') as f:
        f.write("# ===========================================\n")
        f.write("# VBook 配置文件\n")
        f.write("# ===========================================\n\n")

        f.write("# DeepSeek API (文章生成)\n")
        f.write(f"DEEPSEEK_API_KEY={config.get('DEEPSEEK_API_KEY', '')}\n\n")

        f.write("# Gmail 邮件发送\n")
        f.write(f"GMAIL_ADDRESS={config.get('GMAIL_ADDRESS', '')}\n")
        f.write(f"GMAIL_APP_PASSWORD={config.get('GMAIL_APP_PASSWORD', '')}\n\n")

        f.write("# 腾讯云 ASR (播客语音转文字)\n")
        f.write(f"TENCENT_SECRET_ID={config.get('TENCENT_SECRET_ID', '')}\n")
        f.write(f"TENCENT_SECRET_KEY={config.get('TENCENT_SECRET_KEY', '')}\n\n")

        f.write("# 收件邮箱 (EPUB 发送目标)\n")
        f.write(f"RECIPIENT_EMAIL={config.get('RECIPIENT_EMAIL', '')}\n\n")

        f.write("# Obsidian 配置\n")
        f.write(f"OBSIDIAN_VAULT_PATH={config.get('OBSIDIAN_VAULT_PATH', '')}\n")
        f.write(f"OBSIDIAN_FOLDER_NAME={config.get('OBSIDIAN_FOLDER_NAME', 'VBook')}\n")


def main():
    # 标题
    st.markdown('<p class="main-title">📖 VBook</p>', unsafe_allow_html=True)
    st.markdown('<p class="sub-title">将视频与播客转换为精美的 EPUB 电子书</p>', unsafe_allow_html=True)

    # 初始化
    sub_manager = SubscriptionManager()

    # 侧边栏
    st.sidebar.title("导航")
    page = st.sidebar.radio("导航菜单", ["首页", "添加视频", "订阅管理", "设置", "历史归档"])

    if page == "首页":
        show_home(sub_manager)
    elif page == "添加视频":
        show_add_video()
    elif page == "订阅管理":
        show_subscriptions(sub_manager)
    elif page == "设置":
        show_settings()
    elif page == "历史归档":
        show_archive()


def get_markdown_files():
    """获取最近生成的Markdown文件列表"""
    import glob
    md_dir = os.path.join(os.path.dirname(__file__), 'newsletters', 'markdown')
    if not os.path.exists(md_dir):
        return []

    md_files = glob.glob(os.path.join(md_dir, '*.md'))
    # 按修改时间排序，最新的在前
    md_files.sort(key=os.path.getmtime, reverse=True)
    return md_files


def test_obsidian_configuration():
    """测试Obsidian配置"""
    config = validate_obsidian_config()
    if config['valid']:
        st.success(config['message'])
        return True
    else:
        st.error(config['message'])
        return False


def show_home(sub_manager):
    """首页"""
    st.markdown('<p class="section-header">概览</p>', unsafe_allow_html=True)

    # 统计卡片
    col1, col2, col3 = st.columns(3)

    with col1:
        st.markdown('<div class="stat-card">', unsafe_allow_html=True)
        st.markdown(f'<p class="stat-number">{len(sub_manager.get_subscriptions())}</p>', unsafe_allow_html=True)
        st.markdown('<p class="stat-label">订阅频道</p>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

    with col2:
        st.markdown('<div class="stat-card">', unsafe_allow_html=True)
        st.markdown(f'<p class="stat-number">{len(sub_manager.get_pending_videos())}</p>', unsafe_allow_html=True)
        st.markdown('<p class="stat-label">待处理视频</p>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

    with col3:
        st.markdown('<div class="stat-card">', unsafe_allow_html=True)
        st.markdown(f'<p class="stat-number">{sub_manager.get_processed_count()}</p>', unsafe_allow_html=True)
        st.markdown('<p class="stat-label">已处理视频</p>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

    # 生成按钮
    st.markdown('<p class="section-header">生成周刊</p>', unsafe_allow_html=True)

    col1, col2 = st.columns([3, 1])
    with col1:
        st.write("将处理所有订阅频道的新视频和待处理列表中的视频，生成 EPUB 并发送到邮箱。")

    with col2:
        if st.button("生成周刊", type="primary", use_container_width=True):
            with st.spinner("正在生成周刊..."):
                try:
                    articles = run_weekly_digest()
                    if articles:
                        st.success(f"周刊生成成功！共 {len(articles)} 篇文章")
                        st.rerun()
                    else:
                        st.info("没有新内容需要处理")
                except Exception as e:
                    st.error(f"生成失败: {e}")

    # 待处理视频
    st.markdown('<p class="section-header">待处理视频</p>', unsafe_allow_html=True)

    pending = sub_manager.get_pending_videos()
    if pending:
        for i, url in enumerate(pending[:10]):
            # 获取视频标题
            title = "加载中..."
            try:
                t, _ = get_video_title(url)
                if t:
                    title = t
            except:
                title = url

            st.markdown(f'''
            <div class="video-item">
                <div class="video-title">{i+1}. {title[:60]}{'...' if len(title) > 60 else ''}</div>
                <div class="video-url">{url}</div>
            </div>
            ''', unsafe_allow_html=True)

        if len(pending) > 10:
            st.write(f"... 还有 {len(pending) - 10} 个")
    else:
        st.write("暂无待处理视频")

    # Obsidian 集成
    st.markdown('<p class="section-header">Obsidian 集成</p>', unsafe_allow_html=True)

    col1, col2 = st.columns(2)
    with col1:
        if st.button("测试 Obsidian 配置", use_container_width=True):
            with st.spinner("测试配置中..."):
                test_obsidian_configuration()

    with col2:
        # 获取Markdown文件
        md_files = get_markdown_files()
        if md_files:
            latest_count = min(5, len(md_files))
            if st.button(f"发送最近 {latest_count} 个MD文件到 Obsidian", use_container_width=True):
                with st.spinner(f"正在发送 {latest_count} 个文件到 Obsidian..."):
                    files_to_send = md_files[:latest_count]
                    result = send_to_obsidian(files_to_send)
                    if result['success'] > 0:
                        st.success(f"成功发送 {result['success']} 个文件到 Obsidian")
                        if result['failed'] > 0:
                            st.warning(f"失败 {result['failed']} 个文件")
                    else:
                        st.error(f"发送失败: {result.get('error', '未知错误')}")
        else:
            st.info("暂无Markdown文件，请先生成周刊")


def show_add_video():
    """添加视频"""
    st.markdown('<p class="section-header">添加视频</p>', unsafe_allow_html=True)

    st.write("粘贴视频或播客链接，每次最多 20 个。支持 YouTube、B站视频链接，以及播客 RSS 链接。")

    urls_text = st.text_area(
        "视频链接（每行一个，最多 20 个）",
        placeholder="https://www.youtube.com/watch?v=xxx\nhttps://www.bilibili.com/video/BVxxx\nhttps://example.com/podcast.rss\nhttps://feeds.listennotes.com/xxx\n...",
        height=200
    )

    if st.button("添加到待处理列表", type="primary"):
        if urls_text:
            # 解析链接
            urls = [u.strip() for u in urls_text.strip().split('\n') if u.strip()]

            # 限制最多 20 个
            if len(urls) > 20:
                st.warning(f"最多支持 20 个链接，已截取前 20 个")
                urls = urls[:20]

            # 添加链接
            added = 0
            for url in urls:
                if add_video(url):
                    added += 1

            if added:
                st.success(f"已添加 {added} 个视频到待处理列表")
            else:
                st.warning("没有成功添加任何视频，请检查链接格式")
        else:
            st.warning("请输入视频链接")

    # 显示当前待处理
    st.markdown('<p class="section-header">当前待处理</p>', unsafe_allow_html=True)
    sub_manager = SubscriptionManager()
    pending = sub_manager.get_pending_videos()

    if pending:
        st.write(f"共 {len(pending)} 个待处理视频")
    else:
        st.write("暂无待处理视频")


def show_subscriptions(sub_manager):
    """订阅管理"""
    st.markdown('<p class="section-header">订阅管理</p>', unsafe_allow_html=True)

    # 添加订阅
    with st.expander("添加新订阅"):
        new_url = st.text_input("频道链接", placeholder="https://www.youtube.com/@channel 或 https://space.bilibili.com/xxx 或 https://example.com/podcast.rss")
        if st.button("添加订阅"):
            if new_url:
                success = add_subscription(new_url)
                if success:
                    st.success("添加成功！")
                    st.rerun()
                else:
                    st.warning("该订阅已存在或不支持的链接")
            else:
                st.warning("请输入链接")

    # 批量导入播客订阅
    with st.expander("批量导入播客订阅"):
        st.write("**方式一：上传 OPML 文件**")
        st.write("从 Readwise Reader、其他播客应用导出的 OPML 文件")
        uploaded_file = st.file_uploader("选择 OPML 文件", type=['opml', 'xml'])

        if uploaded_file is not None:
            try:
                content = uploaded_file.getvalue().decode('utf-8')
                if validate_opml_content(content):
                    rss_links = extract_rss_links(content)
                    if rss_links:
                        st.info(f"找到 {len(rss_links)} 个播客 RSS 链接")
                        if st.button("导入所有订阅", key="import_opml"):
                            results = batch_add_subscriptions(rss_links, add_subscription)
                            st.success(f"导入完成！成功: {results['added']}, 失败: {results['failed']}, 重复: {results['duplicates']}")
                            st.rerun()
                    else:
                        st.warning("OPML 文件中未找到 RSS 链接")
                else:
                    st.error("无效的 OPML 文件格式")
            except Exception as e:
                st.error(f"处理 OPML 文件失败: {e}")

        st.write("**方式二：批量粘贴 RSS 链接**")
        st.write("每行一个 RSS 链接，最多 20 个")
        batch_text = st.text_area(
            "批量 RSS 链接",
            placeholder="https://example.com/podcast1.rss\nhttps://feeds.listennotes.com/xxx\nhttps://example.com/podcast2.rss\n...",
            height=150
        )

        if batch_text:
            rss_links = parse_text_rss_links(batch_text)
            if rss_links:
                # 限制最多 20 个
                if len(rss_links) > 20:
                    st.warning(f"最多支持 20 个链接，已截取前 20 个")
                    rss_links = rss_links[:20]

                st.info(f"找到 {len(rss_links)} 个 RSS 链接")
                if st.button("批量导入链接", key="import_batch"):
                    results = batch_add_subscriptions(rss_links, add_subscription)
                    st.success(f"导入完成！成功: {results['added']}, 失败: {results['failed']}, 重复: {results['duplicates']}")
                    st.rerun()

    # 订阅列表
    st.markdown('<p class="section-header">当前订阅</p>', unsafe_allow_html=True)

    subs = sub_manager.get_subscriptions()
    if subs:
        for i, sub in enumerate(subs):
            col1, col2, col3 = st.columns([1, 3, 1])
            with col1:
                source_emoji = {
                    'youtube': '▶️',
                    'bilibili': '📺',
                    'podcast': '🎙️'
                }.get(sub.source_type, '📹')
                st.write(f"{source_emoji} {sub.source_type}")
            with col2:
                st.write(f"**{sub.name}**" if sub.name != sub.url else sub.url)
            with col3:
                if st.button("删除", key=f"del_{i}"):
                    sub_manager.remove_subscription(sub.url)
                    st.rerun()
    else:
        st.write("暂无订阅，请添加频道")


def show_settings():
    """设置"""
    st.markdown('<p class="section-header">设置</p>', unsafe_allow_html=True)

    config = load_env_config()

    with st.form("settings_form"):
        st.markdown("#### DeepSeek API（文章生成）")
        deepseek_key = st.text_input("API Key", value=config.get('DEEPSEEK_API_KEY', ''), type="password")

        st.markdown("#### Gmail 邮件发送")
        gmail_address = st.text_input("Gmail 地址", value=config.get('GMAIL_ADDRESS', ''))
        gmail_password = st.text_input("应用专用密码", value=config.get('GMAIL_APP_PASSWORD', ''), type="password")

        st.markdown("#### 腾讯云 ASR（播客语音转文字）")
        tencent_id = st.text_input("Secret ID", value=config.get('TENCENT_SECRET_ID', ''))
        tencent_key = st.text_input("Secret Key", value=config.get('TENCENT_SECRET_KEY', ''), type="password")

        st.markdown("#### 收件邮箱")
        recipient = st.text_input(
            "EPUB 发送目标邮箱",
            value=config.get('RECIPIENT_EMAIL', ''),
            help="支持多个邮箱，用逗号分隔，例如：email1@gmail.com,email2@gmail.com",
            placeholder="email1@gmail.com,email2@gmail.com,email3@gmail.com"
        )

        st.markdown("#### Obsidian 集成")
        obsidian_vault = st.text_input("Obsidian Vault 路径", value=config.get('OBSIDIAN_VAULT_PATH', ''),
                                       help="您的 Obsidian 库的完整路径，例如：/Users/username/Documents/Obsidian")
        obsidian_folder = st.text_input("Obsidian 文件夹名称", value=config.get('OBSIDIAN_FOLDER_NAME', 'VBook'),
                                       help="在 Obsidian 库中保存文件的文件夹名称")

        submitted = st.form_submit_button("保存设置", type="primary")

        if submitted:
            new_config = {
                'DEEPSEEK_API_KEY': deepseek_key,
                'GMAIL_ADDRESS': gmail_address,
                'GMAIL_APP_PASSWORD': gmail_password,
                'TENCENT_SECRET_ID': tencent_id,
                'TENCENT_SECRET_KEY': tencent_key,
                'RECIPIENT_EMAIL': recipient,
                'OBSIDIAN_VAULT_PATH': obsidian_vault,
                'OBSIDIAN_FOLDER_NAME': obsidian_folder
            }
            save_env_config(new_config)
            st.success("设置已保存！")


def show_archive():
    """历史归档"""
    st.markdown('<p class="section-header">历史归档</p>', unsafe_allow_html=True)

    archives = get_newsletter_archive()

    if not archives:
        st.write("暂无历史归档")
        return

    for archive in archives:
        with st.expander(f"📅 {archive.get('date', 'Unknown')} - {archive.get('article_count', 0)} 篇文章"):
            st.write(f"**生成时间:** {archive.get('timestamp', '')}")
            st.write("**文章列表:**")
            for title in archive.get('titles', []):
                st.write(f"- {title}")

            # 下载链接
            archive_dir = os.path.join(os.path.dirname(__file__), 'newsletters')
            epub_file = archive.get('epub_file')
            if epub_file:
                epub_path = os.path.join(archive_dir, epub_file)
                if os.path.exists(epub_path):
                    with open(epub_path, 'rb') as f:
                        st.download_button(
                            "下载 EPUB",
                            f,
                            file_name=epub_file,
                            mime="application/epub+zip"
                        )


if __name__ == "__main__":
    main()

"""
OPML 文件解析器
用于解析播客订阅 OPML 文件，提取 RSS 链接
"""
import xml.etree.ElementTree as ET
from typing import List, Dict, Optional
import re


def parse_opml_file(file_content: str) -> List[Dict[str, str]]:
    """
    解析 OPML 文件内容，提取订阅信息

    Args:
        file_content: OPML 文件内容字符串

    Returns:
        List[Dict[str, str]]: 包含 RSS 链接和播客信息的列表
        [
            {
                'title': '播客标题',
                'xml_url': 'RSS 链接',
                'html_url': '网页链接',
                'type': '播客类型'
            },
            ...
        ]
    """
    try:
        root = ET.fromstring(file_content)
    except ET.ParseError as e:
        raise ValueError(f"无法解析 OPML 文件: {e}")

    subscriptions = []

    # OPML 标准格式：outline 元素包含订阅信息
    # xmlUrl 属性包含 RSS 链接，text 或 title 包含标题
    for outline in root.iter('outline'):
        # 检查是否有 xmlUrl 属性（RSS 链接）
        xml_url = outline.get('xmlUrl')
        if not xml_url:
            continue

        # 提取标题
        title = outline.get('text') or outline.get('title') or 'Unknown Podcast'

        # 提取 HTML 链接
        html_url = outline.get('htmlUrl') or ''

        # 提取类型
        outline_type = outline.get('type') or ''

        subscriptions.append({
            'title': title,
            'xml_url': xml_url,
            'html_url': html_url,
            'type': outline_type
        })

    # 如果没有找到标准的 outline 元素，尝试其他格式
    if not subscriptions:
        subscriptions = _parse_alternative_opml_format(root)

    return subscriptions


def _parse_alternative_opml_format(root: ET.Element) -> List[Dict[str, str]]:
    """解析非标准格式的 OPML 文件"""
    subscriptions = []

    # 尝试查找 RSS 链接
    for elem in root.iter():
        # 检查元素文本中是否包含 RSS 链接
        if elem.text and ('http://' in elem.text or 'https://' in elem.text):
            # 提取所有 URL
            urls = re.findall(r'https?://[^\s<>"]+|www\.[^\s<>"]+', elem.text)
            for url in urls:
                # 检查是否是 RSS 链接
                if any(pattern in url.lower() for pattern in ['.rss', '.xml', 'feed', 'podcast']):
                    subscriptions.append({
                        'title': elem.get('text', 'Unknown') or 'Unknown Podcast',
                        'xml_url': url,
                        'html_url': '',
                        'type': 'podcast'
                    })

    return subscriptions


def extract_rss_links(file_content: str) -> List[str]:
    """
    从 OPML 文件中提取所有 RSS 链接

    Args:
        file_content: OPML 文件内容字符串

    Returns:
        List[str]: RSS 链接列表
    """
    subscriptions = parse_opml_file(file_content)
    return [sub['xml_url'] for sub in subscriptions if sub['xml_url']]


def validate_opml_content(file_content: str) -> bool:
    """
    验证文件内容是否为有效的 OPML

    Args:
        file_content: 文件内容字符串

    Returns:
        bool: 是否为有效的 OPML
    """
    try:
        root = ET.fromstring(file_content)
        # 检查根元素是否为 opml
        if root.tag != 'opml':
            return False
        # 检查是否有 body 元素
        body = root.find('body')
        return body is not None
    except (ET.ParseError, AttributeError):
        return False


def parse_text_rss_links(text: str) -> List[str]:
    """
    从文本中解析 RSS 链接（每行一个）

    Args:
        text: 文本内容，每行一个链接

    Returns:
        List[str]: RSS 链接列表
    """
    links = []
    for line in text.strip().split('\n'):
        line = line.strip()
        if not line:
            continue

        # 检查是否是有效的 URL
        if line.startswith('http://') or line.startswith('https://'):
            # 检查是否可能是 RSS 链接
            # 常见 RSS 模式：.rss, .xml, /feed, /rss, podcast, feeds
            line_lower = line.lower()
            rss_patterns = ['.rss', '.xml', '/feed', '/rss', 'podcast', 'feeds.', 'feed.']
            if any(pattern in line_lower for pattern in rss_patterns):
                links.append(line)
            # 否则跳过非 RSS 链接

    return links


def batch_add_subscriptions(rss_links: List[str], add_subscription_func) -> Dict[str, int]:
    """
    批量添加订阅

    Args:
        rss_links: RSS 链接列表
        add_subscription_func: 添加订阅的函数，接受 URL 参数并返回 bool

    Returns:
        Dict[str, int]: 添加结果统计
        {
            'total': 总链接数,
            'added': 成功添加数,
            'failed': 失败数,
            'duplicates': 重复数
        }
    """
    results = {
        'total': len(rss_links),
        'added': 0,
        'failed': 0,
        'duplicates': 0
    }

    processed_urls = set()

    for rss_link in rss_links:
        # 去重
        if rss_link in processed_urls:
            results['duplicates'] += 1
            continue

        processed_urls.add(rss_link)

        try:
            success = add_subscription_func(rss_link)
            if success:
                results['added'] += 1
            else:
                results['failed'] += 1
        except Exception:
            results['failed'] += 1

    return results
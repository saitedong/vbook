"""
Markdown file generation module
Creates individual MD files for each video/article
"""

import os
import re
from datetime import datetime
from typing import Dict, List, Optional
import hashlib


def create_slug(title: str, max_length: int = 80) -> str:
    """Convert title to URL-friendly slug"""
    # Remove file system illegal characters and special characters
    # Also support Chinese characters with re.UNICODE flag
    import string

    # First, remove file system illegal characters: <>:"/\|?*
    # Also remove control characters
    illegal_chars = '<>:"/\\|?*' + ''.join(chr(i) for i in range(32))  # Control characters
    for char in illegal_chars:
        title = title.replace(char, '')

    # Remove other special characters but keep Unicode letters and numbers
    slug = re.sub(r'[^\w\s-]', '', title.lower(), flags=re.UNICODE)
    slug = re.sub(r'[-\s]+', '-', slug).strip('-')

    # If slug is empty after processing (e.g., only Chinese with special chars),
    # use a simple hash as fallback
    if not slug:
        import hashlib
        slug = hashlib.md5(title.encode()).hexdigest()[:10]

    return slug[:max_length]


def extract_video_id_from_url(url: str) -> str:
    """Extract video ID from various platform URLs"""
    # YouTube formats
    youtube_patterns = [
        r'(?:youtube\.com/watch\?v=|youtu\.be/)([0-9A-Za-z_-]{11})',
        r'youtube\.com/embed/([0-9A-Za-z_-]{11})',
        r'youtube\.com/v/([0-9A-Za-z_-]{11})'
    ]

    for pattern in youtube_patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)

    # Bilibili formats
    bilibili_patterns = [
        r'bilibili\.com/video/(BV[0-9A-Za-z]{10})',
        r'bilibili\.com/video/(av\d+)',
        r'b23\.tv/[0-9A-Za-z]+'  # Short links, use MD5 hash
    ]

    for pattern in bilibili_patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)

    # Podcast or other audio - generate ID from URL hash
    return hashlib.md5(url.encode()).hexdigest()[:11]


def generate_md_filename(video_id: str, title: str, timestamp: str = None) -> str:
    """Generate standardized MD filename"""
    if not timestamp:
        timestamp = datetime.now().strftime("%Y%m%d")
    slug = create_slug(title)
    # Keep filename reasonable length but preserve more of the title
    if len(slug) > 60:
        slug = slug[:60]
    # Use more readable format: slug_timestamp.md (video_id removed for cleaner names)
    return f"{slug}_{timestamp}.md"


def create_md_file(article_data: Dict, output_dir: str) -> str:
    """
    Create markdown file from article data

    Args:
        article_data: Dictionary containing article info
            - title: Article title
            - channel: Channel name
            - url: Video URL
            - article: Markdown content
            - source_type: youtube/bilibili/podcast
            - video_id: Video identifier (optional, extracted from URL if not provided)
        output_dir: Directory to save MD file

    Returns:
        Path to created MD file
    """
    os.makedirs(output_dir, exist_ok=True)

    # Get or extract video ID
    video_id = article_data.get('video_id', '')
    if not video_id and 'url' in article_data:
        video_id = extract_video_id_from_url(article_data['url'])

    # Generate filename
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = generate_md_filename(video_id, article_data['title'], timestamp)
    filepath = os.path.join(output_dir, filename)

    # Create frontmatter metadata
    frontmatter = f"""---
title: "{article_data['title']}"
channel: "{article_data['channel']}"
url: "{article_data['url']}"
source_type: "{article_data.get('source_type', 'video')}"
date: "{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
video_id: "{video_id}"
---

"""

    # Combine frontmatter and article content
    content = frontmatter + article_data['article']

    # Write to file
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)

    return filepath


def generate_md_files_for_articles(articles: List[Dict], output_dir: str = None) -> List[str]:
    """
    Generate MD files for multiple articles

    Args:
        articles: List of article dictionaries
        output_dir: Output directory for MD files (default: newsletters/markdown/)

    Returns:
        List of paths to created MD files
    """
    if output_dir is None:
        # Default to newsletters/markdown subdirectory
        base_dir = os.path.join(os.path.dirname(__file__), '..', 'newsletters')
        output_dir = os.path.join(base_dir, 'markdown')

    os.makedirs(output_dir, exist_ok=True)

    md_files = []
    for article in articles:
        try:
            md_file = create_md_file(article, output_dir)
            md_files.append(md_file)
            print(f"  ✓ MD file created: {os.path.basename(md_file)}")
        except Exception as e:
            print(f"  ⚠ Failed to create MD file for {article.get('title', 'unknown')}: {e}")

    return md_files
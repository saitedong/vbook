"""
YouTube 字幕提取器
使用 yt-dlp 提取字幕
"""
import re
import subprocess
import json
import os
import tempfile
from typing import Optional
from .base import BaseExtractor, VideoInfo

# 代理设置 - 从环境变量读取，默认使用 127.0.0.1:7890
PROXY = os.getenv('HTTP_PROXY') or os.getenv('http_proxy') or 'http://127.0.0.1:7890'


class YouTubeExtractor(BaseExtractor):
    """YouTube 字幕提取器"""

    # YouTube URL 匹配模式
    PATTERNS = [
        r'(youtube\.com/watch\?v=|youtu\.be/)([a-zA-Z0-9_-]{11})',
        r'youtube\.com/@[\w-]+',
        r'youtube\.com/c/[\w-]+',
        r'youtube\.com/channel/UC[\w-]+',
    ]

    def can_handle(self, url: str) -> bool:
        """判断是否为 YouTube 链接"""
        # 检查域名
        if 'youtube.com' not in url and 'youtu.be' not in url:
            return False

        # 尝试提取视频ID，如果有视频ID或者是频道链接，则返回True
        video_id = self._get_video_id(url)
        if video_id:
            return True

        # 检查是否是频道链接（使用原始模式匹配）
        return any(re.search(p, url) for p in self.PATTERNS[1:])  # 跳过第一个视频ID模式

    def _get_video_id(self, url: str) -> Optional[str]:
        """从 URL 中提取视频 ID"""
        # 匹配 youtu.be/VIDEO_ID 格式
        match = re.search(r'youtu\.be/([a-zA-Z0-9_-]{11})', url)
        if match:
            return match.group(1)

        # 匹配 youtube.com/watch?v=VIDEO_ID 格式（v参数可以在任意位置）
        # 首先查找 v= 参数
        match = re.search(r'[?&]v=([a-zA-Z0-9_-]{11})', url)
        if match:
            return match.group(1)

        # 尝试其他可能的参数名
        match = re.search(r'[?&]vi?=([a-zA-Z0-9_-]{11})', url)
        if match:
            return match.group(1)

        return None

    def _run_yt_dlp(self, url: str, extra_args: list = None) -> dict:
        """运行 yt-dlp 命令"""
        cmd = ['yt-dlp', '--proxy', PROXY, '--quiet', '--no-warnings', '--dump-json']
        if extra_args:
            cmd.extend(extra_args)
        cmd.append(url)

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            if result.returncode == 0:
                return json.loads(result.stdout)
            else:
                print(f"  yt-dlp 返回错误: {result.stderr[:200] if result.stderr else 'Unknown error'}")
        except Exception as e:
            print(f"  yt-dlp error: {e}")
        return {}

    def extract(self, url: str) -> Optional[VideoInfo]:
        """提取视频信息和字幕"""
        video_id = self._get_video_id(url)
        if not video_id:
            print(f"  无法识别的 YouTube 链接: {url}")
            return None

        print(f"  正在获取 YouTube 视频信息: {video_id}")

        # 获取视频信息
        info = self._run_yt_dlp(url)
        if not info:
            return None

        video = VideoInfo(
            id=video_id,
            title=info.get('title', 'Unknown'),
            url=url,
            channel=info.get('channel', info.get('uploader', 'Unknown')),
            description=info.get('description', ''),
            source_type='youtube'
        )

        # 尝试获取字幕
        transcript = self._get_transcript(url, video_id)
        video.transcript = transcript

        return video

    def _get_transcript(self, url: str, video_id: str) -> Optional[str]:
        """获取视频字幕"""
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                # 输出文件名模板
                output_template = os.path.join(tmpdir, 'video')

                # 尝试下载字幕（优先中文，其次英文）
                # 使用 --write-auto-subs 下载自动生成的字幕
                langs_to_try = ['zh-Hans,zh-CN,zh', 'zh-Hant,zh-TW', 'zh', 'en', 'all']

                for lang in langs_to_try:
                    cmd = [
                        'yt-dlp', '--proxy', PROXY,
                        '--write-auto-subs', '--skip-download',
                        '--quiet', '--no-warnings',
                        '--sub-langs', lang,
                        '-o', output_template,
                        url
                    ]

                    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)

                    # 检查是否有字幕文件
                    for filename in os.listdir(tmpdir):
                        if filename.endswith(('.vtt', '.srt')):
                            filepath = os.path.join(tmpdir, filename)
                            with open(filepath, 'r', encoding='utf-8') as f:
                                content = f.read()
                                text = self._parse_subtitle(content)
                                if text and len(text) > 50:  # 至少有一些内容
                                    print(f"  ✓ 成功获取字幕 ({filename.split('.')[-2]})")
                                    return text

                # 如果以上都没找到，尝试不带语言限制
                cmd = [
                    'yt-dlp', '--proxy', PROXY,
                    '--write-subs', '--write-auto-subs', '--skip-download',
                    '--quiet', '--no-warnings',
                    '--sub-langs', 'all',
                    '-o', output_template,
                    url
                ]
                subprocess.run(cmd, capture_output=True, text=True, timeout=120)

                for filename in os.listdir(tmpdir):
                    if filename.endswith(('.vtt', '.srt')):
                        filepath = os.path.join(tmpdir, filename)
                        with open(filepath, 'r', encoding='utf-8') as f:
                            content = f.read()
                            text = self._parse_subtitle(content)
                            if text and len(text) > 50:
                                print(f"  ✓ 成功获取字幕 ({filename.split('.')[-2]})")
                                return text

        except Exception as e:
            print(f"  获取字幕失败: {e}")

        print(f"  ⚠ 该视频没有可用字幕")
        return None

    def _parse_subtitle(self, content: str) -> Optional[str]:
        """解析字幕文件，提取纯文本"""
        lines = content.split('\n')
        text_lines = []

        for line in lines:
            line = line.strip()
            # 跳过空行、时间码、序号、VTT 头部
            if not line:
                continue
            if line.startswith('WEBVTT'):
                continue
            if line.startswith('Kind:'):
                continue
            if line.startswith('Language:'):
                continue
            if line.startswith('NOTE'):
                continue
            if '-->' in line:
                continue
            if line.isdigit():
                continue
            # 清理 VTT 标签
            line = re.sub(r'<[^>]+>', '', line)
            line = re.sub(r'<c>', '', line)
            line = re.sub(r'</c>', '', line)
            if line:
                text_lines.append(line)

        # 合并重复行（字幕常有重复）
        unique_lines = []
        prev_line = None
        for line in text_lines:
            if line != prev_line:
                unique_lines.append(line)
                prev_line = line

        return ' '.join(unique_lines) if unique_lines else None

    def get_channel_videos(self, channel_url: str, limit: int = 10) -> list[VideoInfo]:
        """获取频道最近的视频列表"""
        print(f"  正在获取频道视频: {channel_url}")

        try:
            # 使用 yt-dlp 获取频道视频列表
            cmd = [
                'yt-dlp', '--proxy', PROXY, '--quiet', '--no-warnings', '--dump-json',
                '--flat-playlist', '--playlist-end', str(limit),
                channel_url
            ]

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)

            videos = []
            for line in result.stdout.strip().split('\n'):
                if not line:
                    continue
                try:
                    info = json.loads(line)
                    video = VideoInfo(
                        id=info.get('id', ''),
                        title=info.get('title', 'Unknown'),
                        url=f"https://www.youtube.com/watch?v={info.get('id', '')}",
                        channel=info.get('channel', 'Unknown'),
                        source_type='youtube'
                    )
                    videos.append(video)
                except json.JSONDecodeError:
                    continue

            print(f"  ✓ 获取到 {len(videos)} 个视频")
            return videos

        except Exception as e:
            print(f"  获取频道视频失败: {e}")
            return []

"""
B站字幕提取器
使用 yt-dlp 提取字幕
"""
import re
import subprocess
import json
import tempfile
import os
from typing import Optional
from .base import BaseExtractor, VideoInfo


class BilibiliExtractor(BaseExtractor):
    """B站字幕提取器"""

    # B站 URL 匹配模式
    PATTERNS = [
        r'bilibili\.com/video/BV[\w]+',
        r'bilibili\.com/video/av\d+',
        r'b23\.tv/[a-zA-Z0-9]+',
        r'space\.bilibili\.com/\d+',
    ]

    def can_handle(self, url: str) -> bool:
        """判断是否为 B站 链接"""
        return any(re.search(p, url) for p in self.PATTERNS)

    def _get_video_id(self, url: str) -> Optional[str]:
        """从 URL 中提取视频 BV 号"""
        match = re.search(r'BV[\w]+', url)
        if match:
            return match.group(0)
        match = re.search(r'av(\d+)', url)
        if match:
            return f"av{match.group(1)}"
        return None

    def _run_yt_dlp(self, url: str, extra_args: list = None) -> dict:
        """运行 yt-dlp 命令"""
        cmd = ['yt-dlp', '--quiet', '--no-warnings', '--dump-json']
        if extra_args:
            cmd.extend(extra_args)
        cmd.append(url)

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            if result.returncode == 0:
                return json.loads(result.stdout)
        except Exception as e:
            print(f"  yt-dlp error: {e}")
        return {}

    def extract(self, url: str) -> Optional[VideoInfo]:
        """提取视频信息和字幕"""
        # 如果是短链接，先解析
        if 'b23.tv' in url:
            url = self._resolve_short_url(url)
            if not url:
                return None

        video_id = self._get_video_id(url)
        if not video_id:
            print(f"  无法识别的 B站链接: {url}")
            return None

        print(f"  正在获取 B站视频信息: {video_id}")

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
            source_type='bilibili'
        )

        # 尝试获取字幕
        transcript = self._get_transcript(url)
        video.transcript = transcript

        return video

    def _resolve_short_url(self, url: str) -> Optional[str]:
        """解析 b23.tv 短链接"""
        try:
            import requests
            resp = requests.head(url, allow_redirects=True, timeout=10)
            return resp.url
        except Exception:
            return None

    def _get_transcript(self, url: str) -> Optional[str]:
        """获取视频字幕"""
        try:
            # 先检查可用字幕
            result = subprocess.run(
                ['yt-dlp', '--list-subs', '--quiet', '--no-warnings', url],
                capture_output=True, text=True, timeout=30
            )

            subs_output = result.stdout.lower()

            # 检查是否有字幕
            if 'subtitle' not in subs_output and len(subs_output.strip()) < 5:
                print(f"  ⚠ 该视频没有可用字幕")
                return None

            # 下载字幕
            with tempfile.TemporaryDirectory() as tmpdir:
                cmd = [
                    'yt-dlp', '--write-subs', '--skip-download',
                    '--quiet', '--no-warnings',
                    '-o', os.path.join(tmpdir, '%(id)s'),
                    '--sub-langs', 'all',
                    url
                ]

                subprocess.run(cmd, capture_output=True, timeout=60)

                # 读取字幕文件
                for filename in os.listdir(tmpdir):
                    if filename.endswith(('.vtt', '.srt', '.json')):
                        filepath = os.path.join(tmpdir, filename)
                        with open(filepath, 'r', encoding='utf-8') as f:
                            content = f.read()
                            text = self._parse_subtitle(content, filename.endswith('.json'))
                            if text:
                                print(f"  ✓ 成功获取字幕")
                                return text

        except Exception as e:
            print(f"  获取字幕失败: {e}")

        print(f"  ⚠ 该视频没有可用字幕")
        return None

    def _parse_subtitle(self, content: str, is_json: bool = False) -> Optional[str]:
        """解析字幕文件"""
        if is_json:
            try:
                data = json.loads(content)
                # B站 JSON 字幕格式
                if isinstance(data, list):
                    return ' '.join(item.get('text', '') for item in data)
                elif 'body' in data:
                    return ' '.join(item.get('content', '') for item in data['body'])
            except:
                pass

        # VTT/SRT 格式
        lines = content.split('\n')
        text_lines = []

        for line in lines:
            line = line.strip()
            if not line:
                continue
            if line.startswith('WEBVTT'):
                continue
            if '-->' in line:
                continue
            if line.isdigit():
                continue
            line = re.sub(r'<[^>]+>', '', line)
            if line:
                text_lines.append(line)

        unique_lines = []
        prev_line = None
        for line in text_lines:
            if line != prev_line:
                unique_lines.append(line)
                prev_line = line

        return ' '.join(unique_lines) if unique_lines else None

    def get_channel_videos(self, channel_url: str, limit: int = 10) -> list[VideoInfo]:
        """获取 UP 主最近的视频列表"""
        print(f"  正在获取 UP 主视频: {channel_url}")

        try:
            cmd = [
                'yt-dlp', '--quiet', '--no-warnings', '--dump-json',
                '--flat-playlist', '--playlist-end', str(limit),
                channel_url
            ]

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)

            videos = []
            for line in result.stdout.strip().split('\n'):
                if not line:
                    continue
                try:
                    info = json.loads(line)
                    video_id = self._get_video_id(info.get('url', ''))
                    video = VideoInfo(
                        id=video_id or info.get('id', ''),
                        title=info.get('title', 'Unknown'),
                        url=f"https://www.bilibili.com/video/{video_id}" if video_id else info.get('url', ''),
                        channel=info.get('channel', info.get('uploader', 'Unknown')),
                        source_type='bilibili'
                    )
                    videos.append(video)
                except json.JSONDecodeError:
                    continue

            print(f"  ✓ 获取到 {len(videos)} 个视频")
            return videos

        except Exception as e:
            print(f"  获取 UP 主视频失败: {e}")
            return []

"""
YouTube 字幕提取器
优先使用 youtube-transcript-api（无需 cookie），fallback 到 yt-dlp
"""
import re
import subprocess
import json
import os
import time
import tempfile
import requests
from typing import Optional
from dotenv import load_dotenv
from .base import BaseExtractor, VideoInfo

load_dotenv()

# 代理设置 - 从环境变量读取，默认使用 127.0.0.1:7890
PROXY = os.getenv('HTTP_PROXY') or os.getenv('http_proxy') or 'http://127.0.0.1:7890'

# Cookie 配置 - 用于绕过 YouTube bot 检测
# 优先级: YTDLP_COOKIES_FILE > YTDLP_COOKIES_BROWSER
# YTDLP_COOKIES_FILE: Netscape 格式 cookies.txt 的路径（推荐，用 "Get cookies.txt LOCALLY" 扩展导出）
# YTDLP_COOKIES_BROWSER: 从浏览器读取，可选: chrome, firefox, edge, chromium, brave, opera, vivaldi
YTDLP_COOKIES_FILE = os.getenv('YTDLP_COOKIES_FILE', '')
YTDLP_COOKIES_BROWSER = os.getenv('YTDLP_COOKIES_BROWSER', '')

# Groq Whisper API（字幕不可用时的音频转录 fallback）
GROQ_API_KEY = os.getenv('GROQ_API_KEY', '')
GROQ_WHISPER_MODEL = 'whisper-large-v3-turbo'
GROQ_MAX_FILE_MB = 25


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

    def _ytdlp_base(self) -> list:
        """返回 yt-dlp 基础命令（含代理、JS 运行时和可选 cookie）"""
        cmd = ['yt-dlp', '--proxy', PROXY, '--js-runtimes', 'node', '--remote-components', 'ejs:github']
        if YTDLP_COOKIES_FILE and os.path.exists(YTDLP_COOKIES_FILE):
            cmd += ['--cookies', YTDLP_COOKIES_FILE]
        elif YTDLP_COOKIES_BROWSER:
            cmd += ['--cookies-from-browser', YTDLP_COOKIES_BROWSER]
        return cmd

    def _run_yt_dlp(self, url: str, extra_args: list = None) -> dict:
        """运行 yt-dlp 命令"""
        cmd = self._ytdlp_base() + ['--quiet', '--no-warnings', '--dump-json']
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

    def _get_video_meta_oembed(self, video_id: str) -> dict:
        """通过 YouTube oEmbed 公开接口获取视频标题和作者（无需认证）"""
        try:
            resp = requests.get(
                'https://www.youtube.com/oembed',
                params={'url': f'https://www.youtube.com/watch?v={video_id}', 'format': 'json'},
                proxies={'http': PROXY, 'https': PROXY},
                timeout=15,
            )
            if resp.status_code == 200:
                return resp.json()
        except Exception as e:
            print(f"  ⚠ oEmbed 获取失败: {e}")
        return {}

    def extract(self, url: str) -> Optional[VideoInfo]:
        """提取视频信息和字幕"""
        video_id = self._get_video_id(url)
        if not video_id:
            print(f"  无法识别的 YouTube 链接: {url}")
            return None

        print(f"  正在获取 YouTube 视频信息: {video_id}")

        # 用 oEmbed 获取 metadata（公开接口，无需 cookie）
        meta = self._get_video_meta_oembed(video_id)
        if not meta:
            # fallback 到 yt-dlp（可能因 bot 检测失败）
            info = self._run_yt_dlp(url)
            if not info:
                return None
            meta = {'title': info.get('title', 'Unknown'), 'author_name': info.get('channel', info.get('uploader', 'Unknown'))}

        video = VideoInfo(
            id=video_id,
            title=meta.get('title', 'Unknown'),
            url=url,
            channel=meta.get('author_name', 'Unknown'),
            description='',
            source_type='youtube'
        )

        # 优先用 youtube-transcript-api（无需 cookie，能绕过 bot 检测）
        transcript = self._get_transcript_api(video_id, video.title)
        if not transcript:
            # fallback：yt-dlp 下载字幕文件
            transcript = self._get_transcript(url, video_id)
        if not transcript:
            print(f"  🎙️ 字幕不可用，尝试音频转录 (Groq Whisper)...")
            transcript = self._transcribe_audio_fallback(url, video.title)
        video.transcript = transcript

        return video

    def _get_transcript_api(self, video_id: str, title: str = '') -> Optional[str]:
        """用 youtube-transcript-api 获取字幕（无需 cookie，绕过 bot 检测）"""
        try:
            from youtube_transcript_api import YouTubeTranscriptApi, NoTranscriptFound, TranscriptsDisabled
            from youtube_transcript_api.proxies import GenericProxyConfig

            api = YouTubeTranscriptApi(proxy_config=GenericProxyConfig(
                http_url=PROXY, https_url=PROXY,
            ))

            transcript_list = api.list(video_id)

            # 按优先级选语言：中文 > 英文 > 任意
            preferred = ['zh-Hans', 'zh-CN', 'zh', 'zh-Hant', 'zh-TW', 'en']
            transcript = None
            for lang in preferred:
                try:
                    transcript = transcript_list.find_transcript([lang])
                    break
                except Exception:
                    continue
            if not transcript:
                # 取第一个可用的
                transcript = next(iter(transcript_list))

            snippets = transcript.fetch()
            text = ' '.join(s.text for s in snippets if s.text)
            if text and len(text) > 50:
                print(f"  ✓ 成功获取字幕（youtube-transcript-api, {transcript.language_code}）")
                return text
        except Exception as e:
            err = str(e)
            if 'TranscriptsDisabled' in type(e).__name__ or 'disabled' in err.lower():
                print(f"  ⚠ 该视频未开启字幕")
            elif 'NoTranscriptFound' in type(e).__name__:
                print(f"  ⚠ 未找到可用字幕")
            else:
                print(f"  ⚠ youtube-transcript-api 失败: {e}")
        return None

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
                    cmd = self._ytdlp_base() + [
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
                cmd = self._ytdlp_base() + [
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

    @staticmethod
    def _detect_lang_from_title(title: str) -> str:
        """根据标题中汉字数量判断语言"""
        chinese_chars = sum(1 for c in title if '\u4e00' <= c <= '\u9fff')
        return 'zh' if chinese_chars > 3 else 'en'

    def _transcribe_audio_fallback(self, url: str, title: str = '') -> Optional[str]:
        """当字幕不可用时，下载音频并通过 Groq Whisper 转录"""
        if not GROQ_API_KEY:
            print(f"  ⚠ GROQ_API_KEY 未配置，无法进行音频转录")
            return None

        tmp_dir = None
        tmp_path = None
        all_texts = []  # 放在 try 外，确保 except 中可访问部分转录结果
        try:
            # 用 yt-dlp 下载音频到临时目录
            tmp_dir = tempfile.mkdtemp()
            output_template = os.path.join(tmp_dir, 'audio.%(ext)s')

            cmd = self._ytdlp_base() + [
                '-x', '--audio-format', 'mp3',
                '--audio-quality', '9',  # 最低质量，减小体积
                '-o', output_template,
                url
            ]
            print(f"  📥 下载音频...")
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)

            # 不依赖 return code（yt-dlp 常因警告返回非零），而是检查文件
            audio_files = [f for f in os.listdir(tmp_dir) if f.endswith(('.mp3', '.m4a', '.webm', '.opus', '.wav'))]
            if not audio_files:
                print(f"  ⚠ 音频下载失败: {result.stderr[:200] if result.stderr else 'No audio file produced'}")
                return None

            tmp_path = os.path.join(tmp_dir, audio_files[0])
            file_size_mb = os.path.getsize(tmp_path) / (1024 * 1024)
            print(f"  ✓ 下载完成 ({file_size_mb:.1f} MB)")

            # 先压缩到 32kbps（统一质量），再按时长切片（Groq 限制 25 分钟/片）
            CHUNK_SECS = 1200  # 20 分钟，控制单片音频秒数（Groq 日限 7200s = 6片）
            compressed = tmp_path + '_compressed.mp3'
            print(f"  📦 压缩音频（32kbps）...")
            subprocess.run(
                ['ffmpeg', '-y', '-i', tmp_path, '-ar', '16000', '-ac', '1', '-b:a', '32k', compressed],
                capture_output=True, timeout=300
            )
            if os.path.exists(compressed):
                os.remove(tmp_path)
                tmp_path = compressed
                new_mb = os.path.getsize(tmp_path) / (1024 * 1024)
                print(f"  ✓ 压缩后 {new_mb:.1f}MB")

            # 获取时长，决定是否切片
            probe = subprocess.run(['ffmpeg', '-i', tmp_path], capture_output=True, text=True, timeout=30)
            duration_match = re.search(r'Duration:\s*(\d+):(\d+):([\d.]+)', probe.stderr)
            duration_s = 0
            if duration_match:
                h, m, s = int(duration_match.group(1)), int(duration_match.group(2)), float(duration_match.group(3))
                duration_s = h * 3600 + m * 60 + s

            # 生成切片列表（时长 <= CHUNK_SECS 就只有一片）
            chunks = []
            if duration_s > CHUNK_SECS:
                n_chunks = int(duration_s / CHUNK_SECS) + 1
                print(f"  ✂️ 音频 {duration_s/60:.0f} 分钟，切成 {n_chunks} 片转录...")
                for i in range(n_chunks):
                    chunk_path = tmp_path + f'_chunk{i}.mp3'
                    subprocess.run(
                        ['ffmpeg', '-y', '-i', tmp_path, '-ss', str(i * CHUNK_SECS),
                         '-t', str(CHUNK_SECS), '-c', 'copy', chunk_path],
                        capture_output=True, timeout=120
                    )
                    if os.path.exists(chunk_path):
                        chunks.append(chunk_path)
            else:
                chunks = [tmp_path]

            # Groq Whisper 转录
            whisper_lang = self._detect_lang_from_title(title)
            print(f"  🎙️ Groq Whisper 转录中（语言: {whisper_lang}）...")
            t0 = time.time()
            all_texts = []
            max_retries = 3
            for chunk_idx, chunk_path in enumerate(chunks):
                if len(chunks) > 1:
                    print(f"     片段 {chunk_idx+1}/{len(chunks)}...")
                # 片段间等待，避免触发 Groq 每分钟音频秒数限额（2000s/min）
                if chunk_idx > 0:
                    time.sleep(65)
                chunk_ok = False
                for attempt in range(max_retries):
                    try:
                        with open(chunk_path, 'rb') as f:
                            groq_resp = requests.post(
                                'https://api.groq.com/openai/v1/audio/transcriptions',
                                headers={'Authorization': f'Bearer {GROQ_API_KEY}'},
                                files={'file': (os.path.basename(chunk_path), f, 'audio/mpeg')},
                                data={
                                    'model': GROQ_WHISPER_MODEL,
                                    'language': whisper_lang,
                                    'response_format': 'text',
                                },
                                proxies={'http': PROXY, 'https': PROXY},
                                timeout=180,
                            )
                    except Exception as req_e:
                        wait = 30 * (attempt + 1)
                        print(f"  ⚠ 请求失败: {req_e}，等待 {wait}s 后重试 ({attempt+1}/{max_retries})...")
                        time.sleep(wait)
                        continue
                    if groq_resp.status_code == 429:
                        wait = 60 * (attempt + 1)
                        print(f"  ⏳ Groq 限流，等待 {wait}s 后重试 ({attempt+1}/{max_retries})...")
                        time.sleep(wait)
                        continue
                    groq_resp.raise_for_status()
                    chunk_ok = True
                    break
                if not chunk_ok:
                    print(f"  ⚠ 片段 {chunk_idx+1} 失败，使用已转录的 {len(all_texts)} 片继续")
                    break
                all_texts.append(groq_resp.text.strip())
                # 清理切片文件
                if chunk_path != tmp_path:
                    try: os.remove(chunk_path)
                    except: pass

            transcript = ' '.join(all_texts)
            elapsed = time.time() - t0
            print(f"  ✓ 转录完成 ({elapsed:.0f}s)，共 {len(transcript)} 字符")
            return transcript if transcript else None

        except Exception as e:
            print(f"  ⚠ 音频转录失败: {e}")
            if all_texts:
                transcript = ' '.join(all_texts)
                print(f"  ↩ 使用已完成的 {len(all_texts)} 片部分转录（{len(transcript)} 字符）")
                return transcript
            return None
        finally:
            import shutil
            if tmp_dir and os.path.exists(tmp_dir):
                try:
                    shutil.rmtree(tmp_dir)
                except:
                    pass

    def get_channel_videos(self, channel_url: str, limit: int = 10) -> list[VideoInfo]:
        """获取频道最近的视频列表"""
        print(f"  正在获取频道视频: {channel_url}")

        try:
            # 使用 yt-dlp 获取频道视频列表
            cmd = self._ytdlp_base() + [
                '--quiet', '--no-warnings', '--dump-json',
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

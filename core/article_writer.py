"""
文章生成模块
使用 DeepSeek API 将字幕转换为杂志风格文章
Prompt 来自 zara 的 youtube-to-ebook 项目
"""
import os
import re
import requests
from typing import Optional, List
from dotenv import load_dotenv

load_dotenv()

# 代理设置
PROXY = os.getenv('HTTP_PROXY') or os.getenv('http_proxy') or 'http://127.0.0.1:7890'
PROXIES = {
    'http': PROXY,
    'https': PROXY
}

# LLM API 配置（支持任意 OpenAI 兼容接口）
DEEPSEEK_API_KEY = os.getenv('DEEPSEEK_API_KEY')
DEEPSEEK_API_URL = os.getenv('DEEPSEEK_API_URL', 'https://api.deepseek.com/v1/chat/completions')
MODEL = os.getenv('DEEPSEEK_MODEL', 'deepseek-chat')  # 可从环境变量配置模型


def detect_language(text: str) -> str:
    """
    检测文本的主要语言
    通过统计中文字符占比来判断

    Returns:
        'zh' 中文, 'en' 英文, 或其他语言代码
    """
    if not text:
        return 'en'

    # 取前2000个字符作为样本
    sample = text[:2000]

    # 统计中文字符数量（CJK统一汉字范围）
    chinese_chars = len(re.findall(r'[\u4e00-\u9fff\u3400-\u4dbf]', sample))
    # 统计日文假名
    japanese_chars = len(re.findall(r'[\u3040-\u309f\u30a0-\u30ff]', sample))
    # 统计韩文字符
    korean_chars = len(re.findall(r'[\uac00-\ud7af]', sample))
    # 统计所有非空白、非标点的字符
    total_chars = len(re.findall(r'[^\s\d\W]', sample, re.UNICODE)) or 1

    if chinese_chars / total_chars > 0.3:
        return 'zh'
    elif japanese_chars / total_chars > 0.3:
        return 'ja'
    elif korean_chars / total_chars > 0.3:
        return 'ko'
    else:
        return 'en'


class ArticleWriter:
    """文章生成器"""

    def __init__(self, api_key: str = None):
        """初始化"""
        self.api_key = api_key or DEEPSEEK_API_KEY
        if not self.api_key:
            print("  ⚠ DEEPSEEK_API_KEY 未配置")
        else:
            print("  ✓ DeepSeek API 已配置")

    def _split_transcript(self, transcript: str, max_chars: int = 80000) -> List[str]:
        """
        将长转录文本分割成多个部分，尽量在段落或句子边界处分割

        Args:
            transcript: 原始转录文本
            max_chars: 每个部分的最大字符数

        Returns:
            转录文本分割后的列表
        """
        if len(transcript) <= max_chars:
            return [transcript]

        print(f"  转录过长 ({len(transcript)} 字符)，将分割成多个部分")

        # 尝试按段落分割（双换行符）
        paragraphs = transcript.split('\n\n')
        if len(paragraphs) > 1:
            parts = []
            current_part = []
            current_length = 0

            for para in paragraphs:
                para_length = len(para) + 2  # 包括两个换行符

                if current_length + para_length > max_chars and current_part:
                    # 当前部分已满，保存并开始新部分
                    parts.append('\n\n'.join(current_part))
                    current_part = [para]
                    current_length = para_length
                else:
                    current_part.append(para)
                    current_length += para_length

            if current_part:
                parts.append('\n\n'.join(current_part))

            print(f"  按段落分割成 {len(parts)} 个部分")
            return parts

        # 如果没有明显段落，尝试按句子分割
        # 简单的句子分割：句号、问号、感叹号后跟空格或换行
        import re
        sentences = re.split(r'(?<=[。！？\.!?])\s+', transcript)

        if len(sentences) > 1:
            parts = []
            current_part = []
            current_length = 0

            for sent in sentences:
                sent_length = len(sent) + 1  # 包括分隔符

                if current_length + sent_length > max_chars and current_part:
                    parts.append(' '.join(current_part))
                    current_part = [sent]
                    current_length = sent_length
                else:
                    current_part.append(sent)
                    current_length += sent_length

            if current_part:
                parts.append(' '.join(current_part))

            print(f"  按句子分割成 {len(parts)} 个部分")
            return parts

        # 最后手段：按字符数直接分割
        parts = []
        for i in range(0, len(transcript), max_chars):
            parts.append(transcript[i:i + max_chars])

        print(f"  按固定长度分割成 {len(parts)} 个部分")
        return parts

    def write_article(self, video) -> Optional[List[str]]:
        """
        使用 DeepSeek 将视频字幕转换为杂志风格文章
        如果转录过长，会自动分割成多个部分，每个部分生成独立文章

        Prompt 来自 zara 的 youtube-to-ebook 项目，一个字不改
        """
        if not self.api_key:
            print("  ⚠ DeepSeek API 未配置")
            return None

        if not video.transcript:
            print(f"  ⚠ 视频没有字幕，无法生成文章: {video.title}")
            return None

        print(f"  正在生成文章: {video.title[:50]}...")

        # 使用完整转录文本
        transcript = video.transcript
        original_length = len(transcript)

        print(f"  转录长度: {original_length} 字符")

        # 检测语言并记录到 video 对象
        detected_lang = detect_language(transcript)
        video._detected_lang = detected_lang

        # 分割转录文本（如果需要）
        transcript_parts = self._split_transcript(transcript)

        if len(transcript_parts) > 1:
            print(f"  转录已分割成 {len(transcript_parts)} 个部分")

        all_articles = []

        for part_num, part_transcript in enumerate(transcript_parts, 1):
            if len(transcript_parts) > 1:
                print(f"  生成第 {part_num}/{len(transcript_parts)} 部分...")
                print(f"    部分长度: {len(part_transcript)} 字符")

            # 添加部分指示
            if len(transcript_parts) > 1:
                part_indicator = f"\n\n注意：这是完整转录的第 {part_num} 部分，共 {len(transcript_parts)} 部分。请基于这部分内容写一篇完整的、独立的文章。"
                transcript_for_prompt = part_transcript + part_indicator
            else:
                transcript_for_prompt = part_transcript

            # 检测转录文本的语言
            lang = detect_language(transcript_for_prompt)
            lang_names = {'zh': '中文', 'en': '英文', 'ja': '日文', 'ko': '韩文'}
            print(f"  检测到内容语言: {lang_names.get(lang, lang)}")

            # 根据语言选择 prompt
            if lang == 'zh':
                prompt = f"""你是一位优秀的杂志撰稿人。请将以下转录内容改写为一篇精心撰写、引人入胜的中文文章。

标题: {video.title}
频道/作者: {video.channel}
原始链接: {video.url}

内容简介:
{video.description}

转录文本:
{transcript_for_prompt}

---

请将这段转录内容改写为一篇杂志风格的中文文章。写作要求：
- 参考标题和简介来纠正转录中可能存在的错误，尤其是人名、公司名或专业术语。
- 以一个吸引人的标题开头（与原标题不同）
- 目标读者是有好奇心、聪明但非该领域专家的普通读者
- 文章要引人入胜、通俗易读。遇到术语或生僻内容时要加以解释。追求极高的写作质量
- 捕捉核心观点，尤其是反常规的见解、令人难忘的故事和出人意料的洞察。保留关键引用（清理口语化表达和转录错误）
- 文章长度没有固定要求，取决于原始内容的长度和信息密度。请自行判断，目标是写出一篇令人满意的深度长文
- 不要出现"在这个视频中"之类的表述——将其作为独立文章来写。假设读者没有看过原始内容，对其一无所知。这篇文章是原始内容的替代品，而非补充

请用中文撰写，格式使用 markdown。"""
            elif lang == 'ja':
                prompt = f"""あなたは優れた雑誌ライターです。以下のトランスクリプトを、よく書かれた魅力的な日本語の記事に変換してください。

タイトル: {video.title}
チャンネル: {video.channel}
URL: {video.url}

説明:
{video.description}

トランスクリプト:
{transcript_for_prompt}

---

このトランスクリプトを雑誌記事にリライトしてください。日本語で書いてください。Format the article in clean markdown."""
            elif lang == 'ko':
                prompt = f"""당신은 숙련된 잡지 작가입니다. 다음 트랜스크립트를 잘 쓰여진 매력적인 한국어 기사로 변환하세요.

제목: {video.title}
채널: {video.channel}
URL: {video.url}

설명:
{video.description}

트랜스크립트:
{transcript_for_prompt}

---

이 트랜스크립트를 잡지 기사로 다시 작성하세요. 한국어로 작성하세요. Format the article in clean markdown."""
            else:
                prompt = f"""You are a skilled magazine writer. Transform this YouTube video transcript into a well-written, engaging article.

VIDEO TITLE: {video.title}
CHANNEL: {video.channel}
VIDEO URL: {video.url}

VIDEO DESCRIPTION:
{video.description}

TRANSCRIPT:
{transcript_for_prompt}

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
                    "max_tokens": 65536
                }

                response = requests.post(
                    DEEPSEEK_API_URL,
                    headers=headers,
                    json=data,
                    proxies=PROXIES,
                    timeout=300
                )

                if response.status_code == 200:
                    result = response.json()
                    article = result['choices'][0]['message']['content']
                    # 过滤推理模型的 <think>...</think> 思考过程（如 MiniMax M2.7、DeepSeek-reasoner）
                    article = re.sub(r'<think>.*?</think>', '', article, flags=re.DOTALL).strip()

                    if len(transcript_parts) > 1:
                        print(f"    ✓ 第 {part_num} 部分生成完成")
                    else:
                        print(f"  ✓ 文章生成完成")

                    all_articles.append(article)
                else:
                    print(f"  ✗ API 错误: {response.status_code}")
                    print(f"     错误详情: {response.text[:500]}")
                    # 尝试解析错误信息
                    try:
                        error_data = response.json()
                        if 'error' in error_data:
                            print(f"     错误类型: {error_data['error'].get('type', 'unknown')}")
                            print(f"     错误消息: {error_data['error'].get('message', 'unknown')}")
                    except:
                        pass

                    # 检查是否为上下文长度错误
                    error_text = response.text.lower()
                    context_length_errors = ['context length', 'too long', 'exceed', 'maximum context', 'max tokens']
                    if any(keyword in error_text for keyword in context_length_errors):
                        print(f"\n  ⚠ 上下文长度超出限制 ({len(part_transcript)} 字符)")
                        print(f"     建议解决方案:")
                        print(f"     1. 使用支持更长上下文的模型（如 deepseek-coder）")
                        print(f"     2. 将视频分成更多部分处理")
                        print(f"     3. 联系 DeepSeek 支持获取更高配额")
                        print(f"     当前模型: {MODEL}")

                    # 如果某部分失败，继续尝试其他部分
                    continue

            except Exception as e:
                print(f"  ✗ 第 {part_num} 部分生成失败: {e}")
                # 继续尝试其他部分
                continue

        if not all_articles:
            print(f"  ✗ 所有部分生成失败")
            return None

        if len(transcript_parts) > 1:
            print(f"  ✓ 成功生成 {len(all_articles)}/{len(transcript_parts)} 个部分")

        return all_articles

    def write_articles(self, videos: list) -> list[dict]:
        """批量生成文章"""
        print(f"\n正在生成 {len(videos)} 篇文章...")
        print("=" * 60)

        articles = []
        total_articles_generated = 0

        for video in videos:
            result = self.write_article(video)

            if not result:
                # write_article 返回 None，表示失败
                continue

            # 获取检测到的语言
            detected_lang = getattr(video, '_detected_lang', 'en')

            if isinstance(result, str):
                # 单个文章字符串（向后兼容）
                articles.append({
                    "title": video.title,
                    "channel": video.channel,
                    "url": video.url,
                    "article": result,
                    "source_type": video.source_type,
                    "lang": detected_lang
                })
                total_articles_generated += 1
            elif isinstance(result, list):
                # 多个文章字符串（转录被分割）
                for i, article_text in enumerate(result, 1):
                    if len(result) > 1:
                        # 为多个部分添加后缀
                        part_title = f"{video.title} 第{i}部分" if detected_lang == 'zh' else f"{video.title} Part {i}"
                    else:
                        part_title = video.title

                    articles.append({
                        "title": part_title,
                        "channel": video.channel,
                        "url": video.url,
                        "article": article_text,
                        "source_type": video.source_type,
                        "lang": detected_lang
                    })
                    total_articles_generated += 1

        print("=" * 60)
        print(f"成功生成 {total_articles_generated} 篇文章（来自 {len(videos)} 个视频）")

        return articles


# 全局实例
_writer = None


def get_writer() -> ArticleWriter:
    """获取全局文章生成器"""
    global _writer
    if _writer is None:
        _writer = ArticleWriter()
    return _writer

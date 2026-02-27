# VBook

[English](#english) | [中文](#中文)

---

## English

Convert YouTube videos, Bilibili videos, and podcasts into beautiful EPUB ebooks, automatically delivered to your email.

### Features

- 🎬 **Multi-platform Support**: YouTube, Bilibili, podcasts (RSS feeds, audio files, Ximalaya, Xiaoyuzhou)
- 📝 **Smart Conversion**: Transform video transcripts into magazine-style articles with intelligent splitting for long content
- 📖 **EPUB Generation**: Generate beautifully formatted ebooks
- 📧 **Email Delivery**: Automatically send to Kindle or other reading devices with fallback to downloads folder on failure
- 🔄 **Subscription Management**: Subscribe to channels and auto-fetch updates with OPML bulk import support
- 🌐 **Web Interface**: Clean dashboard built with Streamlit
- 🚀 **Easy Launch**: Cross-platform startup scripts for Windows, macOS, and Linux
- 🎙️ **Podcast Support**: Process podcast episodes from RSS feeds or direct audio links
- 🔧 **Configuration Testing**: Built-in email configuration tester and diagnostic tools

### Quick Start

#### 1. Clone the repository

```bash
git clone https://github.com/saitedong/vbook.git
cd vbook
```

#### 2. Install dependencies

```bash
pip install -r requirements.txt
```

#### 3. Configure API

```bash
cp .env.example .env
```

Edit `.env` file with your API keys:

```bash
# DeepSeek API (article generation)
DEEPSEEK_API_KEY=your_deepseek_api_key
# DeepSeek model selection (optional, default: deepseek-chat)
# Options: deepseek-chat, deepseek-coder, deepseek-reasoner
DEEPSEEK_MODEL=deepseek-chat

# Gmail (email sending)
GMAIL_ADDRESS=your_email@gmail.com
GMAIL_APP_PASSWORD=your_app_password

# Tencent Cloud ASR (podcast transcription, optional)
TENCENT_SECRET_ID=your_secret_id
TENCENT_SECRET_KEY=your_secret_key

# Recipient email
RECIPIENT_EMAIL=your_kindle_email@kindle.com

# Proxy settings (optional, for network restrictions)
# HTTP_PROXY=http://127.0.0.1:7890
# SOCKS_PROXY=socks5://127.0.0.1:7890
```

#### 4. Launch Web Interface

**Option 1: Using launch script** (recommended)
```bash
python launch.py
```

**Option 2: Using platform-specific scripts**
- **macOS/Linux**: `./start.sh` or `./start.command` (macOS)
- **Windows**: Double-click `start.bat`

**Option 3: Manual launch**
```bash
streamlit run dashboard.py
```

Visit http://localhost:8501 to get started.

### Getting API Keys

| API | How to get |
|-----|------------|
| DeepSeek | Visit [platform.deepseek.com](https://platform.deepseek.com/) |
| Gmail App Password | Enable 2FA → Create app password in [Google Security](https://myaccount.google.com/security) |
| Tencent ASR | Get keys from [Tencent Cloud Console](https://console.cloud.tencent.com/cam/capi) |

### Usage

**Add videos/podcasts**: Paste video or podcast links (up to 20 at once) in the web interface. Supports YouTube, Bilibili, podcast RSS feeds, audio files, Ximalaya, and Xiaoyuzhou.

**Subscribe channels**: Add YouTube/Bilibili channels for automatic updates. Import podcast subscriptions via OPML file.

**Generate EPUB**: Click "Generate" to process all pending videos and receive the ebook via email. If email fails, EPUB will be saved to your downloads folder.

**Podcast support**: Add podcast RSS links or direct audio URLs. Podcasts will be transcribed using Tencent Cloud ASR (if configured).

**Test email configuration**: Run `python test_email.py` to verify your email settings.

### Command Line

```bash
python main.py run      # Generate digest
python main.py list     # List subscriptions
python main.py pending  # List pending videos
python main.py add URL  # Add a video
python main.py test-email # Test email configuration
```

### Project Structure

```
vbook/
├── dashboard.py        # Web interface
├── main.py             # Main entry point
├── launch.py           # Cross-platform launcher
├── start.sh            # Shell startup script
├── start.command       # macOS startup script
├── start.bat           # Windows startup script
├── test_email.py       # Email configuration tester
├── core/
│   ├── extractors/     # Video extractors (youtube, bilibili, podcast)
│   ├── article_writer.py
│   ├── epub_generator.py
│   ├── email_sender.py
│   ├── subscription.py
│   ├── opml_parser.py  # OPML file parser
│   └── listennotes_client.py # ListenNotes API client
└── newsletters/        # Generated EPUB files
```

---

## 中文

将 YouTube、B站视频和播客转换为精美的 EPUB 电子书，自动发送到邮箱。

### 功能特性

- 🎬 **多平台支持**：YouTube、B站视频、播客（RSS订阅、音频文件、喜马拉雅、小宇宙）
- 📝 **智能转换**：将视频字幕转换为杂志风格文章，支持长内容智能分割
- 📖 **EPUB 生成**：生成排版精美的电子书
- 📧 **邮件推送**：自动发送到 Kindle 或其他阅读设备，失败时自动保存到下载文件夹
- 🔄 **订阅管理**：订阅频道，自动获取更新，支持 OPML 批量导入
- 🌐 **Web 界面**：Streamlit 构建的简洁管理界面
- 🚀 **便捷启动**：跨平台启动脚本，支持 Windows、macOS 和 Linux
- 🎙️ **播客支持**：处理 RSS 订阅或直接音频链接的播客内容
- 🔧 **配置测试**：内置邮件配置测试器和诊断工具

### 快速开始

#### 1. 克隆项目

```bash
git clone https://github.com/saitedong/vbook.git
cd vbook
```

#### 2. 安装依赖

```bash
pip install -r requirements.txt
```

#### 3. 配置 API

```bash
cp .env.example .env
```

编辑 `.env` 文件：

```bash
# DeepSeek API（文章生成）
DEEPSEEK_API_KEY=your_deepseek_api_key
# DeepSeek 模型选择（可选，默认：deepseek-chat）
# 可选模型：deepseek-chat, deepseek-coder, deepseek-reasoner
DEEPSEEK_MODEL=deepseek-chat

# Gmail 邮件发送
GMAIL_ADDRESS=your_email@gmail.com
GMAIL_APP_PASSWORD=your_app_password

# 腾讯云 ASR（播客语音转文字，可选）
TENCENT_SECRET_ID=your_secret_id
TENCENT_SECRET_KEY=your_secret_key

# 收件邮箱
RECIPIENT_EMAIL=your_email@example.com

# 代理设置（可选，用于网络限制）
# HTTP_PROXY=http://127.0.0.1:7890
# SOCKS_PROXY=socks5://127.0.0.1:7890
```

#### 4. 启动 Web 界面

**方式1：使用启动脚本**（推荐）
```bash
python launch.py
```

**方式2：使用平台专用脚本**
- **macOS/Linux**: `./start.sh` 或 `./start.command` (macOS)
- **Windows**: 双击 `start.bat`

**方式3：手动启动**
```bash
streamlit run dashboard.py
```

访问 http://localhost:8501 开始使用。

### 获取 API Key

| API | 获取方式 |
|-----|---------|
| DeepSeek | 访问 [平台](https://platform.deepseek.com/) 注册获取 |
| Gmail 应用密码 | 启用两步验证后在 [安全设置](https://myaccount.google.com/security) 创建 |
| 腾讯云 ASR | 在 [控制台](https://console.cloud.tencent.com/cam/capi) 获取 |

### 使用方法

**添加视频/播客**：在 Web 界面粘贴视频或播客链接（支持多个，最多 20 个）。支持 YouTube、B站视频、播客 RSS 订阅、音频文件、喜马拉雅和小宇宙。

**订阅频道**：添加 YouTube/B站频道，自动获取更新。通过 OPML 文件批量导入播客订阅。

**生成 EPUB**：点击生成按钮，处理完成后自动发送到邮箱。如果邮件发送失败，EPUB 会自动保存到下载文件夹。

**播客支持**：添加播客 RSS 链接或直接音频 URL。播客内容将通过腾讯云 ASR 转录（如已配置）。

**测试邮件配置**：运行 `python test_email.py` 验证邮件设置。

### 命令行

```bash
python main.py run      # 生成周刊
python main.py list     # 查看订阅
python main.py pending  # 查看待处理
python main.py add URL  # 添加视频
python main.py test-email # 测试邮件配置
```

---

## Acknowledgments

This project is based on [zarazhangrui/youtube-to-ebook](https://github.com/zarazhangrui/youtube-to-ebook). Special thanks to the original author for the inspiration and code.

## License

MIT License

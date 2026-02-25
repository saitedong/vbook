# VBook

[English](#english) | [中文](#中文)

---

## English

Convert YouTube videos, Bilibili videos, and podcasts into beautiful EPUB ebooks, automatically delivered to your email.

### Features

- 🎬 **Multi-platform Support**: YouTube, Bilibili, and podcasts
- 📝 **Smart Conversion**: Transform video transcripts into magazine-style articles
- 📖 **EPUB Generation**: Generate beautifully formatted ebooks
- 📧 **Email Delivery**: Automatically send to Kindle or other reading devices
- 🔄 **Subscription Management**: Subscribe to channels and auto-fetch updates
- 🌐 **Web Interface**: Clean dashboard built with Streamlit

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

# Gmail (email sending)
GMAIL_ADDRESS=your_email@gmail.com
GMAIL_APP_PASSWORD=your_app_password

# Tencent Cloud ASR (podcast transcription, optional)
TENCENT_SECRET_ID=your_secret_id
TENCENT_SECRET_KEY=your_secret_key

# Recipient email
RECIPIENT_EMAIL=your_kindle_email@kindle.com
```

#### 4. Launch Web Interface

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

**Add videos**: Paste video links (up to 20 at once) in the web interface.

**Subscribe channels**: Add YouTube/Bilibili channels for automatic updates.

**Generate EPUB**: Click "Generate" to process all pending videos and receive the ebook via email.

### Command Line

```bash
python main.py run      # Generate digest
python main.py list     # List subscriptions
python main.py pending  # List pending videos
python main.py add URL  # Add a video
```

### Project Structure

```
vbook/
├── dashboard.py        # Web interface
├── main.py             # Main entry point
├── core/
│   ├── extractors/     # Video extractors
│   ├── article_writer.py
│   ├── epub_generator.py
│   ├── email_sender.py
│   └── subscription.py
└── newsletters/        # Generated EPUB files
```

---

## 中文

将 YouTube、B站视频和播客转换为精美的 EPUB 电子书，自动发送到邮箱。

### 功能特性

- 🎬 **多平台支持**：YouTube、B站视频、播客音频
- 📝 **智能转换**：将视频字幕转换为杂志风格文章
- 📖 **EPUB 生成**：生成排版精美的电子书
- 📧 **邮件推送**：自动发送到 Kindle 或其他阅读设备
- 🔄 **订阅管理**：订阅频道，自动获取更新
- 🌐 **Web 界面**：Streamlit 构建的简洁管理界面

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

# Gmail 邮件发送
GMAIL_ADDRESS=your_email@gmail.com
GMAIL_APP_PASSWORD=your_app_password

# 腾讯云 ASR（播客语音转文字，可选）
TENCENT_SECRET_ID=your_secret_id
TENCENT_SECRET_KEY=your_secret_key

# 收件邮箱
RECIPIENT_EMAIL=your_kindle_email@kindle.com
```

#### 4. 启动 Web 界面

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

**添加视频**：在 Web 界面粘贴视频链接（支持多个，最多 20 个）

**订阅频道**：添加 YouTube/B站频道，自动获取更新

**生成 EPUB**：点击生成按钮，处理完成后自动发送到邮箱

### 命令行

```bash
python main.py run      # 生成周刊
python main.py list     # 查看订阅
python main.py pending  # 查看待处理
python main.py add URL  # 添加视频
```

---

## Acknowledgments

This project is based on [zarazhangrui/youtube-to-ebook](https://github.com/zarazhangrui/youtube-to-ebook). Special thanks to the original author for the inspiration and code.

## License

MIT License

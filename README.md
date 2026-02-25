# VBook

将 YouTube、B站视频和播客转换为精美的 EPUB 电子书，自动发送到邮箱。

## 功能特性

- 🎬 **多平台支持**：YouTube、B站视频、播客音频
- 📝 **智能转换**：将视频字幕转换为杂志风格文章
- 📖 **EPUB 生成**：生成排版精美的电子书
- 📧 **邮件推送**：自动发送到 Kindle 或其他阅读设备
- 🔄 **订阅管理**：订阅频道，自动获取更新
- 🌐 **Web 界面**：Streamlit 构建的简洁管理界面

## 快速开始

### 1. 克隆项目

```bash
git clone https://github.com/saitedong/vbook.git
cd vbook
```

### 2. 安装依赖

```bash
pip install -r requirements.txt
```

### 3. 配置 API

复制配置文件模板：

```bash
cp .env.example .env
```

编辑 `.env` 文件，填入你的 API Key：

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

### 4. 启动 Web 界面

```bash
streamlit run dashboard.py
```

访问 http://localhost:8501 开始使用。

## 获取 API Key

### DeepSeek API
1. 访问 [DeepSeek 开放平台](https://platform.deepseek.com/)
2. 注册并创建 API Key
3. 价格：约 ¥1/百万 tokens

### Gmail 应用专用密码
1. 访问 [Google 账户安全设置](https://myaccount.google.com/security)
2. 启用两步验证
3. 搜索「应用专用密码」并创建一个
4. 复制生成的 16 位密码

### 腾讯云 ASR（可选，用于播客）
1. 访问 [腾讯云控制台](https://console.cloud.tencent.com/cam/capi)
2. 创建 API 密钥
3. 免费额度：每月 10 小时

## 使用方法

### 添加单个视频
1. 打开 Web 界面
2. 进入「添加视频」页面
3. 粘贴视频链接（支持多个，每行一个，最多 20 个）
4. 点击添加

### 订阅频道
1. 进入「订阅管理」页面
2. 输入频道链接
3. 系统会自动获取频道最新视频

### 生成 EPUB
1. 点击首页的「生成周刊」按钮
2. 系统会处理所有待处理视频
3. EPUB 自动发送到配置的邮箱

## 命令行使用

```bash
# 生成周刊
python main.py run

# 查看订阅列表
python main.py list

# 查看待处理视频
python main.py pending

# 添加视频
python main.py add https://www.youtube.com/watch?v=xxx
```

## 项目结构

```
vbook/
├── dashboard.py        # Web 界面
├── main.py             # 主程序入口
├── requirements.txt    # 依赖列表
├── .env.example        # 配置模板
├── core/
│   ├── extractors/     # 视频提取器
│   │   ├── youtube.py  # YouTube 提取
│   │   ├── bilibili.py # B站提取
│   │   └── podcast.py  # 播客提取
│   ├── article_writer.py   # 文章生成
│   ├── epub_generator.py   # EPUB 生成
│   ├── email_sender.py     # 邮件发送
│   └── subscription.py     # 订阅管理
└── newsletters/        # 生成的 EPUB 文件
```

## 支持的平台

| 平台 | 支持内容 | 字幕来源 |
|------|---------|---------|
| YouTube | 视频 | 官方字幕 / 自动生成 |
| B站 | 视频 | 官方字幕 |
| 播客 | 音频 | 腾讯云 ASR |

## 常见问题

### 视频没有字幕怎么办？
系统会自动跳过没有字幕的视频，并在日志中提示。

### 如何发送到 Kindle？
将 Kindle 邮箱填入 `RECIPIENT_EMAIL`，并确保发件邮箱在 Kindle 的 approved email list 中。

### 支持哪些语言？
- YouTube：支持所有有字幕的语言
- B站：支持中文
- 文章生成：支持中英文

## 致谢

本项目基于 [zarazhangrui/youtube-to-ebook](https://github.com/zarazhangrui/youtube-to-ebook) 的代码和灵感开发，感谢原作者的精彩工作。

## License

MIT License

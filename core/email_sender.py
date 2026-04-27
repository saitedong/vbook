"""
邮件发送模块
复用 zara 的 youtube-to-ebook 项目代码
"""
import os
import smtplib
import json
import socket
import ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
from datetime import datetime
from dotenv import load_dotenv
import shutil

load_dotenv()

# 代理设置
HTTP_PROXY = os.getenv('HTTP_PROXY')
SOCKS_PROXY = os.getenv('SOCKS_PROXY')
ALL_PROXY = os.getenv('ALL_PROXY')

# 尝试导入 socks 支持
SOCKS_AVAILABLE = False
try:
    import socks
    SOCKS_AVAILABLE = True
except ImportError:
    SOCKS_AVAILABLE = False

def create_proxy_socket():
    """
    创建通过代理的 socket
    返回: socket 对象或 None (如果代理不可用)
    """
    proxy_url = SOCKS_PROXY or ALL_PROXY or HTTP_PROXY
    if not proxy_url:
        return None

    # 解析代理 URL
    import re
    match = re.match(r'(socks5|socks4|http)://([^:]+):(\d+)', proxy_url)
    if not match:
        return None

    proxy_type_str, proxy_host, proxy_port = match.groups()
    proxy_port = int(proxy_port)

    if not SOCKS_AVAILABLE:
        return None

    # 映射代理类型
    proxy_type_map = {
        'socks5': socks.SOCKS5,
        'socks4': socks.SOCKS4,
        'http': socks.HTTP
    }

    proxy_type = proxy_type_map.get(proxy_type_str)
    if not proxy_type:
        return None

    # 创建 socket
    sock = socks.socksocket()
    sock.set_proxy(proxy_type, proxy_host, proxy_port)
    return sock

def connect_to_smtp(host: str, port: int, use_ssl: bool = False, timeout: int = 30):
    """
    连接到 SMTP 服务器，支持代理
    返回: (socket 对象, 是否使用代理)
    """
    proxy_socket = create_proxy_socket()

    if proxy_socket and SOCKS_AVAILABLE:
        print(f"  通过代理连接到 {host}:{port}...")
        try:
            proxy_socket.settimeout(timeout)
            proxy_socket.connect((host, port))

            if use_ssl:
                # 包装为 SSL socket
                context = ssl.create_default_context()
                context.check_hostname = False
                context.verify_mode = ssl.CERT_NONE
                ssl_socket = context.wrap_socket(proxy_socket, server_hostname=host)
                return ssl_socket, True
            else:
                return proxy_socket, True

        except Exception as e:
            print(f"  ⚠ 代理连接失败: {e}")
            # 回退到直接连接

    # 直接连接
    print(f"  直接连接到 {host}:{port}...")
    sock = socket.create_connection((host, port), timeout=timeout)

    if use_ssl:
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        ssl_socket = context.wrap_socket(sock, server_hostname=host)
        return ssl_socket, False
    else:
        return sock, False

GMAIL_ADDRESS = os.getenv('GMAIL_ADDRESS')
GMAIL_APP_PASSWORD = os.getenv('GMAIL_APP_PASSWORD')
RECIPIENT_EMAIL = os.getenv('RECIPIENT_EMAIL', GMAIL_ADDRESS)

def _parse_recipients(recipient_str: str) -> list[str]:
    """解析收件人字符串，支持逗号分隔的多个邮箱"""
    if not recipient_str:
        return []
    return [email.strip() for email in recipient_str.split(',') if email.strip()]


def _detect_articles_lang(articles: list[dict]) -> str:
    """检测文章列表的主要语言"""
    if not articles:
        return 'en'
    lang_counts = {}
    for article in articles:
        article_lang = article.get('lang', 'en')
        lang_counts[article_lang] = lang_counts.get(article_lang, 0) + 1
    return max(lang_counts, key=lang_counts.get)


def create_newsletter_html(articles: list[dict]) -> str:
    """
    创建 HTML 格式的邮件内容
    来自 zara 项目
    """
    lang = _detect_articles_lang(articles)

    if lang == 'zh':
        today = datetime.now().strftime("%Y年%m月%d日")
    else:
        today = datetime.now().strftime("%B %d, %Y")

    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <style>
            body {{
                font-family: Georgia, serif;
                font-size: 18px;
                max-width: 700px;
                margin: 0 auto;
                padding: 20px;
                background-color: #f9f9f9;
                color: #333;
            }}
            .header {{
                text-align: center;
                padding: 30px 0;
                border-bottom: 3px solid #333;
                margin-bottom: 30px;
            }}
            .header h1 {{
                margin: 0;
                font-size: 32px;
                letter-spacing: 2px;
            }}
            .header p {{
                color: #666;
                font-size: 18px;
                margin: 10px 0 0 0;
            }}
            .article {{
                background: white;
                padding: 30px;
                margin-bottom: 30px;
                border-radius: 5px;
                box-shadow: 0 2px 5px rgba(0,0,0,0.1);
            }}
            .article-intro {{
                background: #f8f8f8;
                padding: 15px 20px;
                border-left: 4px solid #666;
                margin-bottom: 25px;
                font-size: 16px;
                color: #555;
                line-height: 1.6;
            }}
            .article-content {{
                font-size: 18px;
                line-height: 1.9;
            }}
            .article-content h1 {{
                color: #222;
                font-size: 26px;
                margin-top: 25px;
            }}
            .article-content h2 {{
                color: #222;
                font-size: 22px;
                margin-top: 25px;
            }}
            .article-content h3 {{
                color: #222;
                font-size: 20px;
                margin-top: 25px;
            }}
            .article-content p {{
                font-size: 18px;
                margin-bottom: 1em;
            }}
            .watch-link {{
                display: inline-block;
                margin-top: 20px;
                padding: 12px 24px;
                background: #ff0000;
                color: white !important;
                text-decoration: none;
                border-radius: 5px;
                font-size: 16px;
            }}
            .footer {{
                text-align: center;
                color: #999;
                font-size: 14px;
                padding: 20px;
            }}
            .epub-note {{
                text-align: center;
                background: #e8f4e8;
                padding: 15px;
                border-radius: 5px;
                margin-bottom: 30px;
                font-size: 16px;
            }}
        </style>
    </head>
    <body>
        <div class="header">
            <h1>{"每周精选" if lang == "zh" else "YOUR WEEKLY DIGEST"}</h1>
            <p>{today}</p>
        </div>
        <div class="epub-note">
            {"已附上 EPUB 电子书 - 可在手机阅读器中打开！" if lang == "zh" else "EPUB ebook attached - open on your phone's ebook reader!"}
        </div>
    """

    import markdown
    for article in articles:
        article_html = markdown.markdown(article['article'])

        html += f"""
        <div class="article">
            <div class="article-intro">
                <em>本文基于 "<strong>{article['title']}</strong>" ({article['channel']})</em>
            </div>
            <div class="article-content">
                {article_html}
            </div>
            <a href="{article['url']}" class="watch-link">查看原内容</a>
        </div>
        """

    html += f"""
        <div class="footer">
            {"由 VBook 生成" if lang == "zh" else "Generated by VBook"}
        </div>
    </body>
    </html>
    """

    return html


def save_archive(html_content: str, epub_path: str, articles: list[dict]):
    """保存到归档目录"""
    archive_dir = os.path.join(os.path.dirname(__file__), '..', 'newsletters')
    os.makedirs(archive_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    date_display = datetime.now().strftime("%B %d, %Y")

    # 保存 HTML
    html_path = os.path.join(archive_dir, f"newsletter_{timestamp}.html")
    with open(html_path, "w") as f:
        f.write(html_content)

    # 复制 EPUB
    epub_archive_path = os.path.join(archive_dir, f"newsletter_{timestamp}.epub")
    shutil.copy(epub_path, epub_archive_path)

    # 保存元数据
    metadata = {
        "date": date_display,
        "timestamp": timestamp,
        "article_count": len(articles),
        "channels": [a["channel"] for a in articles],
        "titles": [a["title"] for a in articles],
        "html_file": f"newsletter_{timestamp}.html",
        "epub_file": f"newsletter_{timestamp}.epub"
    }

    metadata_path = os.path.join(archive_dir, f"newsletter_{timestamp}.json")
    with open(metadata_path, "w") as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)

    print(f"  ✓ 已保存到归档")


def send_newsletter(articles: list[dict], epub_path: str, recipient_email: str = None, md_files: list[str] = None) -> bool:
    """
    发送周刊邮件
    复用 zara 的代码

    Args:
        articles: 文章列表
        epub_path: EPUB 文件路径
        recipient_email: 收件人邮箱，默认使用配置的 RECIPIENT_EMAIL
        md_files: Markdown文件路径列表（可选）

    Returns:
        是否发送成功
    """
    if not articles:
        print("没有文章可发送!")
        return False

    if not GMAIL_ADDRESS or not GMAIL_APP_PASSWORD:
        print("  ⚠ Gmail 配置不完整，请检查 .env 文件")
        print("  必需的配置项:")
        print("    GMAIL_ADDRESS=你的Gmail邮箱地址")
        print("    GMAIL_APP_PASSWORD=你的Gmail应用密码")
        print("  如何获取应用密码:")
        print("  1. 访问 https://myaccount.google.com/apppasswords")
        print("  2. 启用两步验证（如果尚未启用）")
        print("  3. 生成新的应用密码")
        print("  4. 复制16位密码到 .env 文件")
        return False

    recipients = _parse_recipients(recipient_email or RECIPIENT_EMAIL)
    if not recipients:
        print("  ⚠ 未配置收件人邮箱")
        return False
    print(f"\n正在发送周刊到 {', '.join(recipients)}...")

    # 检测文章语言
    lang = _detect_articles_lang(articles)

    # 创建邮件
    msg = MIMEMultipart("mixed")
    unique_urls = {a.get('url', '') for a in articles}
    if len(unique_urls) == 1 and articles:
        video_title = articles[0].get('title', '').strip()
        msg["Subject"] = f"VBook: {video_title}" if video_title else (
            f"每周精选 - {datetime.now().strftime('%Y年%m月%d日')}" if lang == 'zh'
            else f"Your Weekly Digest - {datetime.now().strftime('%B %d, %Y')}"
        )
    elif lang == 'zh':
        msg["Subject"] = f"每周精选 - {datetime.now().strftime('%Y年%m月%d日')}"
    else:
        msg["Subject"] = f"Your Weekly Digest - {datetime.now().strftime('%B %d, %Y')}"
    msg["From"] = GMAIL_ADDRESS
    msg["To"] = ', '.join(recipients)

    # 创建邮件正文
    body = MIMEMultipart("alternative")

    # HTML 内容
    html_content = create_newsletter_html(articles)

    # 如果有MD文件，在HTML中添加说明
    if md_files:
        # 在epub-note div后添加md-note div
        epub_note_end = html_content.find('</div>', html_content.find('epub-note'))
        if epub_note_end != -1:
            insert_position = epub_note_end + len('</div>')
            if lang == 'zh':
                md_note_text = f"同时附上 {len(md_files)} 个 Markdown 文件，可导入 Obsidian！"
            else:
                md_note_text = f"Also includes {len(md_files)} individual markdown files for each article - perfect for Obsidian!"
            md_note = f"""
        <div class="epub-note" style="background: #e8f0f8; margin-top: 10px;">
            {md_note_text}
        </div>
            """
            html_content = html_content[:insert_position] + md_note + html_content[insert_position:]

    # 纯文本版本
    if lang == 'zh':
        text_content = "每周精选\n\n"
        text_content += "已附上 EPUB 电子书！\n"
        if md_files:
            text_content += f"同时附上 {len(md_files)} 个 Markdown 文件。\n"
    else:
        text_content = "Your Weekly Newsletter\n\n"
        text_content += "EPUB ebook attached!\n"
        if md_files:
            text_content += f"Also includes {len(md_files)} individual markdown files for each article.\n"
    text_content += "\n"
    for article in articles:
        text_content += f"--- {article['channel']} ---\n"
        text_content += f"{article['article']}\n"
        text_content += f"Link: {article['url']}\n\n"

    body.attach(MIMEText(text_content, "plain"))
    body.attach(MIMEText(html_content, "html"))

    msg.attach(body)

    # 附加 EPUB 文件
    print("  附加 EPUB 文件...")
    # 检查EPUB文件是否存在和大小
    if not os.path.exists(epub_path):
        print(f"  ✗ EPUB 文件不存在: {epub_path}")
        return False
    epub_size = os.path.getsize(epub_path)
    print(f"  EPUB 文件大小: {epub_size:,} bytes ({epub_size/1024/1024:.2f} MB)")
    if epub_size > 20 * 1024 * 1024:  # 20MB
        print(f"  ⚠ 警告: EPUB 文件超过20MB，可能超出Gmail限制")

    with open(epub_path, "rb") as attachment:
        part = MIMEBase("application", "epub+zip")
        part.set_payload(attachment.read())
        encoders.encode_base64(part)
        part.add_header(
            "Content-Disposition",
            f"attachment; filename={os.path.basename(epub_path)}"
        )
        msg.attach(part)

    # 附加 Markdown 文件（如果存在）
    if md_files:
        print(f"  附加 {len(md_files)} 个Markdown文件...")
        # 计算总大小
        total_md_size = 0
        existing_md_files = []
        for md_file in md_files:
            if os.path.exists(md_file):
                total_md_size += os.path.getsize(md_file)
                existing_md_files.append(md_file)
            else:
                print(f"    ⚠ 文件不存在: {md_file}")

        print(f"    总MD文件大小: {total_md_size:,} bytes ({total_md_size/1024/1024:.2f} MB)")
        print(f"    存在的文件: {len(existing_md_files)}/{len(md_files)}")

        if not existing_md_files:
            print(f"    ⚠ 没有可附加的MD文件")
        else:
            for md_file in existing_md_files:
                try:
                    with open(md_file, "rb") as attachment:
                        part = MIMEBase("text", "markdown")
                        part.set_payload(attachment.read())
                        encoders.encode_base64(part)
                        part.add_header(
                            "Content-Disposition",
                            f"attachment; filename={os.path.basename(md_file)}"
                        )
                        part.add_header(
                            "Content-Type",
                            "text/markdown; charset=utf-8"
                        )
                        msg.attach(part)
                    print(f"    ✓ 已附加: {os.path.basename(md_file)}")
                except Exception as e:
                    print(f"    ⚠ 附加失败 {os.path.basename(md_file)}: {e}")

    # 邮件发送重试机制
    max_retries = 5
    retry_delay = 10  # 秒
    initial_timeout = 30  # 超时时间（秒）

    # 通过 SOCKS5 代理发送（代理环境变量可能是小写）
    _socks_url = (os.getenv('SOCKS_PROXY') or os.getenv('socks_proxy') or
                  os.getenv('ALL_PROXY') or os.getenv('all_proxy'))
    _use_socks = False
    _orig_socket_class = None
    if SOCKS_AVAILABLE and _socks_url and 'socks5' in _socks_url:
        import re as _re
        _m = _re.match(r'socks5://([^:]+):(\d+)', _socks_url)
        if _m:
            socks.set_default_proxy(socks.SOCKS5, _m.group(1), int(_m.group(2)))
            _orig_socket_class = socket.socket
            socket.socket = socks.socksocket
            _use_socks = True
            print(f"  使用 SOCKS5 代理: {_m.group(1)}:{_m.group(2)}")

    try:
        for attempt in range(1, max_retries + 1):
            try:
                print(f"  发送邮件 (尝试 {attempt}/{max_retries})...")

                # 方法1：首先尝试 SSL (端口 465)
                try:
                    print("  尝试 SSL 连接 (端口 465)...")
                    context = ssl.create_default_context()
                    context.check_hostname = False
                    context.verify_mode = ssl.CERT_NONE
                    server = smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=initial_timeout, context=context)
                    with server:
                        server.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
                        server.sendmail(GMAIL_ADDRESS, recipients, msg.as_string())
                        print(f"  ✓ SSL 连接成功，邮件已发送")

                except (smtplib.SMTPConnectError, socket.gaierror, socket.timeout, ssl.SSLError,
                        smtplib.SMTPAuthenticationError, smtplib.SMTPException) as ssl_error:
                    print(f"  ⚠ SSL 连接失败: {ssl_error}")
                    print("  尝试 STARTTLS (端口 587)...")

                    # 方法2：尝试 STARTTLS (端口 587)
                    try:
                        server = smtplib.SMTP("smtp.gmail.com", 587, timeout=initial_timeout)
                        with server:
                            context = ssl.create_default_context()
                            context.check_hostname = False
                            context.verify_mode = ssl.CERT_NONE
                            server.starttls(context=context)
                            server.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
                            server.sendmail(GMAIL_ADDRESS, recipients, msg.as_string())
                            print(f"  ✓ STARTTLS 连接成功，邮件已发送")

                    except Exception as starttls_error:
                        print(f"  ✗ STARTTLS 连接也失败: {starttls_error}")
                        raise starttls_error

                print("✓ 周刊发送成功!")

                # 保存归档
                save_archive(html_content, epub_path, articles)

                return True

            except (smtplib.SMTPConnectError, socket.gaierror, socket.timeout) as e:
                print(f"  ✗ 尝试 {attempt}/{max_retries} 失败: 网络连接超时")
                if attempt < max_retries:
                    print(f"  等待 {retry_delay} 秒后重试...")
                    import time
                    time.sleep(retry_delay)
                    retry_delay *= 2  # 指数退避
                    continue
                else:
                    print(f"  ✗ 已达到最大重试次数 ({max_retries})，邮件发送失败")
                    raise  # 重新抛出异常以便外层捕获

            except Exception as e:
                # 其他类型的错误（如认证错误）不重试
                print(f"  ✗ 尝试 {attempt}/{max_retries} 失败: {e}")
                raise  # 重新抛出异常

    except smtplib.SMTPAuthenticationError as e:
        print(f"✗ Gmail 认证失败 (错误码: {e.smtp_code})")
        print(f"  详细错误: {e}")
        print("  完整堆栈跟踪:")
        import traceback
        traceback.print_exc()
        print("  可能的原因:")
        print("  1. Gmail 应用密码错误")
        print("  2. 未启用两步验证")
        print("  3. 应用密码未正确生成")
        print("  解决方案:")
        print("  1. 访问 https://myaccount.google.com/apppasswords")
        print("  2. 生成新的应用密码")
        print("  3. 更新 .env 文件中的 GMAIL_APP_PASSWORD")
        return False

    except ssl.SSLError as e:
        print(f"✗ SSL/TLS 连接失败")
        print(f"  详细错误: {e}")
        print("  完整堆栈跟踪:")
        import traceback
        traceback.print_exc()
        print("  可能的原因:")
        print("  1. SSL 证书问题")
        print("  2. Python SSL 库版本问题")
        print("  解决方案:")
        print("  1. 更新 Python 和 OpenSSL")
        print("  2. 尝试使用 STARTTLS (端口 587) 代替 SSL")
        return False

    except smtplib.SMTPException as e:
        print(f"✗ SMTP 协议错误")
        print(f"  详细错误: {e}")
        print("  完整堆栈跟踪:")
        import traceback
        traceback.print_exc()
        print("  可能的原因:")
        print("  1. 邮件内容格式问题")
        print("  2. 附件过大")
        print("  3. Gmail 发送限制")
        return False

    except FileNotFoundError as e:
        print(f"✗ 附件文件不存在")
        print(f"  文件: {epub_path}")
        print(f"  详细错误: {e}")
        print("  完整堆栈跟踪:")
        import traceback
        traceback.print_exc()
        return False

    except Exception as e:
        print(f"✗ 发送邮件失败: {e}")
        print("  完整错误信息:")
        import traceback
        traceback.print_exc()
        return False

    finally:
        if _orig_socket_class is not None:
            socket.socket = _orig_socket_class


def test_smtp_connection(timeout=30):
    """
    测试SMTP连接是否可用
    返回: (是否成功, 错误信息)
    """
    print("测试SMTP连接...")
    try:
        # 创建SSL上下文，禁用证书验证
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE

        # 尝试SSL连接
        try:
            server = smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=timeout, context=context)
            server.quit()
            print("  ✓ SSL连接测试通过")
            return True, "SSL连接成功"
        except (socket.timeout, socket.gaierror, smtplib.SMTPConnectError) as e:
            print(f"  ⚠ SSL连接失败: {e}")

        # 尝试STARTTLS连接
        try:
            server = smtplib.SMTP("smtp.gmail.com", 587, timeout=timeout)
            server.starttls(context=context)
            server.quit()
            print("  ✓ STARTTLS连接测试通过")
            return True, "STARTTLS连接成功"
        except (socket.timeout, socket.gaierror, smtplib.SMTPConnectError) as e:
            print(f"  ⚠ STARTTLS连接失败: {e}")
            return False, f"SMTP连接失败: {e}"
        except Exception as e:
            return False, f"SMTP连接错误: {e}"

    except Exception as e:
        return False, f"连接测试异常: {e}"


def test_email_configuration():
    """
    测试邮件配置是否正确
    返回: (是否成功, 错误信息)
    """
    print("📧 测试邮件配置...")
    print("=" * 60)

    # 检查环境变量
    if not GMAIL_ADDRESS:
        print("✗ GMAIL_ADDRESS 未配置")
        print("  请在 .env 文件中设置 GMAIL_ADDRESS=your_email@gmail.com")
        return False, "GMAIL_ADDRESS 未配置"

    if not GMAIL_APP_PASSWORD:
        print("✗ GMAIL_APP_PASSWORD 未配置")
        print("  请在 .env 文件中设置 GMAIL_APP_PASSWORD=your_app_password")
        print("  如何获取应用密码:")
        print("  1. 访问 https://myaccount.google.com/apppasswords")
        print("  2. 生成新的应用密码")
        print("  3. 复制16位密码到 .env 文件")
        return False, "GMAIL_APP_PASSWORD 未配置"

    recipients = _parse_recipients(RECIPIENT_EMAIL)
    if not recipients:
        print("⚠ RECIPIENT_EMAIL 未配置，将使用 GMAIL_ADDRESS 作为收件人")
        recipients = [GMAIL_ADDRESS]

    print(f"✓ 邮件地址: {GMAIL_ADDRESS}")
    print(f"✓ 收件人: {', '.join(recipients)} ({len(recipients)} 个)")
    print(f"✓ 应用密码: {'已配置' if GMAIL_APP_PASSWORD else '未配置'}")

    # 测试连接
    print("\n测试 SMTP 连接...")
    try:
        # 方法1：首先尝试 SSL (端口 465)
        try:
            print("  尝试 SSL 连接 (端口 465)...")
            # 创建SSL上下文，禁用证书验证
            context = ssl.create_default_context()
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
            # 使用自定义SSL上下文连接
            server = smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15, context=context)
            print(f"  ✓ SSL 连接成功")

            print("  进行身份验证...")
            server.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
            print("  ✓ Gmail 认证成功")

            print(f"  测试邮件发送权限...")
            # 发送一个简单的测试邮件
            test_msg = MIMEText("VBook 邮件配置测试 - 如果收到此邮件，说明配置正确。")
            test_msg["Subject"] = "VBook 邮件配置测试"
            test_msg["From"] = GMAIL_ADDRESS
            test_msg["To"] = ', '.join(recipients)

            server.sendmail(GMAIL_ADDRESS, recipients, test_msg.as_string())
            print(f"  ✓ 测试邮件发送成功")
            server.quit()

        except (smtplib.SMTPConnectError, socket.gaierror, socket.timeout, ssl.SSLError,
                smtplib.SMTPAuthenticationError, smtplib.SMTPException) as ssl_error:
            print(f"  ⚠ SSL 连接失败: {ssl_error}")
            print("  尝试 STARTTLS 连接 (端口 587)...")

            # 方法2：尝试 STARTTLS (端口 587)
            # 使用标准SMTP连接 + STARTTLS
            server = smtplib.SMTP("smtp.gmail.com", 587, timeout=15)
            print(f"  ✓ 连接到端口 587")
            # 创建SSL上下文，禁用证书验证
            context = ssl.create_default_context()
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
            server.starttls(context=context)
            print("  ✓ STARTTLS 协商成功")

            print("  进行身份验证...")
            server.login(GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
            print("  ✓ Gmail 认证成功")

            print(f"  测试邮件发送权限...")
            test_msg = MIMEText("VBook 邮件配置测试 - 如果收到此邮件，说明配置正确。")
            test_msg["Subject"] = "VBook 邮件配置测试"
            test_msg["From"] = GMAIL_ADDRESS
            test_msg["To"] = ', '.join(recipients)

            server.sendmail(GMAIL_ADDRESS, recipients, test_msg.as_string())
            print(f"  ✓ 测试邮件发送成功")
            server.quit()

        print("\n✅ 邮件配置测试通过！")
        print(f"   测试邮件已发送到 {', '.join(recipients)}")
        print("   如果未收到邮件，请检查垃圾邮件文件夹")

        return True, "配置测试通过"

    except smtplib.SMTPAuthenticationError as e:
        print(f"✗ Gmail 认证失败 (错误码: {e.smtp_code})")
        print("  可能的原因:")
        print("  1. 应用密码错误")
        print("  2. 未启用两步验证")
        print("  3. 应用密码未正确生成")
        return False, f"Gmail 认证失败: {e}"

    except (smtplib.SMTPConnectError, socket.gaierror, socket.timeout) as e:
        print(f"✗ 无法连接到 Gmail SMTP 服务器: {e}")
        print("  可能的原因:")
        print("  1. 网络连接问题")
        print("  2. 防火墙阻止了 SMTP 连接")
        print("  3. 需要配置代理")
        return False, f"SMTP 连接失败: {e}"

    except ssl.SSLError as e:
        print(f"✗ SSL/TLS 连接失败: {e}")
        print("  可能的原因:")
        print("  1. SSL 证书问题")
        print("  2. Python SSL 库版本问题")
        return False, f"SSL 错误: {e}"

    except Exception as e:
        print(f"✗ 测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False, f"测试失败: {e}"

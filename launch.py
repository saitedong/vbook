#!/usr/bin/env python3
"""
VBook 启动器
跨平台启动脚本，自动打开浏览器
"""

import os
import sys
import subprocess
import webbrowser
import time
import signal
import platform

def check_environment():
    """检查运行环境"""
    print("🚀 启动 VBook Web 界面...")
    print()

    # 检查项目目录
    if not os.path.exists("dashboard.py"):
        print("❌ 错误: 请在 VBook 项目目录中运行此脚本")
        print(f"当前目录: {os.getcwd()}")
        return False

    # 检查 streamlit
    try:
        subprocess.run([sys.executable, "-m", "streamlit", "--version"],
                      check=True, capture_output=True)
        print("✓ streamlit 已安装")
    except subprocess.CalledProcessError:
        print("❌ 错误: streamlit 未安装")
        print("请先运行: pip install streamlit")
        return False

    # 检查环境配置文件
    if os.path.exists(".env"):
        print("✓ 找到环境配置文件 (.env)")
    else:
        print("⚠ 警告: 未找到 .env 文件，请确保已配置 API 密钥")

    # 检查依赖
    try:
        import streamlit
        print("✓ Python 依赖检查通过")
    except ImportError as e:
        print(f"❌ Python 依赖错误: {e}")
        print("请运行: pip install -r requirements.txt")
        return False

    return True

def start_streamlit():
    """启动 streamlit 服务"""
    print()
    print("🌐 启动 Web 界面...")
    print("   将在浏览器中打开 http://localhost:8501")
    print("   按 Ctrl+C 停止服务")
    print()

    # 稍微延迟后打开浏览器
    def open_browser():
        time.sleep(2)  # 给 streamlit 一点启动时间
        webbrowser.open("http://localhost:8501")

    # 在新线程中打开浏览器
    import threading
    browser_thread = threading.Thread(target=open_browser, daemon=True)
    browser_thread.start()

    # 启动 streamlit
    process = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "dashboard.py"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        universal_newlines=True
    )

    # 设置信号处理
    def signal_handler(signum, frame):
        print("\n🛑 收到停止信号，正在关闭服务...")
        process.terminate()
        process.wait()
        print("✅ 服务已停止")
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # 输出 streamlit 日志
    try:
        for line in process.stdout:
            print(line, end='')
    except KeyboardInterrupt:
        signal_handler(signal.SIGINT, None)

    # 等待进程结束
    process.wait()
    print("\n✅ VBook 服务已停止")

def main():
    """主函数"""
    print("=" * 60)
    print("VBook - 视频转电子书工具")
    print("=" * 60)

    if not check_environment():
        sys.exit(1)

    try:
        start_streamlit()
    except KeyboardInterrupt:
        print("\n👋 用户中断")
    except Exception as e:
        print(f"\n❌ 启动失败: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
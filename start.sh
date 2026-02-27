#!/bin/bash
# VBook 启动脚本

set -e  # 遇到错误时退出

echo "🚀 启动 VBook Web 界面..."

# 检查是否在项目目录中
if [ ! -f "dashboard.py" ]; then
    echo "❌ 错误: 请在 VBook 项目目录中运行此脚本"
    echo "当前目录: $(pwd)"
    exit 1
fi

# 检查 streamlit 是否安装
if ! command -v streamlit &> /dev/null; then
    echo "❌ 错误: streamlit 未安装"
    echo "请先运行: pip install streamlit"
    exit 1
fi

# 检查 Python 环境
echo "📦 检查环境..."
if [ -f ".env" ]; then
    echo "  找到环境配置文件 (.env)"
else
    echo "⚠ 警告: 未找到 .env 文件，请确保已配置 API 密钥"
fi

# 启动 streamlit
echo "🌐 启动 Web 界面..."
echo "   将在浏览器中打开 http://localhost:8501"
echo "   按 Ctrl+C 停止服务"
echo ""

streamlit run dashboard.py
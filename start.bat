@echo off
REM VBook 启动脚本 (Windows)
REM 双击此文件即可启动 VBook Web 界面

echo 🚀 启动 VBook Web 界面...
echo.

REM 检查是否在项目目录中
if not exist "dashboard.py" (
    echo ❌ 错误: 请在 VBook 项目目录中运行此脚本
    echo 当前目录: %cd%
    echo.
    pause
    exit /b 1
)

REM 检查 streamlit 是否安装
where streamlit >nul 2>nul
if errorlevel 1 (
    echo ❌ 错误: streamlit 未安装
    echo 请先运行: pip install streamlit
    echo.
    pause
    exit /b 1
)

REM 检查环境配置文件
echo 📦 检查环境...
if exist ".env" (
    echo   找到环境配置文件 (.env)
) else (
    echo ⚠ 警告: 未找到 .env 文件，请确保已配置 API 密钥
)

echo.
echo 🌐 启动 Web 界面...
echo    将在浏览器中打开 http://localhost:8501
echo    按 Ctrl+C 停止服务
echo    关闭此窗口将停止服务
echo.

REM 启动 streamlit
streamlit run dashboard.py

echo.
echo VBook 服务已停止
pause
@echo off
cd /d %~dp0

echo ========================================
echo SMC 视频轮询监测系统 - 启动脚本
echo ========================================

echo.
echo 检查Python环境...
D:\sys\python\python.exe --version
if errorlevel 1 (
    echo 未找到Python，请先安装Python 3.8+
    pause
    exit /b 1
)

echo.
echo 安装依赖...
D:\sys\python\python.exe -m pip install -r "%~dp0requirements.txt" --user -q

if errorlevel 1 (
    echo 依赖安装失败，请手动运行: pip install -r requirements.txt
    pause
    exit /b 1
)

echo.
echo 启动服务...
echo 访问 http://localhost:8080 使用系统
echo.

D:\sys\python\python.exe "%~dp0app.py"

pause

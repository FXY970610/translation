@echo off
chcp 65001 >nul
echo ========================================
echo   即时翻译 - 一键打包脚本
echo ========================================
echo.

echo [1/2] 安装依赖...
pip install -r requirements.txt pyinstaller --quiet

echo [2/2] 打包为 .exe ...
python -m PyInstaller InstantTranslate.spec --noconfirm

echo.
echo ========================================
echo   打包完成！
echo   输出文件: dist\InstantTranslate.exe
echo ========================================
echo.
pause

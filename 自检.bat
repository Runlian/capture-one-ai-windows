@echo off
chcp 65001 >nul
where pwsh >nul 2>nul
if errorlevel 1 (
  echo [缺] 没找到 pwsh：这台电脑还没装 PowerShell 7
  echo 补法：命令行里跑 winget install Microsoft.PowerShell，或去微软商店搜 PowerShell 装最新版
  echo 装完关掉窗口重开，再双击这个文件
  pause
  exit /b 1
)
pwsh -NoProfile -ExecutionPolicy Bypass -File "%~dp0Check-Setup.ps1"
echo.
pause

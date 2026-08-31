@echo off
chcp 65001 >nul 2>&1
title StudyOnTime 专注时间助手
cd /d "%~dp0"
python main.py
if errorlevel 1 (
    echo.
    echo 程序异常退出，请检查 Python 环境
    pause
)

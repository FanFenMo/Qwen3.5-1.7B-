@echo off
cd /d %~dp0
set QWEN_ROLEBOT_UI=flow
.\.venv\Scripts\python.exe .\main.py --ui flow

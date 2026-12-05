@echo off
cd /d "%~dp0"
python -m pip install -U -r requirements.txt
where ffmpeg >nul 2>nul || echo [!] ffmpeg nahi mila. Install karein: winget install Gyan.FFmpeg
python server.py
pause

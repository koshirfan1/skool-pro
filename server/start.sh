#!/usr/bin/env bash
cd "$(dirname "$0")"
python3 -m pip install -U -r requirements.txt
command -v ffmpeg >/dev/null || echo "[!] ffmpeg nahi mila (brew/apt se install karein)"
python3 server.py

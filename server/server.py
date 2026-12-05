#!/usr/bin/env python3
"""Skool Video Helper - local yt-dlp server (sirf 127.0.0.1 par chalta hai)."""
import glob
import json
import os
import platform
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

try:
    import yt_dlp
    from yt_dlp.utils import DownloadCancelled
except Exception:
    print("yt-dlp install nahi hai. Chalayein:  python -m pip install -U yt-dlp")
    sys.exit(1)

HOST = "127.0.0.1"
PORT = int(os.environ.get("SKOOL_DL_PORT", "8765"))
CONFIG_DIR = Path.home() / ".skool-dl"
CONFIG_DIR.mkdir(parents=True, exist_ok=True)
TOKEN_FILE = CONFIG_DIR / "token.txt"
DEFAULT_OUT = Path.home() / "Downloads" / "SkoolVideos"

if TOKEN_FILE.exists() and TOKEN_FILE.read_text().strip():
    TOKEN = TOKEN_FILE.read_text().strip()
else:
    TOKEN = secrets.token_urlsafe(16)
    TOKEN_FILE.write_text(TOKEN)

JOBS = {}
SLOTS = threading.Semaphore(2)  # ek waqt mein max 2 downloads
BROWSERS = {"chrome", "edge", "brave", "opera", "firefox", "vivaldi", "chromium", "safari"}


def safe_name(s, maxlen=120):
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", s or "video")
    s = re.sub(r"\s+", " ", s).strip(" .")
    return s[:maxlen] or "video"


def open_folder(path):
    p = Path(path)
    if p.is_file():
        p = p.parent
    system = platform.system()
    if system == "Windows":
        os.startfile(str(p))  # noqa
    elif system == "Darwin":
        subprocess.Popen(["open", str(p)])
    else:
        subprocess.Popen(["xdg-open", str(p)])


def _download(job, req):
    out_dir = Path(req.get("outDir") or DEFAULT_OUT).expanduser()
    if req.get("course"):
        out_dir = out_dir / safe_name(req["course"], 80)
    out_dir.mkdir(parents=True, exist_ok=True)
    job["folder"] = str(out_dir)

    base = safe_name(req.get("title"))
    stem, n = base, 1
    while any(out_dir.glob(glob.escape(stem) + ".*")):  # overwrite se bachao
        n += 1
        stem = f"{base} ({n})"

    headers = {"User-Agent": req.get("userAgent") or "Mozilla/5.0"}
    ref = req.get("referer")
    if ref:
        headers["Referer"] = ref
        p = urlparse(ref)
        if p.scheme and p.netloc:
            headers["Origin"] = f"{p.scheme}://{p.netloc}"

    q = str(req.get("quality") or "best")
    pps = []
    if q.isdigit():
        fmt = f"bv*[height<={q}]+ba/b[height<={q}]/b"
    elif q == "audio":
        fmt = "ba/b"
        pps.append({"key": "FFmpegExtractAudio", "preferredcodec": "mp3"})
    else:
        fmt = "bv*+ba/b"
    pps.append({"key": "FFmpegMetadata", "add_metadata": True})

    def hook(d):
        if job["cancel"]:
            raise DownloadCancelled("cancelled")
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            if total:
                pct = d.get("downloaded_bytes", 0) / total * 100
            elif d.get("fragment_count"):
                pct = (d.get("fragment_index") or 0) / d["fragment_count"] * 100
            else:
                pct = job["percent"]
            job.update(status="downloading", percent=round(min(pct, 99.9), 1),
                       speed=d.get("speed"), eta=d.get("eta"))
        elif d["status"] == "finished":
            job["status"] = "processing"

    def pp_hook(d):
        if d.get("status") == "finished":
            fp = (d.get("info_dict") or {}).get("filepath")
            if fp:
                job["file"] = fp

    opts = {
        "outtmpl": str(out_dir / (stem.replace("%", "%%") + ".%(ext)s")),
        "format": fmt,
        "merge_output_format": "mp4",
        "http_headers": headers,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "retries": 10,
        "fragment_retries": 10,
        "concurrent_fragment_downloads": 4,
        "progress_hooks": [hook],
        "postprocessor_hooks": [pp_hook],
        "postprocessors": pps,
    }
    cb = (req.get("cookiesBrowser") or "").strip().lower()
    if cb in BROWSERS:
        opts["cookiesfrombrowser"] = (cb,)

    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(req["url"], download=False)
        if info.get("_type") == "playlist" and info.get("entries"):
            info = next(iter(info["entries"]))
        source_title = info.get("title")
        # Extension se aaya hua naam/metadata file mein embed hoga
        info["title"] = req.get("title") or info.get("title")
        if req.get("description"):
            info["description"] = req["description"]
        if req.get("course"):
            info["uploader"] = req["course"]
        if req.get("pageUrl"):
            info["webpage_url"] = req["pageUrl"]
        job["resolution"] = info.get("resolution") or (f"{info.get('height')}p" if info.get("height") else None)
        ydl.process_ie_result(info, download=True)

    f = job.get("file")
    if not f:
        for p in out_dir.glob(glob.escape(stem) + ".*"):
            if not p.name.endswith(".meta.json"):
                f = str(p)
                break
        job["file"] = f

    meta = {
        "title": req.get("title"),
        "folder_course": req.get("course"),
        "description": req.get("description"),
        "page_url": req.get("pageUrl"),
        "source_url": req.get("url"),
        "source_title": source_title,
        "duration_seconds": info.get("duration") or req.get("duration"),
        "resolution": job.get("resolution"),
        "file": f,
        "filesize_bytes": os.path.getsize(f) if f and os.path.exists(f) else None,
        "downloaded_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    (out_dir / f"{stem}.meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")


def run_job(job):
    with SLOTS:
        if job["cancel"]:
            job["status"] = "cancelled"
            return
        job["status"] = "starting"
        try:
            _download(job, job["req"])
            job.update(status="done", percent=100, speed=None, eta=None)
        except Exception as e:  # noqa
            if job["cancel"]:
                job["status"] = "cancelled"
            else:
                job["status"] = "error"
                job["error"] = re.sub(r"\x1b\[[0-9;]*m", "", str(e))[-400:]


def public(job):
    return {k: job.get(k) for k in
            ("id", "title", "status", "percent", "speed", "eta", "file", "folder", "error", "created")}


class Handler(BaseHTTPRequestHandler):
    server_version = "SkoolDL/1.0"

    def log_message(self, *a):
        pass

    def _origin_ok(self):
        o = self.headers.get("Origin")
        return (not o) or o.startswith(("chrome-extension://", "moz-extension://"))

    def _headers(self, code, length):
        self.send_response(code)
        o = self.headers.get("Origin")
        if o and self._origin_ok():
            self.send_header("Access-Control-Allow-Origin", o)
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Token")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Vary", "Origin")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(length))
        self.end_headers()

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self._headers(code, len(body))
        self.wfile.write(body)

    def _authed(self):
        return secrets.compare_digest(self.headers.get("X-Token", ""), TOKEN)

    def _body(self):
        n = min(int(self.headers.get("Content-Length") or 0), 1_000_000)
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return {}

    def do_OPTIONS(self):
        self._headers(204 if self._origin_ok() else 403, 0)

    def do_GET(self):
        if not self._origin_ok():
            return self._send(403, {"error": "origin not allowed"})
        if self.path == "/ping":
            return self._send(200, {"ok": True, "authed": self._authed(),
                                    "ytdlp": yt_dlp.version.__version__,
                                    "ffmpeg": bool(shutil.which("ffmpeg")),
                                    "outDir": str(DEFAULT_OUT)})
        if not self._authed():
            return self._send(401, {"error": "token galat hai"})
        if self.path == "/jobs":
            jobs = sorted(JOBS.values(), key=lambda j: j["created"], reverse=True)
            return self._send(200, {"jobs": [public(j) for j in jobs[:30]]})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._origin_ok():
            return self._send(403, {"error": "origin not allowed"})
        if not self._authed():
            return self._send(401, {"error": "token galat hai"})
        data = self._body()

        if self.path == "/download":
            url = str(data.get("url") or "")
            if not url.startswith(("http://", "https://")):
                return self._send(400, {"error": "valid url chahiye"})
            jid = uuid.uuid4().hex[:8]
            job = {"id": jid, "req": data, "title": data.get("title") or "video",
                   "status": "queued", "percent": 0, "speed": None, "eta": None,
                   "file": None, "folder": None, "error": None,
                   "cancel": False, "created": time.time()}
            JOBS[jid] = job
            threading.Thread(target=run_job, args=(job,), daemon=True).start()
            return self._send(200, {"id": jid})

        if self.path == "/cancel":
            job = JOBS.get(data.get("id"))
            if job:
                job["cancel"] = True
            return self._send(200, {"ok": bool(job)})

        if self.path == "/open":
            job = JOBS.get(data.get("id"))
            target = (job or {}).get("file") or (job or {}).get("folder")
            if target and Path(target).exists():
                open_folder(target)
                return self._send(200, {"ok": True})
            return self._send(404, {"error": "folder nahi mila"})

        if self.path == "/clear":
            for k in [k for k, j in JOBS.items() if j["status"] in ("done", "error", "cancelled")]:
                del JOBS[k]
            return self._send(200, {"ok": True})

        self._send(404, {"error": "not found"})


if __name__ == "__main__":
    print("=" * 56)
    print(" Skool Video Helper - local server")
    print(f" Address : http://{HOST}:{PORT}")
    print(f" Token   : {TOKEN}")
    print("   (ye token extension ki Settings mein paste karein)")
    print(f" Save to : {DEFAULT_OUT}")
    print(f" yt-dlp  : {yt_dlp.version.__version__}")
    if not shutil.which("ffmpeg"):
        print(" [!] ffmpeg nahi mila - HLS/m3u8 merge ke liye zaroori hai.")
        print("     Windows: winget install Gyan.FFmpeg")
    print(" Band karne ke liye Ctrl+C")
    print("=" * 56)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()

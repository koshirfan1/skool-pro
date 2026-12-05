SKOOL VIDEO HELPER PRO  (extension + local yt-dlp server)

STEP 1 - Server (computer par ek baar)
  - Python 3.9+ install hona chahiye (python.org).
  - ffmpeg install karein (Windows: winget install Gyan.FFmpeg).
  - server\start.bat double-click karein (Mac/Linux: ./start.sh).
  - Terminal mein ek "Token" dikhega - copy kar lein.
  - Jab tak download karna hai, ye window khuli rakhein.

STEP 2 - Extension (Opera / Chrome / Edge / Brave)
  - opera://extensions -> Developer mode ON -> Load unpacked -> "extension" folder.
  - Toolbar mein pin karein.

STEP 3 - Connect
  - Extension icon -> Settings -> Token paste karein -> Save settings.
  - Upar green dot aa jayega.

ISTEMAL
  - Skool lesson kholein, video play karein, icon dabayein.
  - Naam aur folder khud bhar jate hain (edit kar sakte hain).
  - "Download (yt-dlp)" dabayein. Progress popup mein dikhega.
  - Files: Downloads\SkoolVideos\<community>\<naam>.mp4
    Saath mein <naam>.meta.json (page url, description, duration, size, date)
    aur title/description file ke andar bhi embed hota hai.

SECURITY: server sirf 127.0.0.1 par sunta hai, token ke bina kaam nahi karta,
aur sirf browser extension se aane wali requests accept karta hai.

const $ = (id) => document.getElementById(id);
let S = { port: 8765, token: "", quality: "best", cookiesBrowser: "", outDir: "" };
let meta = { title: "", description: "", pageUrl: "", userAgent: navigator.userAgent, duration: null, course: "" };
let serverOk = false;
let urls = [];

async function api(path, method = "GET", body) {
  const r = await fetch(`http://127.0.0.1:${S.port}${path}`, {
    method,
    headers: { "Content-Type": "application/json", "X-Token": S.token },
    body: body ? JSON.stringify(body) : undefined,
  });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || "HTTP " + r.status);
  return j;
}

// ---- page me chalne wale functions (inject hote hain) ----
function pageMeta() {
  const t = (s) => (s || "").trim();
  const h1 = document.querySelector("h1");
  const og = document.querySelector('meta[property="og:title"]');
  const od = document.querySelector('meta[property="og:description"]');
  const v = document.querySelector("video");
  const docTitle = document.title.replace(/\s*[|·\-–]\s*Skool\s*$/i, "").trim();
  let course = "";
  if (/skool\.com$/i.test(location.hostname)) course = location.pathname.split("/")[1] || "";
  return {
    title: t(h1 && h1.innerText) || t(og && og.content) || docTitle,
    description: t(od && od.content),
    pageUrl: location.href,
    userAgent: navigator.userAgent,
    duration: v && isFinite(v.duration) ? Math.round(v.duration) : null,
    course,
  };
}
function pageScan() {
  const out = new Set();
  document.querySelectorAll("video").forEach((v) => {
    if (v.currentSrc) out.add(v.currentSrc);
    if (v.src) out.add(v.src);
    v.querySelectorAll("source").forEach((s) => s.src && out.add(s.src));
  });
  document.querySelectorAll("iframe").forEach((f) => {
    if (/youtube|youtu\.be|vimeo|loom|wistia|mux/i.test(f.src)) out.add(f.src);
  });
  return [...out].filter((u) => !u.startsWith("blob:"));
}

const kind = (u) => /\.m3u8/i.test(u) ? "HLS (m3u8)" : /\.(mp4|webm|mov)(\?|#|$)/i.test(u) ? "Direct video" : "Embed";
const cleanName = (s) => (s || "video").replace(/[\\/:*?"<>|]/g, " ").replace(/\s+/g, " ").trim().slice(0, 120);
const fmtSpeed = (b) => (b ? (b / 1048576).toFixed(2) + " MB/s" : "");
const fmtEta = (s) => (s ? `${Math.floor(s / 60)}m ${s % 60}s` : "");

function setStatus(cls, text) {
  $("dot").className = "dot " + cls;
  $("srv").textContent = text;
}
function banner(msg) {
  $("banner").style.display = msg ? "block" : "none";
  $("banner").textContent = msg || "";
}

async function loadSettings() {
  const { settings } = await chrome.storage.local.get("settings");
  S = { ...S, ...(settings || {}) };
  $("token").value = S.token;
  $("port").value = S.port;
  $("quality").value = S.quality;
  $("cookies").value = S.cookiesBrowser;
  $("outDir").value = S.outDir;
}

async function checkServer() {
  try {
    const p = await api("/ping");
    if (!p.authed) {
      serverOk = false;
      setStatus("warn", "token chahiye");
      banner("Server chal raha hai, lekin token khali/galat hai. Settings mein terminal wala token paste karein.");
      $("settings").open = true;
      return;
    }
    serverOk = true;
    setStatus("ok", "yt-dlp " + p.ytdlp);
    banner(p.ffmpeg ? "" : "ffmpeg nahi mila. HLS (m3u8) videos ke liye install karein: winget install Gyan.FFmpeg");
  } catch {
    serverOk = false;
    setStatus("bad", "server band");
    banner("Local server band hai. server folder mein start.bat chalayein. (Direct mp4 phir bhi browser se download ho sakti hai.)");
  }
}

async function scan() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  try {
    const [m] = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: pageMeta });
    meta = { ...meta, ...(m.result || {}) };
  } catch {
    meta.pageUrl = tab.url || "";
    meta.title = tab.title || "";
  }
  if (!$("title").value) $("title").value = meta.title;
  if (!$("folder").value) $("folder").value = meta.course;

  const { found = {} } = await chrome.storage.session.get("found");
  urls = [...(found[tab.id] || [])];
  try {
    const res = await chrome.scripting.executeScript({ target: { tabId: tab.id, allFrames: true }, func: pageScan });
    res.forEach((r) => (r.result || []).forEach((u) => !urls.includes(u) && urls.push(u)));
  } catch {}
  renderList(tab);
}

function renderList(tab) {
  const list = $("list");
  list.innerHTML = "";
  if (!urls.length) {
    list.innerHTML = '<div class="small" style="margin:8px 0">Koi video link nahi mila. Video play karein aur "Dobara scan" dabayein.</div>';
    return;
  }
  urls.forEach((u, i) => {
    const k = kind(u);
    const div = document.createElement("div");
    div.className = "item";
    div.innerHTML = `<span class="tag">${k}</span><div class="url"></div>`;
    div.querySelector(".url").textContent = u;

    const dl = document.createElement("button");
    dl.textContent = "Download (yt-dlp)";
    dl.onclick = () => startDownload(u, i, dl);
    div.appendChild(dl);

    const cp = document.createElement("button");
    cp.className = "sec";
    cp.textContent = "Link copy";
    cp.onclick = async () => { await navigator.clipboard.writeText(u); cp.textContent = "Copied!"; };
    div.appendChild(cp);
    list.appendChild(div);
  });
}

async function startDownload(url, i, btn) {
  const base = $("title").value.trim() || meta.title || "video";
  const title = i > 0 ? `${base} (${i + 1})` : base;
  if (!serverOk) {
    if (kind(url) === "Direct video") {
      chrome.downloads.download({ url, filename: cleanName(title) + ".mp4" });
      btn.textContent = "Browser se shuru";
    } else {
      banner("Is link ke liye local server zaroori hai. start.bat chalayein.");
    }
    return;
  }
  try {
    await api("/download", "POST", {
      url, title,
      course: $("folder").value.trim(),
      pageUrl: meta.pageUrl, referer: meta.pageUrl, userAgent: meta.userAgent,
      description: meta.description, duration: meta.duration,
      quality: S.quality, cookiesBrowser: S.cookiesBrowser, outDir: S.outDir,
    });
    btn.textContent = "Queue mein";
    refreshJobs();
  } catch (e) {
    banner("Download shuru nahi hua: " + e.message);
  }
}

async function refreshJobs() {
  if (!serverOk) return;
  try {
    const { jobs } = await api("/jobs");
    const box = $("jobs");
    if (!jobs.length) { box.innerHTML = '<div class="small">Abhi koi download nahi.</div>'; return; }
    box.innerHTML = "";
    jobs.forEach((j) => {
      const d = document.createElement("div");
      d.className = "job";
      const active = ["queued", "starting", "downloading", "processing"].includes(j.status);
      const info = j.status === "downloading" ? `${j.percent}% ${fmtSpeed(j.speed)} ${fmtEta(j.eta)}` : j.status;
      d.innerHTML = `<b></b><div class="small"></div><div class="bar"><div style="width:${j.percent || 0}%"></div></div><div class="err"></div>`;
      d.querySelector("b").textContent = j.title;
      d.querySelector(".small").textContent = info;
      d.querySelector(".err").textContent = j.error || "";
      if (active) {
        const b = document.createElement("button");
        b.className = "red"; b.textContent = "Cancel";
        b.onclick = () => api("/cancel", "POST", { id: j.id });
        d.appendChild(b);
      }
      if (j.status === "done") {
        const b = document.createElement("button");
        b.textContent = "Folder kholein";
        b.onclick = () => api("/open", "POST", { id: j.id }).catch(() => {});
        d.appendChild(b);
      }
      box.appendChild(d);
    });
  } catch {}
}

$("save").onclick = async () => {
  S = {
    port: parseInt($("port").value) || 8765,
    token: $("token").value.trim(),
    quality: $("quality").value,
    cookiesBrowser: $("cookies").value,
    outDir: $("outDir").value.trim(),
  };
  await chrome.storage.local.set({ settings: S });
  await checkServer();
  refreshJobs();
};
$("rescan").onclick = scan;
$("clear").onclick = async () => {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const { found = {} } = await chrome.storage.session.get("found");
  delete found[tab.id];
  await chrome.storage.session.set({ found });
  chrome.action.setBadgeText({ tabId: tab.id, text: "" });
  urls = [];
  scan();
};
$("clearJobs").onclick = () => api("/clear", "POST", {}).then(refreshJobs).catch(() => {});

(async () => {
  await loadSettings();
  await checkServer();
  await scan();
  refreshJobs();
  setInterval(refreshJobs, 1000);
})();

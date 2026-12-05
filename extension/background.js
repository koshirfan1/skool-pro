const MEDIA_RE = /\.(m3u8|mp4|webm|mov)(\?|#|$)/i;

async function getMap() {
  const { found = {} } = await chrome.storage.session.get("found");
  return found;
}

chrome.webRequest.onBeforeRequest.addListener(
  (d) => {
    if (d.tabId < 0 || !MEDIA_RE.test(d.url)) return;
    (async () => {
      const found = await getMap();
      const list = found[d.tabId] || [];
      if (!list.includes(d.url)) {
        list.push(d.url);
        found[d.tabId] = list;
        await chrome.storage.session.set({ found });
        chrome.action.setBadgeText({ tabId: d.tabId, text: String(list.length) });
      }
    })();
  },
  { urls: ["<all_urls>"] }
);

chrome.tabs.onRemoved.addListener(async (tabId) => {
  const found = await getMap();
  delete found[tabId];
  await chrome.storage.session.set({ found });
});

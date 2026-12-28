/* Keeps the app itself available offline. The app keeps its own copy of the last reports. */
const CACHE = "ai-news-v2";
const SHELL = ["./", "index.html", "app.css", "app.js", "fonts/libre-franklin.woff2", "fonts/newsreader.woff2", "manifest.webmanifest", "icon.svg", "icon-192.png", "icon-512.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k.startsWith("ai-news-") && k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  if (e.request.method !== "GET" || new URL(e.request.url).origin !== location.origin) return;
  // Network first, so a new version shows up at once; the cache is the offline fallback.
  e.respondWith(fetch(e.request).then((resp) => {
    const copy = resp.clone();
    if (resp.ok) e.waitUntil(caches.open(CACHE).then((c) => c.put(e.request, copy)));
    return resp;
  }).catch(() => caches.match(e.request, { ignoreSearch: true })));
});

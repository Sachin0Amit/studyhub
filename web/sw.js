/* StudyHub service worker — offline app shell.
   Text assets (html/css/js) are NOT content-hashed, so they use network-first
   (updates apply on refresh, cache is the offline fallback). Fonts & icons are
   immutable: cache-first. API calls always go to the network. */
const CACHE = "studyhub-v8";
const SHELL = [
  "/", "/app.css", "/app.js", "/ai.js",
  "/vendor/hls.min.js", "/manifest.webmanifest",
  "/icon-192.png", "/icon-512.png", "/apple-touch-icon.png",
];
const IMMUTABLE = p => p.startsWith("/fonts/") || p.startsWith("/icon-") || p === "/apple-touch-icon.png";

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL).catch(() => {})).then(() => self.skipWaiting()));
});

self.addEventListener("activate", e => {
  e.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;
  if (url.pathname.startsWith("/api/")) return; // always live
  if (IMMUTABLE(url.pathname)) {
    // fonts/icons never change: cache-first
    e.respondWith(
      caches.match(e.request).then(hit => hit || fetch(e.request).then(res => {
        if (res.ok) { const clone = res.clone(); caches.open(CACHE).then(c => c.put(e.request, clone)); }
        return res;
      }))
    );
    return;
  }
  // shell & pages: network-first, cache fallback (keeps the app usable offline)
  e.respondWith(
    fetch(e.request).then(res => {
      if (res.ok && (SHELL.includes(url.pathname) || url.pathname === "/" || url.pathname === "/index.html")) {
        const clone = res.clone();
        caches.open(CACHE).then(c => c.put(e.request, clone));
      }
      return res;
    }).catch(() => caches.match(e.request).then(hit => hit || Response.error()))
  );
});

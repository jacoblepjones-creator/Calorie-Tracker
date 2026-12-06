/* Service worker for Cal AI — installs the app shell for offline support
   while keeping API data and HTML fresh via network-first routing. */

const CACHE_NAME = "cal-ai-v38";
const APP_SHELL = [
  "/",
  "/static/manifest.json?v=38",
  "/static/icon-180.png?v=38",
  "/static/icon-192.png?v=38",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(APP_SHELL)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

const NETWORK_ONLY_PREFIXES = ["/auth", "/diary", "/foods", "/barcode", "/health", "/ai-food", "/ai-coach", "/analyze-meal", "/fix-meal"];

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;
  const url = new URL(event.request.url);
  if (url.origin !== self.location.origin) return;

  // API endpoints: always hit live network; never serve stale SW-cached data.
  if (NETWORK_ONLY_PREFIXES.some((p) => url.pathname.startsWith(p))) {
    event.respondWith(fetch(event.request));
    return;
  }

  // App shell HTML ("/"): network-first so UI updates arrive immediately.
  if (url.pathname === "/" || event.request.mode === "navigate") {
    event.respondWith(
      fetch(event.request)
        .then((response) => {
          if (response && response.ok) {
            const copy = response.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put("/", copy));
          }
          return response;
        })
        .catch(() => caches.match("/"))
    );
    return;
  }

  // Static assets (/static/*): cache-first with background fill.
  event.respondWith(
    caches.match(event.request).then((cached) => {
      if (cached) return cached;
      return fetch(event.request)
        .then((response) => {
          if (response && response.ok) {
            const copy = response.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(event.request, copy));
          }
          return response;
        })
        .catch(() => caches.match(event.request, { ignoreSearch: true }).then((r) => r || Response.error()));
    })
  );
});

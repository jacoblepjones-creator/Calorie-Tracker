/* Service worker for Cal AI — lets the app install to the home screen
   and load the app shell offline.
   Rule: only GET requests are ever cached. POSTs (like /analyze-meal)
   always go straight to the network and are never stored. */

const CACHE_NAME = "cal-ai-v10";
// The app shell: the page itself. (Bump CACHE_NAME if you change index.html.)
const APP_SHELL = ["/", "/static/manifest.json"];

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

self.addEventListener("fetch", (event) => {
  // Never intercept non-GET requests: /analyze-meal POSTs always hit the server.
  if (event.request.method !== "GET") return;

  const url = new URL(event.request.url);
  // Only handle our own origin; leave third-party requests alone.
  if (url.origin !== self.location.origin) return;

  event.respondWith(
    caches.match(event.request).then((cached) => {
      if (cached) return cached;
      return fetch(event.request)
        .then((response) => {
          // Save a copy for offline use, then hand the live response back.
          const copy = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(event.request, copy));
          return response;
        })
        .catch(() => caches.match("/")); // offline fallback: the app shell
    })
  );
});

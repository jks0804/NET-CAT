const CACHE_NAME = "netcat";

const STATIC_ASSETS = [
    "./",
    "./landing.html",
    "https://cdn.jsdelivr.net/npm/@tailwindcss/browser@4",
    "https://unpkg.com/feather-icons",
    "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap",
];

self.addEventListener("install", (event) => {
    event.waitUntil(
        caches.open(CACHE_NAME).then((cache) => {
            console.log("[Service Worker] Caching static assets");
            return cache.addAll(STATIC_ASSETS);
        }),
    );
    self.skipWaiting();
});

self.addEventListener("activate", (event) => {
    event.waitUntil(
        caches.keys().then((cacheNames) => {
            return Promise.all(
                cacheNames.map((name) => {
                    if (name !== CACHE_NAME) {
                        console.log(
                            "[Service Worker] Deleting old cache:",
                            name,
                        );
                        return caches.delete(name);
                    }
                }),
            );
        }),
    );
    self.clients.claim();
});

self.addEventListener("fetch", (event) => {
    // Exclude API calls from Service Worker caching
    if (event.request.url.includes("/api/")) {
        return;
    }

    event.respondWith(
        caches
            .match(event.request)
            .then((cachedResponse) => {
                if (cachedResponse) return cachedResponse;

                return fetch(event.request).then((networkResponse) => {
                    if (
                        event.request.url.startsWith("http") &&
                        event.request.method === "GET"
                    ) {
                        const responseClone = networkResponse.clone();
                        caches.open(CACHE_NAME).then((cache) => {
                            cache.put(event.request, responseClone);
                        });
                    }
                    return networkResponse;
                });
            })
            .catch(() => {
                if (event.request.mode === "navigate") {
                    return caches.match("./landing.html");
                }
            }),
    );
});
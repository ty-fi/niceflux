// niceflux service worker. Registered so the app installs cleanly; offline caching comes in
// milestone M5 (design.md §5.5). Until then every request goes straight to the network.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

// Minimal service worker so the planner can be installed to a phone home screen.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", () => {});  // network only; the Mac must be reachable anyway

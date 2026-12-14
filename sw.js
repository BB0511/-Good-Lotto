/* KkiKki Pick service worker: keep only this app's caches under management. */
const CACHE_PREFIX = 'kikki-pick-';
const CACHE_NAME = `${CACHE_PREFIX}v12`;
const LEGACY_APP_CACHES = new Set(['lotto-v7']);
const CORE_ASSETS = [
  './',
  './index.html',
  './manifest.webmanifest',
  './icon-192.png',
  './icon-512.png'
];
const OPTIONAL_ASSETS = [
  './stores.html',
  './stores.json',
  './stores_detail.json',
  './stores_snapshot.json',
  './stores_12_detail.json',
  './stores_12_meta.json',
  './stores_12_snapshot.json'
];
const NETWORK_FIRST = new Set([
  '/', '/index.html', '/stores.html', '/stores.json',
  '/stores_detail.json', '/stores_snapshot.json', '/stores_12_detail.json', '/stores_12_meta.json', '/stores_12_snapshot.json'
]);

self.addEventListener('install', event => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE_NAME);
    // Core shell failure blocks installation, preserving the previous active worker.
    await cache.addAll(CORE_ASSETS);
    // Optional data/pages must not prevent the app shell from updating.
    await Promise.allSettled(OPTIONAL_ASSETS.map(async path => {
      const response = await fetch(path, { cache: 'no-cache' });
      if (response.ok && response.type === 'basic') await cache.put(path, response);
    }));
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys
      .filter(key => (key.startsWith(CACHE_PREFIX) && key !== CACHE_NAME) || LEGACY_APP_CACHES.has(key))
      .map(key => caches.delete(key)));
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  const path = url.pathname;
  const leaf = path.split('/').pop() || '/';
  const isNavigation = request.mode === 'navigate';
  const isNetworkFirst = isNavigation || NETWORK_FIRST.has(path) || NETWORK_FIRST.has('/' + leaf);
  if (isNetworkFirst) {
    event.respondWith((async () => {
      const cache = await caches.open(CACHE_NAME);
      const cacheKey = new Request(new URL(path, self.location.origin).href, { method: 'GET' });
      try {
        const response = await fetch(request, { cache: 'no-store' });
        // Never replace a good cached response with 404/error HTML or an invalid JSON response.
        if (response.ok && response.type === 'basic') {
          const contentType = response.headers.get('content-type') || '';
          const expectsJson = /\.json$/i.test(path);
          if (!expectsJson || contentType.includes('json')) await cache.put(cacheKey, response.clone());
        }
        return response;
      } catch {
        return (await caches.match(cacheKey))
          || (await caches.match(request))
          || (isNavigation ? await caches.match('./index.html') : null)
          || Response.error();
      }
    })());
    return;
  }

  event.respondWith((async () => {
    const cached = await caches.match(request);
    if (cached) return cached;
    return fetch(request);
  })());
});

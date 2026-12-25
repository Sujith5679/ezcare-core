// Only the public offline page and app icon are retained. No private API,
// authenticated navigation, medical record or conversation is ever cached.
const CACHE = 'ezcare-public-e2'
const PUBLIC = ['/offline.html', '/icon.svg']
self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(PUBLIC)))
})
self.addEventListener('activate', event => {
  event.waitUntil(caches.delete('ezcare-public-e1').then(() => self.clients.claim()))
})
self.addEventListener('fetch', event => {
  const request = event.request
  const url = new URL(request.url)
  if (request.method !== 'GET' || url.origin !== self.location.origin || url.pathname.startsWith('/api/') || request.headers.has('Authorization')) return
  if (request.mode === 'navigate') {
    event.respondWith(fetch(request).catch(() => caches.match('/offline.html')))
  } else if (PUBLIC.includes(url.pathname) && !url.search) {
    event.respondWith(caches.match(request).then(cached => cached || fetch(request)))
  }
})

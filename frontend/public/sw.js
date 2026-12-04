// Service Worker EduClé — cache offline + notifications Web Push
const CACHE = 'educle-v1'
const SHELL = [
  '/',
  '/manifest.webmanifest',
  '/favicon.png',
  '/apple-touch-icon.png',
  '/logo/educle_icone_192.png',
  '/logo/educle_icone_512.png',
]

// ── Installation : mise en cache du shell ──────────────────────────────────
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE).then((cache) => cache.addAll(SHELL))
  )
  self.skipWaiting()
})

// ── Activation : suppression des anciens caches ────────────────────────────
self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))
    )
  )
  self.clients.claim()
})

// ── Fetch : cache-first pour les assets, réseau pour le reste ─────────────
self.addEventListener('fetch', (event) => {
  const { request } = event
  const url = new URL(request.url)

  // Ignorer les requêtes non-GET et les appels API (backend)
  if (request.method !== 'GET') return
  if (url.hostname !== self.location.hostname) return
  if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/auth/')) return

  // Navigation (HTML) : réseau d'abord, cache en secours
  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request)
        .then((response) => {
          const clone = response.clone()
          caches.open(CACHE).then((cache) => cache.put(request, clone))
          return response
        })
        .catch(() => caches.match('/') )
    )
    return
  }

  // Assets statiques (JS, CSS, images, fonts) : cache d'abord, réseau en secours
  event.respondWith(
    caches.match(request).then((cached) => {
      if (cached) return cached
      return fetch(request).then((response) => {
        if (response.ok) {
          const clone = response.clone()
          caches.open(CACHE).then((cache) => cache.put(request, clone))
        }
        return response
      })
    })
  )
})

// ── Notifications Web Push ─────────────────────────────────────────────────
self.addEventListener('push', (event) => {
  if (!event.data) return
  let payload
  try { payload = event.data.json() } catch { payload = { title: 'EduClé', body: event.data.text(), url: '/defis' } }

  event.waitUntil(
    self.registration.showNotification(payload.title || 'EduClé', {
      body: payload.body || '',
      icon: '/logo/educle_icone_192.png',
      badge: '/logo/educle_icone_192.png',
      data: { url: payload.url || '/defis' },
      vibrate: [200, 100, 200],
    })
  )
})

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const demande = (event.notification.data && event.notification.data.url) || '/defis'
  const url = demande.startsWith('/') && !demande.startsWith('//') ? demande : '/defis'
  event.waitUntil(
    clients.matchAll({ type: 'window', includeUncontrolled: true }).then((list) => {
      for (const c of list) {
        if (c.url.includes(self.location.origin) && 'focus' in c) {
          c.navigate(url)
          return c.focus()
        }
      }
      if (clients.openWindow) return clients.openWindow(url)
    })
  )
})

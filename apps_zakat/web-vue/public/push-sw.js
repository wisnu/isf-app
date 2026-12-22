const authorizationPath = '/finance/monitoring/authorization'

function internalPushUrl(value) {
  if (typeof value !== 'string' || !value.startsWith('/') || value.startsWith('//')) {
    return authorizationPath
  }
  try {
    const url = new URL(value, self.location.origin)
    if (url.origin === self.location.origin) return value
  } catch {
    // Invalid URL: fall back to the authorization page.
  }
  return authorizationPath
}

self.addEventListener('push', (event) => {
  let payload
  try {
    payload = event.data?.json()
  } catch {
    return
  }
  if (!payload || typeof payload.title !== 'string' || typeof payload.body !== 'string') return

  event.waitUntil(self.registration.showNotification(payload.title, {
    body: payload.body,
    tag: typeof payload.tag === 'string' && payload.tag ? payload.tag : 'authz-pending',
    renotify: true,
    icon: '/pwa-192x192.png',
    badge: '/pwa-64x64.png',
    data: { url: internalPushUrl(payload.url) },
  }))
})

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const url = internalPushUrl(event.notification.data?.url)
  event.waitUntil((async () => {
    const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
    const app = windows.find((client) => new URL(client.url).origin === self.location.origin)
    if (app) {
      try {
        await app.focus()
        if (await app.navigate(url)) return
      } catch {
        // Tab may have closed; open a new one instead.
      }
    }
    await self.clients.openWindow(url)
  })())
})

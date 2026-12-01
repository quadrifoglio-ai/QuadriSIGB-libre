/* Notifications de l'application : complète le service worker généré à la construction. */
self.addEventListener('push', event => {
  let donnees = {}
  try { donnees = event.data ? event.data.json() : {} } catch (e) { donnees = {} }
  event.waitUntil(self.registration.showNotification(donnees.titre || 'Bibliothèque', {
    body: donnees.corps || '',
    icon: '/pwa-192x192.png',
    badge: '/pwa-192x192.png',
    lang: 'fr',
    data: { lien: donnees.lien || '/mon-compte' },
  }))
})

self.addEventListener('notificationclick', event => {
  event.notification.close()
  const lien = (event.notification.data && event.notification.data.lien) || '/'
  // Seul un chemin du portail est suivi : une charge utile ne peut pas ouvrir un autre site.
  const cible = lien.startsWith('/') && !lien.startsWith('//') ? lien : '/'
  event.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(fenetres => {
    for (const fenetre of fenetres) {
      if ('focus' in fenetre) { fenetre.navigate(cible); return fenetre.focus() }
    }
    return self.clients.openWindow(cible)
  }))
})

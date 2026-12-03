// Service worker: handles fetch + push notifications

self.addEventListener('fetch', function(event) {
  event.respondWith(fetch(event.request));
});

// Show notification when push arrives
self.addEventListener('push', function(event) {
  let data = { title: 'Learning Lab', body: 'Time to study!' };
  if (event.data) {
    try {
      data = event.data.json();
    } catch (e) {
      data.body = event.data.text();
    }
  }

  event.waitUntil(
    self.registration.showNotification(data.title || 'Learning Lab', {
      body: data.body || 'Time to study!',
      icon: '/static/icon-v3-192.png',
      badge: '/static/icon-v3-192.png',
      tag: 'daily-reminder',
      renotify: true,
      data: { url: data.url || '/' }
    })
  );
});

// Open app when notification is clicked
self.addEventListener('notificationclick', function(event) {
  event.notification.close();
  const url = event.notification.data?.url || '/';
  event.waitUntil(
    clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function(windowClients) {
      // Focus existing tab if open
      for (const client of windowClients) {
        if (client.url.includes(self.location.origin) && 'focus' in client) {
          return client.focus();
        }
      }
      // Otherwise open new tab
      return clients.openWindow(url);
    })
  );
});

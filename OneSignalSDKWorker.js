self.addEventListener('notificationclick', function(event) {
  event.stopImmediatePropagation(); // OneSignal 기본 클릭 처리 차단
  event.notification.close();

  const data = event.notification && event.notification.data;
  const targetUrl =
    (data && (data.launchURL || data.url)) ||
    'https://neoakihara.github.io/pension-hub/market.html';

  event.waitUntil(
    clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function(clientList) {
      for (const client of clientList) {
        if ('focus' in client) {
          return client.navigate(targetUrl).then(() => client.focus());
        }
      }
      if (clients.openWindow) {
        return clients.openWindow(targetUrl);
      }
    })
  );
});

importScripts("https://cdn.onesignal.com/sdks/web/v16/OneSignalSDK.sw.js");

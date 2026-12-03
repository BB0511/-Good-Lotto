importScripts('https://www.gstatic.com/firebasejs/10.14.1/firebase-app-compat.js');
importScripts('https://www.gstatic.com/firebasejs/10.14.1/firebase-messaging-compat.js');
importScripts('./firebase-config.js');
if(self.KIKKI_FIREBASE_CONFIG){firebase.initializeApp(self.KIKKI_FIREBASE_CONFIG);const messaging=firebase.messaging();messaging.onBackgroundMessage(payload=>{const n=payload.notification||{};self.registration.showNotification(n.title||'끼끼의 픽', {body:n.body||'새로운 업데이트가 있어요.',icon:'./icon-192.png',data:{url:'./'}});});}
self.addEventListener('notificationclick',e=>{e.notification.close();e.waitUntil(clients.openWindow('./'));});

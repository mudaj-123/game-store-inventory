const CACHE="inventory-shell-v1",SHELL=["/","/static/styles.css","/static/app.js","/static/manifest.webmanifest"];
self.addEventListener("install",e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(SHELL))));
self.addEventListener("activate",e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k!==CACHE).map(k=>caches.delete(k))))));
self.addEventListener("fetch",e=>{if(e.request.method!=="GET"||new URL(e.request.url).pathname.startsWith("/api/"))return;e.respondWith(fetch(e.request).catch(()=>caches.match(e.request))) });
self.addEventListener("push",event=>{let data={title:"库存预警",body:"库存状态发生变化"};try{data=event.data.json()}catch{}event.waitUntil(self.registration.showNotification(data.title,{body:data.body,icon:"/static/icon.svg",badge:"/static/icon.svg",data:{url:"/"}}))});
self.addEventListener("notificationclick",event=>{event.notification.close();event.waitUntil(clients.matchAll({type:"window",includeUncontrolled:true}).then(windows=>windows[0]?windows[0].focus():clients.openWindow(event.notification.data.url||"/")))});

// Service worker de Orión (J17). Solo guarda la CÁSCARA estática de la página (HTML, CSS, JS, icono y manifiesto):
// idéntica para cualquiera, sin conversaciones ni audios ni claves. Cualquier otra petición
// (los envíos de texto y de audio, cualquier POST, lo que sea) va directo a la red y nunca se cachea.
const VERSION = "__VERSION__";                       // el servidor lo reemplaza por la huella de los archivos
const CACHE = "orion-" + VERSION;
const CASCARA = ["/", "/celular.css", "/celular.js", "/orion.svg", "/manifest.webmanifest"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(CASCARA)));
});

self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(nombres =>
    Promise.all(nombres.filter(n => n.startsWith("orion-") && n !== CACHE).map(n => caches.delete(n))))
    .then(() => self.clients.claim()));
});

self.addEventListener("message", e => { if (e.data === "actualizar") self.skipWaiting(); });

self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== self.location.origin || !CASCARA.includes(url.pathname)) return;
  e.respondWith(fetch(e.request).then(r => {                // red primero: si el portátil responde, siempre lo último
    if (r.ok) { const copia = r.clone(); caches.open(CACHE).then(c => c.put(url.pathname, copia)); }
    return r;
  }).catch(() => caches.match(url.pathname)));              // sin conexión: la cáscara guardada
});

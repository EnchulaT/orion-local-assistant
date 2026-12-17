"use strict";
const porId = id => document.getElementById(id);
const chat = porId("chat"), micro = porId("hablar"), estado = porId("estado");
const sonido = porId("sonido"), campo = porId("t");
let ocupado = false, sesion, reproduccion, voz = false;

function burbuja(clase, texto) {
  porId("inicio")?.remove();
  const p = document.createElement("p");
  p.className = clase;
  p.textContent = texto;
  chat.appendChild(p);
  chat.scrollTop = chat.scrollHeight;
}
function actualizar(mensaje = "Listo para conversar") {
  estado.textContent = mensaje;
  porId("enviar").disabled = !!sesion || ocupado;
  micro.disabled = ocupado;
  micro.classList.toggle("grabando", !!sesion?.grabadora);
  micro.querySelector("span").textContent = sesion?.grabadora ? "Soltá para enviar" : "Mantené pulsado para hablar";
}
sonido.onclick = () => {
  voz = !voz;
  if (!voz) reproduccion?.pause();
  sonido.setAttribute("aria-pressed", String(voz));
  sonido.textContent = voz ? "Voz activada" : "Voz apagada";
};
async function enviar(ruta, cuerpo, tipo) {
  ocupado = true;
  reproduccion?.pause();
  actualizar("Esperando al portátil…");
  try {
    const r = await fetch(ruta, {method:"POST", headers:{"Content-Type":tipo, "X-Orion-Voz": voz ? "1" : "0"},
      body:cuerpo, cache:"no-store", signal:AbortSignal.timeout(120000)});
    const d = await r.json();
    if (!r.ok || d.error) { burbuja("nota", d.error || "Falló la consulta."); return; }
    if (ruta === "/audio") burbuja("yo", d.oido || "No se entendió el audio.");
    if (d.respuesta) burbuja("el", d.respuesta);
    if (voz && d.audio) {
      reproduccion = new Audio("data:audio/wav;base64," + d.audio);
      reproduccion.play().catch(() => { burbuja("nota","El navegador bloqueó la reproducción."); });
    }
  } catch {
    burbuja("nota", "No llegó la respuesta. Revisá Tailscale y comprobá el resultado antes de repetir una orden.");
  } finally {
    ocupado = false;
    actualizar();
  }
}

porId("f").onsubmit = e => {
  e.preventDefault();
  const texto = campo.value.trim();
  if (!texto || ocupado || sesion) return;
  burbuja("yo", texto);
  campo.value = "";
  enviar("/texto", JSON.stringify({texto}), "application/json");
};
document.querySelectorAll(".ideas button").forEach(b => b.onclick = () => {
  campo.value = b.textContent;
  campo.focus();
});
function terminar(cancelar = false) {
  if (!sesion) return;
  const s = sesion;
  s.cancelada ||= cancelar;
  if (s.grabadora?.state === "recording") {
    s.grabadora.stop();
    s.flujo.getTracks().forEach(p => p.stop());
  } else if (!s.grabadora) {
    sesion = null;
    actualizar();
  }
}
async function empezar() {
  if (ocupado || sesion) return;
  reproduccion?.pause();
  const s = sesion = {partes: [], cancelada: false};
  actualizar("Esperando permiso del micrófono…");
  try {
    const flujo = await navigator.mediaDevices.getUserMedia({audio:true});
    if (sesion !== s) { flujo.getTracks().forEach(p => p.stop()); return; }
    s.flujo = flujo;
    const recorder = s.grabadora = new MediaRecorder(flujo);
    recorder.ondataavailable = ev => s.partes.push(ev.data);
    recorder.onstop = () => {
      clearTimeout(s.limite);
      flujo.getTracks().forEach(p => p.stop());
      const blob = new Blob(s.partes, {type: recorder.mimeType});
      sesion = null;
      actualizar();
      if (!s.cancelada && blob.size > 1000) enviar("/audio", blob, blob.type || "application/octet-stream");
      else if (!s.cancelada) actualizar("La grabación fue muy corta.");
    };
    recorder.start();
    s.limite = setTimeout(() => terminar(), 30000);
    actualizar("Escuchando · máximo 30 segundos");
  } catch {
    s.flujo?.getTracks().forEach(p => p.stop());
    if (sesion === s) {
      sesion = null;
      actualizar("Sin micrófono. Podés escribir.");
    }
  }
}
micro.onpointerdown = e => {
  if (!e.isPrimary || e.button !== 0) return;
  e.preventDefault();
  micro.setPointerCapture(e.pointerId);
  empezar();
};
micro.onpointerup = e => { if (e.isPrimary) terminar(); };
micro.onpointercancel = () => terminar(true);
micro.oncontextmenu = e => e.preventDefault();
micro.onkeydown = e => {
  if ([" ", "Enter"].includes(e.key)) { e.preventDefault(); if (!e.repeat) empezar(); }
};
micro.onkeyup = e => { if ([" ", "Enter"].includes(e.key)) terminar(); };
window.addEventListener("pagehide", () => terminar(true));
document.addEventListener("visibilitychange", () => { if (document.hidden) terminar(true); });

// J17: instalable y con actualización. Si hay una versión nueva esperando, se activa y se recarga una sola vez.
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").then(reg => {
    reg.addEventListener("updatefound", () => {
      const nuevo = reg.installing;
      nuevo && nuevo.addEventListener("statechange", () => {
        if (nuevo.state === "installed" && navigator.serviceWorker.controller) nuevo.postMessage("actualizar");
      });
    });
  }).catch(() => {});
  let recargado = false;
  navigator.serviceWorker.addEventListener("controllerchange", () => { if (!recargado) { recargado = true; location.reload(); } });
}

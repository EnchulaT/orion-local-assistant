"use strict";
const porId = id => document.getElementById(id);
const nodo = (etiqueta, texto, clase) => {
  const el = document.createElement(etiqueta);
  if (texto != null) el.textContent = texto;
  if (clase) el.className = clase;
  return el;
};
function fila(nombre, valor) {
  const el = nodo("div", null, "fila");
  el.append(nodo("span", nombre), nodo("span", valor));
  return el;
}
const formato = ms => Number.isFinite(ms) ? (ms / 1000).toLocaleString("es-CO", {maximumFractionDigits: 2}) + " s" : "—";
const ram = mib => (mib / 1024).toLocaleString("es-CO", {maximumFractionDigits: 2}) + " GiB";
function mediana(xs) {
  xs.sort((a,b) => a-b);
  return (xs[Math.floor(xs.length/2)] + xs[Math.floor((xs.length-1)/2)]) / 2;
}
let datos, pausa = false, ocupado = false, ultima = "";
function detalle(t) {
  const el = nodo("details"), titulo = nodo("summary"), centro = nodo("div");
  el.dataset.id = [t.fecha,t.origen,t.texto].join("|");
  centro.append(nodo("div",t.texto || t.estado),nodo("small",[t.origen,t.motor,t.ruta].filter(Boolean).join(" · ")));
  titulo.append(nodo("time",t.fecha.slice(11,19)),centro,nodo("span", t.estado, "badge" + (t.estado === "completo" ? "" : " alerta")));
  el.append(titulo,fila("Fecha", new Date(t.fecha).toLocaleString("es-CO")));
  for (const a of t.acciones) {
    el.append(fila(a.nombre, [a.permiso, a.resultado, formato(a.ms)].join(" · ")));
    if (Object.keys(a.args).length) el.append(fila("Parámetros", JSON.stringify(a.args)));
  }
  if (t.id) {
    const campo = document.createElement("input");
    campo.value = t.texto_corregido || t.texto || ""; campo.setAttribute("aria-label", "Transcripción corregida");
    const guardar = nodo("button", "Corregir");
    const aviso = nodo("small", t.texto_corregido ? "Versión " + t.version : "Sin corregir");
    let version = t.version || 0;
    guardar.onclick = async () => {
      const r = await fetch("/transcripcion", {method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({id: t.id, version, texto: campo.value})});
      const c = await r.json().catch(() => ({}));
      if (c.ok) { version = c.version; aviso.textContent = "Guardado · versión " + c.version; }
      else aviso.textContent = c.error || "No se pudo guardar";
    };
    el.append(fila("Corrección", campo), guardar, aviso);
  }
  if (t.despertar) el.append(fila("Activación", JSON.stringify(t.despertar.puntajes)));
  el.append(fila("RAM al terminar", ram(t.rss_mib)), nodo("small", "Milisegundos desde " + ("fin_habla" in t.ms ? "el fin del habla" : "el inicio")));
  for (const [nombre, ms] of Object.entries(t.ms).sort((a,b) => a[1]-b[1])) el.append(fila(nombre, ms + " ms"));
  for (const p of t.procesos) el.append(fila(p.nombre, p.rss_mib + " MiB"));
  return el;
}
function trabajo(j) {
  const el = fila(j.tipo + " · " + j.texto, j.estado);
  const activo = ["pendiente", "esperando", "en curso"].includes(j.estado);
  if (!activo && !["hecho", "falló", "revisar"].includes(j.estado)) return el;
  const boton = nodo("button", activo ? "Cancelar" : "Descartar resultado");
  boton.onclick = async () => {
    boton.disabled = true;
    await fetch("/trabajo", {method: "POST", headers: {"Content-Type": "application/json"},
                             body: JSON.stringify({id: j.id, accion: activo ? "cancelar" : "descartar"})});
  };
  el.append(boton);
  return el;
}
function turnos() {
  if (!datos) return;
  const busqueda = porId("filtro").value.toLowerCase();
  const items = datos.turnos.filter(t => [t.texto,t.origen,t.ruta,t.estado,...t.acciones.map(a=>a.nombre)].join(" ").toLowerCase().includes(busqueda));
  const abiertos = new Set([...document.querySelectorAll("details[open]")].map(el=>el.dataset.id));
  const nodos = items.map(t=>{const el=detalle(t); el.open=abiertos.has(el.dataset.id); return el;});
  porId("turnos").replaceChildren(...(nodos.length ? nodos : [nodo("p", busqueda ? "Sin coincidencias." : "Todavía no hay turnos registrados.")]));
}
let agendaVista = null;
function agenda() {
  const editando = document.activeElement && document.activeElement.closest && document.activeElement.closest("#agenda");
  const marca = JSON.stringify(datos.agenda);
  if (editando || marca === agendaVista) return;                // no pisar lo que se está escribiendo
  agendaVista = marca;
  const items = datos.agenda.map(a => {
    const el = nodo("div", "", "recuerdo" + (a.estado === "vencido" ? " alerta" : ""));
    const texto = document.createElement("input");
    texto.value = a.texto; texto.setAttribute("aria-label", "Recordatorio " + a.id);
    const cuando = document.createElement("input");
    cuando.type = "datetime-local"; cuando.value = a.cuando || ""; cuando.setAttribute("aria-label", "Fecha de " + a.id);
    const aviso = nodo("small", a.estado + " · " + a.vence + " · pantalla " + (a.entregas.visual || "—") + " · voz " + (a.entregas.voz || "—"));
    const enviar = async cambios => {
      const r = await fetch("/agenda", {method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({id: a.id, version: a.version, cambios})});
      const c = await r.json().catch(() => ({}));
      aviso.textContent = c.ok ? "Guardado" : (c.error || "No se pudo guardar");
      if (c.ok) agendaVista = null;
    };
    const guardar = nodo("button", "Guardar");
    guardar.onclick = () => enviar({texto: texto.value, ...(cuando.value && cuando.value !== a.cuando ? {cuando: cuando.value} : {})});
    const hecho = nodo("button", a.estado === "hecho" ? "Reabrir" : "Hecho");
    hecho.onclick = () => enviar({hecho: a.estado !== "hecho"});
    el.append(texto, cuando, guardar, hecho, aviso);
    return el;
  });
  porId("agenda").replaceChildren(...(items.length ? items : [nodo("p", "Sin recordatorios.")]));
}
let memoriaVista = null;
function recuerdos() {
  const editando = document.activeElement && document.activeElement.closest && document.activeElement.closest("#recuerdos");
  const marca = datos.memoria_version + ":" + datos.recuerdos.length;
  if (editando || marca === memoriaVista) return;               // no pisar lo que se está escribiendo
  memoriaVista = marca;
  const items = datos.recuerdos.map(r => {
    const el = nodo("div", "", "recuerdo" + (r.estado === "vencido" ? " alerta" : ""));
    const campo = document.createElement("input");
    campo.value = r.texto; campo.setAttribute("aria-label", "Recuerdo " + r.id);
    const guardar = nodo("button", "Guardar");
    const aviso = nodo("small", r.tipo + " · " + r.procedencia + (r.estado === "vencido" ? " · vencido" : ""));
    guardar.onclick = async () => {
      const respuesta = await fetch("/recuerdo", {method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({id: r.id, texto: campo.value})});
      const cuerpo = await respuesta.json().catch(() => ({}));
      aviso.textContent = cuerpo.ok ? "Guardado" : (cuerpo.error || "No se pudo guardar");
      if (cuerpo.ok) memoriaVista = null;
    };
    el.append(campo, guardar, aviso);
    return el;
  });
  porId("recuerdos").replaceChildren(...(items.length ? items : [nodo("p", "Sin recuerdos guardados.")]));
}
async function refrescar() {
  if (pausa || ocupado) return;
  ocupado = true;
  try {
    const r = await fetch("/datos", {cache:"no-store"});
    if (!r.ok) throw Error();
    const nuevo = await r.json();
    if (pausa) return;
    datos = nuevo;
    const total = datos.procesos.reduce((n,p)=>n+p.rss_mib,0);
    porId("ram").textContent = ram(total);
    porId("uso").value = total;
    const marcas = datos.turnos.map(t=>t.ms);
    const tiempos = marcas.filter(m=>"fin_habla" in m).map(m=>m.tts_primer_audio).filter(Number.isFinite);
    porId("audio").textContent = formato(mediana(tiempos));
    porId("cantidad").textContent = tiempos.length + " turnos con primer audio";
    porId("stt").textContent = formato(mediana(marcas.map(m=>m.stt_listo-m.stt_cierre).filter(Number.isFinite)));
    porId("procesos").replaceChildren(...datos.procesos.sort((a,b)=>b.rss_mib-a.rss_mib).map(p=>fila(p.nombre,p.rss_mib+" MiB")));
    porId("trabajos").replaceChildren(...(datos.trabajos.length ? datos.trabajos.map(trabajo) : [nodo("p","Sin trabajos recientes.")]));
    agenda();
    recuerdos();
    const clave = JSON.stringify(datos.turnos);
    if (ultima !== clave) { turnos(); ultima = clave; }
    porId("estado").textContent = "En vivo · " + new Date().toLocaleTimeString("es-CO");
  } catch { porId("estado").textContent = "Sin conexión local"; }
  finally { ocupado = false; }
}
porId("filtro").oninput = turnos;
porId("pausa").onclick = () => {
  pausa = !pausa;
  porId("pausa").textContent = pausa ? "Reanudar" : "Pausar";
  if (pausa) porId("estado").textContent = "En pausa";
  else refrescar();
};
refrescar();
setInterval(refrescar, 2500);

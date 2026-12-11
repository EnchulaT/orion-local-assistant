// Cara de BMO en pixel art (91 × 63 píxeles, ampliada ×3 con CSS).
// Viene de la maqueta v5 aprobada (docs/superpowers/specs/2026-12-03-cara-bmo-design.md).
//
// API: bmo.recibir({...}) con una o varias de estas claves:
//   expresion: 'reposo' | 'contento' | 'feliz' | 'escuchando' | 'pensando' | 'preocupado' |
//              'sorprendido' | 'molesto' | 'nervioso'
//   hablar:    'charla' | 'alegre' | 'explicando' | null (deja de hablar)
//   grande:    true | false (crece con rebote / se encoge)
//   timer:     segundos (añade un timer; se muestra el que termina primero)
//   buscar:    'texto' (pantalla de búsqueda) | null (vuelve a la cara)
//   esconder:  true | false | 'alternar'
//   reposo:    true  (vuelve a la cara de reposo o, si hay un timer, a la cuenta)
(function () {
  const RW = 91, RH = 63, ESC = RW / 300, ZOOM = 1.2, CX = 150, CY = 107;
  const num = s => s.match(/-?\d+(\.\d+)?/g).map(Number);
  const BOCAS = Object.fromEntries(Object.entries({
    nada:     'M148 122 Q150 122 152 122 Q150 122',
    neutra:   'M132 121 Q150 118 168 121 Q150 124',
    linea:    'M136 122 Q150 122 164 122 Q150 122',
    pildora:  'M134 120 Q150 115 166 120 Q150 130',
    pildoraG: 'M130 118 Q150 110 170 118 Q150 138',
    o:        'M143 122 Q150 113 157 122 Q150 131',
    oChica:   'M146 122 Q150 118 154 122 Q150 126',
    sonrisa:  'M128 116 Q150 121 172 116 Q150 140',
    grande:   'M122 113 Q150 119 178 113 Q150 152',
    lado:     'M150 122 Q162 119 174 122 Q162 125',
  }).map(([k, v]) => [k, num(v)]));
  const LENGUA = { pildora: [124, 9, 3], pildoraG: [129, 12, 5], o: [127, 5, 3], sonrisa: [129, 12, 5], grande: [134, 17, 7] };
  const CEJAS = {
    arqueadas:   [[84, 66, 96, 57, 108, 66], [192, 66, 204, 57, 216, 66], 2],
    preocupadas: [[82, 72, 96, 68, 108, 61], [192, 61, 204, 68, 218, 72], 3.2],
    molestas:    [[78, 70, 96, 69, 114, 70], [186, 70, 204, 69, 222, 70], 8],
    unaArriba:   [null, [192, 64, 204, 55, 216, 64], 2],
  };
  const BAJO = {
    feliz:  [[86, 106, 96, 112, 106, 106], [194, 106, 204, 112, 214, 106]],
    triste: [[86, 112, 98, 110, 104, 103], [196, 103, 202, 110, 214, 112]],
  };
  const EXPR = {
    reposo:      { boca: 'neutra' },
    contento:    { boca: 'sonrisa', lengua: 1 },
    feliz:       { boca: 'grande', lengua: 1, arcos: 1 },
    escuchando:  { boca: 'oChica', ojo: 1.15 },
    pensando:    { boca: 'lado', cejas: 'unaArriba', mira: [10, -8] },
    preocupado:  { boca: 'oChica', cejas: 'preocupadas', bajo: 'triste' },
    sorprendido: { boca: 'o', cejas: 'arqueadas', ojo: 1.2, lengua: 1 },
    molesto:     { ondas: 1, cejas: 'molestas', bajo: 'triste' },
    nervioso:    { dientes: 1, boca: 'linea' },
    // bases de las tres formas de hablar
    charla:      { boca: 'pildora', lengua: 1 },
    alegre:      { boca: 'sonrisa', lengua: 1, arcos: 1 },
    explicando:  { boca: 'linea', cejas: 'unaArriba', mira: [-8, -2] },
  };
  // cada forma de hablar: qué bocas usa, a qué ritmo, y qué más se mueve
  const HABLAS = {
    charla:     { bocas: ['pildora', 'pildoraG', 'o', 'dientes', 'linea', 'pildora', 'oChica', 'pildoraG', 'dientes'], ms: [80, 190] },
    alegre:     { bocas: ['sonrisa', 'grande', 'pildoraG', 'grande', 'o', 'sonrisa'], ms: [90, 170], salta: 1 },
    explicando: { bocas: ['linea', 'pildora', 'neutra', 'oChica', 'pildora', 'linea', 'dientes'], ms: [130, 260], mira: 1 },
  };
  const COL = { menta: '#c6f5d2', tinta: '#161616', boca: '#2f7d3a', lengua: '#6cc876', blanco: '#ffffff' };
  const PALETA = Object.values(COL).map(h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)));

  // ---------- letra pixelada de 3 × 5 ----------
  const F = {};
  ('0:111101101101111 1:010110010010111 2:111001111100111 3:111001111001111 4:101101111001001 5:111100111001111 ' +
   '6:111100111101111 7:111001010010010 8:111101111101111 9:111101111001111 ::000010000010000 a:010101111101101 ' +
   'b:110101110101110 c:011100100100011 d:110101101101110 e:111100110100111 f:111100110100100 g:011100101101011 ' +
   'h:101101111101101 i:111010010010111 j:001001001101010 k:101101110101101 l:100100100100111 m:101111111101101 ' +
   'n:110101101101101 o:010101101101010 p:110101110100100 q:010101101110011 r:110101110101101 s:011100010001110 ' +
   't:111010010010010 u:101101101101111 v:101101101101010 w:101101111111101 x:101101010101101 y:101101010010010 ' +
   'z:111001010100111 #:101111101111101 %:101001010100101 _:000000000000000').split(' ')
    .forEach(g => { F[g[0] === '_' ? ' ' : g[0]] = g.slice(2); });
  function texto(ctx, s, x, y, e = 1, color = COL.tinta) {
    ctx.fillStyle = color;
    [...s].forEach((ch, k) => { const g = F[ch] || F[' '];
      for (let i = 0; i < 15; i++) if (g[i] === '1') ctx.fillRect(x + k * 4 * e + (i % 3) * e, y + (i / 3 | 0) * e, e, e); });
  }
  const ancho = (s, e = 1) => s.length * 4 * e - e;

  // ---------- estado numérico de la cara ----------
  const base = () => ({ mira: [0, 0], dy: 0, ojo: 1, arco: 0, cejaI: [84, 66, 96, 62, 108, 66], cejaD: [192, 66, 204, 62, 216, 66], cejaW: 2, cejaIA: 0, cejaDA: 0,
    bajoI: BAJO.feliz[0], bajoD: BAJO.feliz[1], bajoA: 0, boca: BOCAS.neutra, bocaA: 1, lengua: [122, 0, 0], lenguaA: 0, dientesA: 0, ondasA: 0 });
  function bocaObjetivo(b, conLengua) {
    if (b === 'dientes') return { boca: BOCAS.linea, bocaA: 0, lenguaA: 0, dientesA: 1 };
    return { boca: BOCAS[b], bocaA: 1, lengua: LENGUA[b] || [122, 0, 0], lenguaA: conLengua && LENGUA[b] ? 1 : 0, dientesA: 0 };
  }
  function objetivo(e, actual) {
    const x = EXPR[e], t = { ...actual, dy: 0 };
    const ce = x.cejas && CEJAS[x.cejas];
    t.cejaIA = ce && ce[0] ? 1 : 0; t.cejaDA = ce && ce[1] ? 1 : 0;
    if (ce) { if (ce[0]) t.cejaI = ce[0]; if (ce[1]) t.cejaD = ce[1]; t.cejaW = ce[2]; }
    t.bajoA = x.bajo ? 1 : 0; if (x.bajo) { t.bajoI = BAJO[x.bajo][0]; t.bajoD = BAJO[x.bajo][1]; }
    t.arco = x.arcos ? 1 : 0; t.ojo = x.ojo || 1; t.mira = x.mira || [0, 0];
    Object.assign(t, bocaObjetivo(x.dientes ? 'dientes' : (x.boca || 'nada'), !!x.lengua));
    t.ondasA = x.ondas ? 1 : 0; if (x.ondas) { t.bocaA = 0; t.lenguaA = 0; t.dientesA = 0; }
    return t;
  }
  const mezcla = (a, b, k) => Array.isArray(a) ? a.map((v, i) => v + (b[i] - v) * k) : a + (b - a) * k;
  const suave = k => k < .5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;

  // ---------- dibujo a 91 × 63 ----------
  function cuantizar(ctx) {
    const img = ctx.getImageData(0, 0, RW, RH), d = img.data;
    for (let i = 0; i < d.length; i += 4) {
      if (d[i + 3] < 128) { d[i + 3] = 0; continue; }
      let mejor = 0, md = 1e9;
      PALETA.forEach((c, j) => { const dd = (d[i] - c[0]) ** 2 + (d[i + 1] - c[1]) ** 2 + (d[i + 2] - c[2]) ** 2; if (dd < md) { md = dd; mejor = j; } });
      [d[i], d[i + 1], d[i + 2]] = PALETA[mejor]; d[i + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
  }
  function fondo(ctx) {
    ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, RW, RH);
    ctx.setTransform(ESC, 0, 0, ESC, 0, 0);
    ctx.beginPath(); ctx.roundRect(2, 2, 296, 206, 6);
    ctx.fillStyle = COL.menta; ctx.fill(); ctx.lineWidth = 1 / ESC; ctx.strokeStyle = COL.tinta; ctx.stroke();
  }
  function dibujarCara(ctx, S, parpadeo) {
    fondo(ctx);
    const lw = w => Math.max(w * ESC * ZOOM, 1) / (ESC * ZOOM);
    ctx.translate(CX, CY + S.dy); ctx.scale(ZOOM, ZOOM); ctx.translate(-CX, -CY);
    ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    const quad = p => { ctx.beginPath(); ctx.moveTo(p[0], p[1]); ctx.quadraticCurveTo(p[2], p[3], p[4], p[5]); };
    ctx.save(); ctx.translate(S.mira[0], S.mira[1]);
    for (const cx of [96, 204]) {
      ctx.globalAlpha = 1 - S.arco; ctx.fillStyle = COL.tinta;
      ctx.beginPath(); ctx.ellipse(cx, 92, 4.6 * S.ojo, Math.max(.6, 7.6 * S.ojo * parpadeo), 0, 0, 7); ctx.fill();
      ctx.globalAlpha = S.arco; ctx.lineWidth = lw(2.6); ctx.strokeStyle = COL.tinta;
      ctx.beginPath(); ctx.moveTo(cx - 10, 95); ctx.quadraticCurveTo(cx, 95 - 13 * parpadeo, cx + 10, 95); ctx.stroke();
    }
    ctx.restore(); ctx.globalAlpha = 1; ctx.strokeStyle = COL.tinta;
    [[S.cejaI, S.cejaIA, S.cejaW], [S.cejaD, S.cejaDA, S.cejaW], [S.bajoI, S.bajoA, 1.4], [S.bajoD, S.bajoA, 1.4]].forEach(([p, a, w]) => {
      if (a < .02) return; ctx.globalAlpha = a; ctx.lineWidth = lw(w); quad(p); ctx.stroke(); });
    ctx.globalAlpha = 1;
    const b = S.boca;
    const camino = () => { ctx.beginPath(); ctx.moveTo(b[0], b[1]); ctx.quadraticCurveTo(b[2], b[3], b[4], b[5]); ctx.quadraticCurveTo(b[6], b[7], b[0], b[1]); ctx.closePath(); };
    if (S.bocaA > .02) {
      ctx.globalAlpha = S.bocaA; camino(); ctx.fillStyle = COL.boca; ctx.fill();
      if (S.lenguaA > .02 && S.lengua[1] > .5) { ctx.save(); camino(); ctx.clip(); ctx.globalAlpha = S.bocaA * S.lenguaA;
        ctx.beginPath(); ctx.ellipse(150, S.lengua[0], S.lengua[1], S.lengua[2], 0, 0, 7); ctx.fillStyle = COL.lengua; ctx.fill(); ctx.restore(); }
      ctx.globalAlpha = S.bocaA; camino(); ctx.lineWidth = lw(1.5); ctx.strokeStyle = COL.tinta; ctx.stroke();
    }
    if (S.dientesA > .02) { ctx.globalAlpha = S.dientesA; ctx.beginPath(); ctx.roundRect(133, 117, 34, 10, 5);
      ctx.fillStyle = COL.blanco; ctx.fill(); ctx.lineWidth = lw(1.5); ctx.strokeStyle = COL.tinta; ctx.stroke(); }
    if (S.ondasA > .02) { ctx.globalAlpha = S.ondasA; ctx.lineWidth = lw(1.6); ctx.stroke(new Path2D('M130 122 q4 -5 8 0 t8 0 t8 0 t8 0 t8 0')); }
    ctx.globalAlpha = 1;
    cuantizar(ctx);
  }
  function dibujarTimer(ctx, restante, total) {
    fondo(ctx); cuantizar(ctx); ctx.setTransform(1, 0, 0, 1, 0, 0);
    const s = Math.ceil(restante / 1000), t = `${String(s / 60 | 0).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
    texto(ctx, t, (RW - ancho(t, 3)) >> 1, 12, 3);
    const x0 = 18, w = RW - 36;
    ctx.fillStyle = COL.tinta; ctx.fillRect(x0, 33, w, 1); ctx.fillRect(x0, 38, w, 1); ctx.fillRect(x0, 33, 1, 6); ctx.fillRect(x0 + w - 1, 33, 1, 6);
    ctx.fillStyle = COL.boca; ctx.fillRect(x0 + 1, 34, Math.round((w - 2) * restante / total), 4);
    texto(ctx, 'temporizador', (RW - ancho('temporizador')) >> 1, 45);
  }
  function dibujarBusca(ctx, escrito, ahora) {
    fondo(ctx); cuantizar(ctx); ctx.setTransform(1, 0, 0, 1, 0, 0);
    // lupa
    ctx.fillStyle = COL.tinta;
    [[1,0],[2,0],[3,0],[0,1],[4,1],[0,2],[4,2],[0,3],[4,3],[1,4],[2,4],[3,4],[4,5],[5,6],[6,7]].forEach(([x, y]) => ctx.fillRect(10 + x, 20 + y, 1, 1));
    // caja
    const x0 = 20, y0 = 18, w = 62, h = 11;
    ctx.fillStyle = COL.blanco; ctx.fillRect(x0 + 1, y0 + 1, w - 2, h - 2);
    ctx.fillStyle = COL.tinta; ctx.fillRect(x0, y0, w, 1); ctx.fillRect(x0, y0 + h - 1, w, 1); ctx.fillRect(x0, y0, 1, h); ctx.fillRect(x0 + w - 1, y0, 1, h);
    const vis = escrito.slice(-14);
    texto(ctx, vis, x0 + 3, y0 + 3);
    if ((ahora / 400 | 0) % 2) { ctx.fillStyle = COL.tinta; ctx.fillRect(x0 + 3 + vis.length * 4, y0 + 3, 2, 5); }
    // puntos que saltan
    for (let k = 0; k < 3; k++) {
      const fase = ((ahora / 1000) - k * .15) % 1, alto = fase < .3 ? Math.round(Math.sin(fase / .3 * Math.PI) * 4) : 0;
      ctx.fillStyle = alto ? COL.tinta : COL.boca; ctx.fillRect(38 + k * 6, 40 - alto, 3, 3);
    }
  }

  // ---------- una pantalla viva: cara + modos, con disuelto de píxeles ----------
  const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map(v => (v + .5) / 16);
  function crearPantalla(canvas) {
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    const capa = () => Object.assign(document.createElement('canvas'), { width: RW, height: RH }).getContext('2d', { willReadFrequently: true });
    const cCara = capa(), cModo = capa();
    const p = { S: base(), desde: null, hacia: null, t0: 0, dur: 1, parp0: -1e9, vista: 'cara', previa: 'cara', tv: -1e9,
      finTimer: 0, totalTimer: 1, escrito: '' };
    p.ir = (hacia, dur) => { p.desde = JSON.parse(JSON.stringify(p.S)); p.hacia = hacia; p.t0 = performance.now(); p.dur = dur; };
    p.poner = (e, parp = true) => { p.ir(objetivo(e, p.hacia || p.S), 420); if (parp) p.parpadear(); };
    p.ponBoca = (b, conLengua, extra = {}, dur = 60) => p.ir({ ...(p.hacia || p.S), ...bocaObjetivo(b, conLengua), ...extra }, dur);
    p.mover = (extra, dur) => p.ir({ ...(p.hacia || p.S), ...extra }, dur);
    p.parpadear = () => p.parp0 = performance.now();
    p.ver = v => { if (v === p.vista) return; p.previa = p.vista; p.vista = v; p.tv = performance.now(); };
    const pintar = (c, vista, ahora, parp) => {
      if (vista === 'cara') dibujarCara(c, p.S, parp);
      else if (vista === 'timer') dibujarTimer(c, Math.max(0, p.finTimer - Date.now()), p.totalTimer);
      else dibujarBusca(c, p.escrito, ahora);
    };
    p.sucio = true;
    p.cuadro = ahora => {
      // Solo pinta si algo se mueve: transición, parpadeo, disuelto entre vistas, vista animada
      // (timer/búsqueda) o un cambio pedido. Pintar 60 veces por segundo una imagen quieta gastaba
      // ~45 % de CPU en WebKit (2026-12-06).
      const animando = p.hacia || (ahora - p.parp0) < 150 || (ahora - p.tv) < 420 || p.vista !== 'cara';
      if (!animando && !p.sucio) return;
      p.sucio = false;
      if (p.hacia) { const k = Math.max(0, Math.min(1, (ahora - p.t0) / p.dur)), e = suave(k);
        for (const key in p.hacia) p.S[key] = mezcla(p.desde[key], p.hacia[key], e); if (k >= 1) p.hacia = null; }
      const tp = (ahora - p.parp0) / 150, parp = tp >= 0 && tp < 1 ? 1 - .9 * Math.sin(Math.PI * tp) : 1;
      const kv = Math.max(0, Math.min(1, (ahora - p.tv) / 420));
      if (kv >= 1) { pintar(ctx, p.vista, ahora, parp); return; }
      pintar(cCara, p.previa, ahora, parp); pintar(cModo, p.vista, ahora, parp);
      const a = cCara.getImageData(0, 0, RW, RH), b = cModo.getImageData(0, 0, RW, RH);
      for (let y = 0; y < RH; y++) for (let x = 0; x < RW; x++)
        if (BAYER[(y % 4) * 4 + (x % 4)] < kv) { const i = (y * RW + x) * 4; for (let j = 0; j < 4; j++) a.data[i + j] = b.data[i + j]; }
      ctx.putImageData(a, 0, 0);
    };
    return p;
  }


  // ---------- la ventana ----------
  const raiz = document.getElementById('bmo');
  const lienzo = Object.assign(document.createElement('canvas'), { width: RW, height: RH });
  raiz.appendChild(lienzo);
  const P = crearPantalla(lienzo);
  // Escondida no se pinta nada; al volver a mostrarse se repinta una vez (P.sucio).
  (function bucle() {
    if (!raiz.classList.contains('oculto')) P.cuadro(performance.now());
    requestAnimationFrame(bucle);
  })();
  P.poner('reposo', false);

  let enReposo = true;
  (function parpadear() { P.parpadear(); setTimeout(parpadear, 1800 + Math.random() * 3200); })();
  setInterval(() => { if (enReposo && !hablarT) P.mover({ mira: [(Math.random() - .5) * 20, (Math.random() - .5) * 6] }, 450); }, 2600);

  // timers: se muestra el que termina primero; al llegar a cero, de vuelta a la cara
  let timers = [];
  const timerActivo = () => { const ahora = Date.now(); timers = timers.filter(t => t.fin > ahora); return timers.sort((a, b) => a.fin - b.fin)[0]; };
  setInterval(() => {
    const t = timerActivo();
    if (t) { P.finTimer = t.fin; P.totalTimer = t.total; }
    else if (P.vista === 'timer') P.ver('cara');
  }, 250);

  // Al pedir un timer, el reloj se queda al menos 2,5 s aunque BMO empiece a contestar.
  let relojHasta = 0, verCaraT = null;
  function volverACara() {
    clearTimeout(verCaraT);
    const falta = relojHasta - Date.now();
    if (P.vista === 'timer' && falta > 0) { verCaraT = setTimeout(() => { if (!enReposo) P.ver('cara'); }, falta); return; }
    if (P.vista !== 'cara') P.ver('cara');
  }

  let hablarT = null;
  function hablar(modo) {
    clearTimeout(hablarT); hablarT = null;
    if (!modo || !HABLAS[modo]) return;
    const h = HABLAS[modo]; let ultima = '', n = 0;
    if (P.vista !== 'busca') volverACara();
    P.poner(modo);
    (function paso() {
      let m; do { m = h.bocas[Math.random() * h.bocas.length | 0]; } while (m === ultima);
      ultima = m; n++;
      const extra = {};
      if (h.salta) extra.dy = n % 2 ? -5 : 0;
      if (h.mira && Math.random() < .12) { extra.mira = [(Math.random() - .5) * 22, -2]; P.parpadear(); }
      P.ponBoca(m, true, extra, h.salta ? 90 : 60);
      hablarT = setTimeout(paso, h.ms[0] + Math.random() * (h.ms[1] - h.ms[0]));
    })();
  }

  let tecleoT = null;
  function buscar(meta) {
    clearInterval(tecleoT); tecleoT = null;
    if (meta == null) { if (P.vista === 'busca') P.ver('cara'); return; }
    meta = String(meta).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
    const basura = 'qx7#kaz%typ3w'; let i = 0;
    P.ver('busca');
    tecleoT = setInterval(() => {
      P.escrito = i < 9 ? Array.from({ length: 1 + i }, () => basura[Math.random() * basura.length | 0]).join('') : meta.slice(0, i - 8);
      if (i - 8 >= meta.length) { clearInterval(tecleoT); tecleoT = null; }
      i++;
    }, 110);
  }

  function recibir(m) {
    if ('esconder' in m) raiz.classList.toggle('oculto', m.esconder === 'alternar' ? !raiz.classList.contains('oculto') : !!m.esconder);
    if ('esconder' in m && !raiz.classList.contains('oculto')) P.sucio = true;
    if ('grande' in m) raiz.classList.toggle('grande', !!m.grande);
    if ('timer' in m && m.timer > 0) {
      const total = m.timer * 1000; timers.push({ fin: Date.now() + total, total });
      timerActivo(); const t = timers[0]; P.finTimer = t.fin; P.totalTimer = t.total;
      relojHasta = Date.now() + 2500; P.ver('timer');
    }
    if ('buscar' in m) buscar(m.buscar);
    if ('hablar' in m) hablar(m.hablar);
    if ('expresion' in m && EXPR[m.expresion]) {
      hablar(null);
      if (P.vista !== 'busca') volverACara();
      P.poner(m.expresion);
      enReposo = m.expresion === 'reposo';
    }
    if (m.reposo) {
      hablar(null); buscar(null); enReposo = true; P.poner('reposo'); clearTimeout(verCaraT);
      P.ver(timerActivo() ? 'timer' : 'cara');
    } else if ('hablar' in m || 'expresion' in m) {
      enReposo = enReposo && !m.hablar;
    }
  }

  window.bmo = { recibir, EXPR: Object.keys(EXPR), HABLAS: Object.keys(HABLAS) };
})();

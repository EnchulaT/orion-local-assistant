const {chromium} = require(process.env.PLAYWRIGHT_PATH || "/usr/lib/node_modules/@playwright/cli/node_modules/playwright");
const {join} = require("node:path");
const {pathToFileURL} = require("node:url");
const assert = require("node:assert/strict");
const {PORTAL, TABLERO, SALIDA} = process.env;
(async () => {
  const navegador = await chromium.launch({executablePath:"/usr/bin/google-chrome-stable", chromiumSandbox:true,
    args:["--disable-background-networking","--disable-sync","--disable-features=MediaRouter","--no-proxy-server"]});
  const errores = [];
  try {
    const pagina = await navegador.newPage({viewport:{width:1260,height:890},locale:"es-CO"});
    pagina.setDefaultTimeout(10000);
    pagina.on("pageerror", e => errores.push(e.message));
    await pagina.goto(TABLERO);
    await pagina.locator("details").first().waitFor();
    await pagina.locator("#pausa").click();
    await pagina.locator("#filtro").fill("leche");
    assert.equal(await pagina.locator("details").count(),1);
    await pagina.locator("summary").click();
    await pagina.getByText("pantalla", {exact:false}).first().waitFor();
    await pagina.locator("#filtro").clear();
    await pagina.screenshot({path:join(SALIDA,"tablero.png"),fullPage:true});
    await pagina.setViewportSize({width:380,height:810});
    assert(await pagina.evaluate(()=>document.body.scrollWidth <= innerWidth));
    await pagina.goto(PORTAL);
    assert(await pagina.evaluate(()=>window.isSecureContext && !!navigator.mediaDevices));
    await pagina.screenshot({path:join(SALIDA,"celular.png")});
    await pagina.fill("#t", "¿Qué hora es?");
    await pagina.click("#enviar");
    await pagina.locator(".el").first().waitFor();
    assert.match(await pagina.locator(".el").textContent(), /Respuesta de prueba/);
    assert(await pagina.evaluate(()=>document.body.scrollWidth <= innerWidth));
    await pagina.evaluate(() => {
      let resolver;
      window.suelto = false;
      navigator.mediaDevices.getUserMedia = () => new Promise(r => {resolver=r;});
      window.permiso = () => resolver({getTracks:()=>[{stop(){window.suelto=true;}}]});
    });
    await pagina.locator("#hablar").press("Space");
    await pagina.evaluate(()=>window.permiso());
    assert(await pagina.evaluate(()=>window.suelto));
    await pagina.setViewportSize({width:300,height:200});
    await pagina.goto(pathToFileURL(join(process.cwd(),"ui/orion/index.html")).href);
    for (const nombre of ["reposo","pensando","escuchando","hablando","buscando","carino","enojado"]) {
      await pagina.evaluate(estado => window.culebrita.recibir({estado}),nombre);
      assert.equal(await pagina.locator("#orion").getAttribute("data-estado"),nombre);
      if (nombre==="escuchando") await pagina.screenshot({path:join(SALIDA,"orion.png"),omitBackground:true});
    }
    await pagina.setViewportSize({width:1240,height:860});
    await pagina.goto(pathToFileURL(join(SALIDA,"demo.html")).href);
    const vista = pagina.frameLocator("iframe:visible");
    await vista.locator("summary").first().click();
    assert.equal(await vista.locator("summary").count(),5);
    await pagina.screenshot({path:join(SALIDA,"demo.png")});
    await pagina.getByText("Celular").click();
    await vista.locator("#t").fill("hola");
    await vista.locator("#enviar").click();
    await vista.locator(".el").waitFor();
    await pagina.getByText("Círculo").click();
    await vista.locator("#estado").waitFor();
    assert.deepEqual(errores,[]);
  } finally { await navegador.close(); }
})().catch(e=>{console.error(String(e).replaceAll(PORTAL,"[Tailscale]"));process.exitCode=1;});

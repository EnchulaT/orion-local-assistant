"""Planes de acciones (F08–F11, F14): una frase con varias peticiones se vuelve una lista de pasos con ID,
herramienta, argumentos, dependencias y estado, que se valida ANTES de ejecutar nada.

Ejemplo de regresión de la guía: «Abre Spotify y YouTube, luego dime la hora y averigua qué programas
están gastando más memoria» → cuatro pasos: abrir Spotify, abrir YouTube, la hora y un diagnóstico que se
conserva como encargo local (herramienta `encargar`). «luego/después» ordena los grupos entre sí; dentro de
un grupo los pasos son independientes.
"""
import re
from dataclasses import dataclass, field

from core.comprension import _IMPERATIVOS, plegar, tema_de

ESTADOS = ("pendiente", "en_curso", "hecho", "fallo", "bloqueado", "cancelado", "omitido")
MAX_PASOS = 8


@dataclass
class Paso:
    id: str
    herramienta: str
    args: dict
    texto: str                                   # lo que dijo el usuario para este paso
    depende_de: list = field(default_factory=list)
    estado: str = "pendiente"
    resultado: str = ""


class PlanInvalido(ValueError):
    pass


@dataclass
class Plan:
    pasos: list
    sin_resolver: list = field(default_factory=list)       # pedazos que no se supo convertir en acción
    omitidas: list = field(default_factory=list)           # cláusulas que se dejaron fuera (negadas, citadas)

    def por_id(self, ident):
        return next((p for p in self.pasos if p.id == ident), None)

    def orden(self):
        """Orden topológico estable; PlanInvalido si hay ciclos, dependencias inexistentes o ids repetidos."""
        ids = [p.id for p in self.pasos]
        if len(set(ids)) != len(ids):
            raise PlanInvalido("hay pasos con el mismo id")
        for p in self.pasos:
            for d in p.depende_de:
                if d not in ids:
                    raise PlanInvalido(f"{p.id} depende de {d}, que no existe")
        hechos, resto, salida = set(), list(self.pasos), []
        while resto:
            listos = [p for p in resto if all(d in hechos for d in p.depende_de)]
            if not listos:
                raise PlanInvalido("las dependencias forman un ciclo: " + ", ".join(p.id for p in resto))
            for p in listos:
                salida.append(p)
                hechos.add(p.id)
                resto.remove(p)
        return salida

    def validar(self):
        if not self.pasos:
            raise PlanInvalido("el plan no tiene pasos")
        if len(self.pasos) > MAX_PASOS:
            raise PlanInvalido(f"demasiados pasos ({len(self.pasos)} > {MAX_PASOS})")
        for p in self.pasos:
            if p.estado not in ESTADOS:
                raise PlanInvalido(f"{p.id}: estado desconocido {p.estado}")
            if not p.herramienta or not isinstance(p.args, dict):
                raise PlanInvalido(f"{p.id}: falta la herramienta o los argumentos")
        self.orden()
        return self


_GRUPOS = re.compile(r"\s*(?:,\s*)?(?:\by\s+(?:luego|despues|después)\b|\bluego\b|\bdespu[eé]s\b|;)\s*,?\s*", re.IGNORECASE)
_Y = re.compile(r"\s*(?:,\s*y\s+|,\s*pero\s+|\s+pero\s+|,\s*|\s+y\s+|\s+e\s+)", re.IGNORECASE)
_VERBO = re.compile(rf"^(?:{_IMPERATIVOS}|dime|averigua|revisa|mira|busca|investiga|cuentame|explicame)\w*\b")
_DIAGNOSTICO = re.compile(r"^(?:averigua|revisa|mira|investiga|checa|verifica|analiza|diagnostica)\b")


def _tema_local(texto):
    return tema_de(texto) == "recursos" or bool(re.search(r"\b(?:programas|procesos|aplicaciones)\b.*\b(?:memoria|ram|cpu|disco)\b|"
                                                         r"\b(?:memoria|ram|cpu|disco)\b.*\b(?:programas|procesos)\b", plegar(texto)))


def _resolver_por_defecto(clausula):
    import tools
    r = tools.match_shortcut(clausula)
    return (r[0], r[1]) if r else None


def _clausulas(grupo):
    """«Abre Spotify y YouTube» → [«Abre Spotify», «Abre YouTube»]: el pedazo sin verbo hereda el del anterior."""
    trozos = [t.strip() for t in _Y.split(grupo) if t.strip()]
    salida, verbo = [], ""
    for t in trozos:
        m = re.match(r"^((?:\w+))\s", t + " ")
        primero = plegar(m.group(1)) if m else ""
        if _VERBO.match(plegar(t)):
            verbo = t.split()[0] if len(t.split()) > 1 else ""
            salida.append(t)
        elif verbo and not re.match(r"^(?:no|nunca)\b", plegar(t)):
            salida.append(f"{verbo} {t}")
        else:
            salida.append(t)
    return salida


def planear(texto, resolver=None, permitir=None):
    """Convierte una frase en un `Plan` validado. Cada pedazo se resuelve con `resolver(clausula) → (herramienta,
    args) | None` (por defecto, los atajos del registro). Un diagnóstico del equipo se conserva como encargo
    local; lo que no se entiende queda en `sin_resolver` (se pregunta, no se inventa)."""
    resolver = resolver or _resolver_por_defecto
    pasos, sin, previos, n = [], [], [], 0
    omitidas = []
    for grupo in _GRUPOS.split(texto.strip(" .¿?¡!")):
        if not grupo.strip():
            continue
        este = []
        for clausula in _clausulas(grupo):
            if permitir is not None and not permitir(clausula):     # F05: negada, citada o charla: no es un paso
                omitidas.append(clausula)
                continue
            n += 1
            ident = f"p{n}"
            plano = plegar(clausula)
            if _DIAGNOSTICO.match(re.sub(r"^(?:oye|orion)\s+", "", plano)) and _tema_local(clausula):
                accion = ("encargar", {"tarea": clausula})
            else:
                accion = resolver(clausula)
            if accion is None:
                sin.append(clausula)
                n -= 1
                continue
            pasos.append(Paso(ident, accion[0], dict(accion[1]), clausula, depende_de=list(previos)))
            este.append(ident)
        if este:
            previos = este
    plan = Plan(pasos, sin).validar() if pasos else Plan([], sin)
    plan.omitidas = omitidas
    return plan


# ---- F09: ejecutar los pasos en orden, verificando antes de continuar ----------------------------------------------------
_FALLOS = ("INVALID_ACTION", "SEARCH_ERROR", "SEARCH_EMPTY")


def _exito_por_defecto(paso, resultado):
    """Un resultado cuenta como bueno salvo los códigos de error del protocolo de tools."""
    return not (resultado is None or (isinstance(resultado, str) and (resultado in _FALLOS or not resultado.strip())))


@dataclass
class Informe:
    pasos: dict                                  # id → estado final
    ejecutados: list                             # ids en el orden en que se ejecutaron de verdad
    motivos: dict = field(default_factory=dict)  # id → por qué falló o se bloqueó

    @property
    def completo(self):
        return all(e == "hecho" for e in self.pasos.values())


def ejecutar_plan(plan, ejecutar, esquemas, nombre_canonico=lambda n: (n or "").lower().strip(), autorizaciones=None,
                  verificar=_exito_por_defecto, cancelado=lambda: False, ya_hechos=None):
    """Ejecuta `plan` paso a paso. Antes de cada paso REVALIDA herramienta, argumentos y permiso (los permisos
    caducan mientras el plan corre); un paso solo corre si todas sus dependencias quedaron «hecho» y fueron
    verificadas con `verificar(paso, resultado)`. Tras un fallo, los dependientes quedan «bloqueado» y no se
    ejecutan; los independientes siguen. `cancelado()` se consulta entre pasos. `ya_hechos` (ids) no se repiten."""
    from core.validacion import ejecutar_validado
    plan.validar()
    ejecutados, motivos = [], {}
    ya = set(ya_hechos or ())
    for paso in plan.orden():
        if paso.id in ya or paso.estado in ("hecho", "cancelado", "omitido"):
            continue
        if cancelado():
            paso.estado = "cancelado"
            continue
        malos = [d for d in paso.depende_de if plan.por_id(d).estado != "hecho"]
        if malos:
            paso.estado = "bloqueado"
            motivos[paso.id] = "depende de " + ", ".join(malos) + " que no terminó bien"
            continue
        paso.estado = "en_curso"
        try:
            v, resultado = ejecutar_validado(paso.herramienta, paso.args, esquemas, ejecutar, nombre_canonico, autorizaciones)
        except Exception as exc:                                  # un handler roto no tumba el plan
            paso.estado, motivos[paso.id] = "fallo", f"{type(exc).__name__}"
            ejecutados.append(paso.id)
            continue
        if not v.ok:
            paso.estado, motivos[paso.id] = "fallo", f"{v.motivo}: {v.detalle}"
            continue
        ejecutados.append(paso.id)
        paso.resultado = resultado if isinstance(resultado, str) else str(resultado)
        if verificar(paso, resultado):
            paso.estado = "hecho"
        else:
            paso.estado, motivos[paso.id] = "fallo", "el resultado no pasó la verificación"
    for paso in plan.pasos:                                       # lo que no se alcanzó
        if paso.estado == "en_curso":
            paso.estado = "fallo"
    return Informe({p.id: p.estado for p in plan.pasos}, ejecutados, motivos)


# ---- F10: órdenes parcialmente resueltas ------------------------------------------------------------------------------
@dataclass
class Resumen:
    hechos: list                  # pasos cuyo efecto se observó (o no es observable y el informe dice «hecho»)
    faltaron: list                # [(paso, motivo)] fallo, bloqueado o cancelado
    discrepancias: list           # pasos que el informe da por hechos pero cuyo efecto NO se observó
    texto: str = ""

    @property
    def parcial(self):
        return bool(self.faltaron or self.discrepancias) and bool(self.hechos)


_ACCION_HABLADA = {"abrir_spotify": "abrir Spotify", "open_youtube": "abrir YouTube", "get_time": "decir la hora",
                   "encargar": "el diagnóstico", "abrir_app": "abrir la aplicación"}


def _nombre(paso):
    return _ACCION_HABLADA.get(paso.herramienta) or paso.texto.strip().rstrip(".").lower()


def resumir(plan, informe, observar=None):
    """Resumen honesto de lo que pasó. `observar(paso) → True | False | None` mira el EFECTO real (ventana
    abierta, archivo creado…); None = no se puede observar. Lo que el informe da por hecho pero no se observó
    es una discrepancia y NO se cuenta como hecho: no se miente diciendo «listo»."""
    hechos, faltaron, discrepancias = [], [], []
    for p in plan.pasos:
        estado = informe.pasos.get(p.id, p.estado)
        if estado == "hecho":
            visto = observar(p) if observar else None
            if visto is False:
                discrepancias.append(p)
            else:
                hechos.append(p)
        else:
            faltaron.append((p, informe.motivos.get(p.id) or estado))
    total = len(plan.pasos)
    if len(hechos) == total:
        texto = "Listo, hice todo lo que pediste."
    elif not hechos and not discrepancias:
        texto = "No pude hacer nada de lo que pediste."
    else:
        texto = f"Hice {len(hechos)} de {total}."
        if hechos:
            texto += " Hice: " + ", ".join(_nombre(p) for p in hechos) + "."
        falta = [_nombre(p) for p, _ in faltaron] + [_nombre(p) + " (no vi que se completara)" for p in discrepancias]
        texto += " Faltó: " + ", ".join(falta) + "."
    return Resumen(hechos, faltaron, discrepancias, texto)


# ---- F11: cancelar y corregir un plan en marcha ----------------------------------------------------------------------------
import json as _json


def _huella(paso):
    return (paso.herramienta, _json.dumps(paso.args, sort_keys=True, ensure_ascii=False))


class EjecucionPlan:
    """Un plan que avanza un paso a la vez, para poder cancelarlo o corregirlo ENTRE pasos. Lleva un libro de
    efectos: lo que ya se hizo (herramienta + argumentos) no se vuelve a hacer aunque el plan corregido lo
    repita."""
    def __init__(self, plan, ejecutar, esquemas, nombre_canonico=lambda n: (n or "").lower().strip(),
                 autorizaciones=None, verificar=_exito_por_defecto):
        self.plan = plan.validar()
        self._args = (ejecutar, esquemas, nombre_canonico, autorizaciones, verificar)
        self.efectos = {}                          # huella → veces que se ejecutó
        self._cancelado = False

    def _pendientes(self):
        return [p for p in self.plan.orden() if p.estado == "pendiente"]

    @property
    def terminado(self):
        return not self._pendientes()

    def siguiente(self):
        """Ejecuta el próximo paso listo (o bloquea a los que ya no pueden correr). → el Paso ejecutado o None."""
        if self._cancelado:
            return None
        ejecutar, esquemas, canon, aut, verificar = self._args
        for paso in self._pendientes():
            if _huella(paso) in self.efectos:                         # ya se hizo antes: no se repite
                paso.estado, paso.resultado = "omitido", "ya estaba hecho"
                continue
            if any(self.plan.por_id(d).estado not in ("hecho", "omitido") for d in paso.depende_de):
                if any(self.plan.por_id(d).estado in ("fallo", "bloqueado", "cancelado") for d in paso.depende_de):
                    paso.estado = "bloqueado"
                continue
            suelto = Paso(paso.id, paso.herramienta, paso.args, paso.texto)         # sus dependencias ya se comprobaron
            informe = ejecutar_plan(Plan([suelto]), self._contar(ejecutar), esquemas, canon, aut, verificar)
            paso.estado, paso.resultado = suelto.estado, suelto.resultado
            return paso if informe.ejecutados or paso.estado != "pendiente" else None
        return None

    def _contar(self, ejecutar):
        def con_libro(nombre, args):
            paso_huella = (nombre, _json.dumps(args, sort_keys=True, ensure_ascii=False))
            self.efectos[paso_huella] = self.efectos.get(paso_huella, 0) + 1
            return ejecutar(nombre, args)
        return con_libro

    def cancelar(self):
        """Los pasos que no han corrido pasan a «cancelado»; lo ya hecho se conserva."""
        self._cancelado = True
        for p in self.plan.pasos:
            if p.estado in ("pendiente", "bloqueado"):
                p.estado = "cancelado"

    def corregir(self, nuevos):
        """Reemplaza los pasos PENDIENTES por los de `nuevos` (un Plan). Los hechos se conservan y los pasos
        nuevos idénticos a algo ya hecho se omiten. Los ids nuevos continúan la numeración."""
        if self._cancelado:
            raise PlanInvalido("el plan fue cancelado")
        conservados = [p for p in self.plan.pasos if p.estado != "pendiente"]
        hechos_ids = {p.id for p in conservados if p.estado in ("hecho", "omitido")}
        usados = {p.id for p in conservados}
        renombre, siguiente = {}, 1
        for p in nuevos.pasos:
            while f"c{siguiente}" in usados:
                siguiente += 1
            renombre[p.id] = f"c{siguiente}"
            usados.add(renombre[p.id])
        agregados = []
        for p in nuevos.pasos:
            agregados.append(Paso(renombre[p.id], p.herramienta, dict(p.args), p.texto,
                                  depende_de=[renombre.get(d, d) for d in p.depende_de if d in renombre] + sorted(hechos_ids & set(p.depende_de)),
                                  estado="pendiente"))
        self.plan = Plan(conservados + agregados, self.plan.sin_resolver).validar()
        return self.plan

    def correr(self):
        while self.siguiente() is not None:
            pass
        return {p.id: p.estado for p in self.plan.pasos}

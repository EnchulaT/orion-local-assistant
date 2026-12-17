"""J07: contrato común de proveedores (LLM, búsqueda, STT…), locales y remotos.

- Un proveedor declara `capacidad`, `nombre`, `local` y sabe `disponible()` e `invocar(**datos)`.
- El LOCAL va siempre primero. Un proveedor remoto solo participa si el usuario lo permitió de forma explícita
  (`remotos_permitidos=True`) y, en ese caso, se le consulta únicamente cuando ningún local está disponible o
  todos fallaron. Con remotos no permitidos ni siquiera se llama a su `disponible()` (que podría tocar la red):
  cero conexiones externas.
- `Resultado` dice quién respondió, si salió de la máquina y qué se intentó antes, para que la bitácora y el
  tablero puedan mostrarlo.
"""
from dataclasses import dataclass, field


class SinProveedor(RuntimeError):
    pass


@dataclass
class Resultado:
    valor: object
    proveedor: str
    local: bool
    intentos: list = field(default_factory=list)     # [(nombre, "no disponible" | "falló: Tipo" | "ok")]

    @property
    def salio_de_la_maquina(self):
        return not self.local


class Proveedor:
    capacidad = ""
    nombre = ""
    local = True

    def disponible(self):
        return True

    def invocar(self, **datos):
        raise NotImplementedError


class Funcion(Proveedor):
    """Envuelve funciones sueltas como proveedor (para registrar lo que ya existe sin reescribirlo)."""
    def __init__(self, capacidad, nombre, invocar, local=True, disponible=lambda: True):
        self.capacidad, self.nombre, self.local = capacidad, nombre, local
        self._invocar, self._disponible = invocar, disponible

    def disponible(self):
        return bool(self._disponible())

    def invocar(self, **datos):
        return self._invocar(**datos)


class Registro:
    def __init__(self, remotos_permitidos=False):
        self.remotos_permitidos = remotos_permitidos
        self._proveedores = []

    def registrar(self, proveedor):
        self._proveedores = [p for p in self._proveedores if (p.capacidad, p.nombre) != (proveedor.capacidad, proveedor.nombre)]
        self._proveedores.append(proveedor)
        return proveedor

    def candidatos(self, capacidad):
        """Locales primero (en el orden de registro), luego remotos si están permitidos."""
        mios = [p for p in self._proveedores if p.capacidad == capacidad]
        locales = [p for p in mios if p.local]
        remotos = [p for p in mios if not p.local] if self.remotos_permitidos else []
        return locales + remotos

    def invocar(self, capacidad, **datos):
        intentos = []
        for p in self.candidatos(capacidad):
            try:
                if not p.disponible():
                    intentos.append((p.nombre, "no disponible"))
                    continue
                valor = p.invocar(**datos)
            except Exception as exc:
                intentos.append((p.nombre, f"falló: {type(exc).__name__}"))
                continue
            intentos.append((p.nombre, "ok"))
            return Resultado(valor, p.nombre, p.local, intentos)
        detalle = "; ".join(f"{n}: {e}" for n, e in intentos) or "ninguno registrado o permitido"
        raise SinProveedor(f"sin proveedor para {capacidad} ({detalle})")

"""Comprobaciones puras sobre los modelos instalados en Ollama."""


def modelo_instalado(nombre, instalados):
    """True si `nombre` está entre `instalados` (sin tag equivale a `:latest`)."""
    def _con_tag(n):
        return n if ":" in n else f"{n}:latest"
    return _con_tag(nombre) in {_con_tag(i) for i in instalados}


def es_modelo_ausente(error):
    """True si el error de Ollama dice que el modelo no está instalado."""
    texto = str(error).lower()
    return "model" in texto and "not found" in texto


def aviso_modelo_ausente(nombre):
    return (f"No tengo instalado el modelo para ver. Pídele a tu humano que instale {nombre}.")

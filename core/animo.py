"""Ánimo de la culebrita según lo que dice la usuaria: «enojado» con groserías, «carino» con cumplidos.

Puro (regex sobre el texto sin tildes ni mayúsculas): lo usa ui/vista_culebrita.py, que pone ese
estado mientras el asistente piensa y responde en ese turno.
"""
import re

from core.alucinaciones import normalizar

# «marica» no está: en Colombia se usa de muletilla entre amigos.
_GROSERIAS = re.compile(r"\b(?:" + "|".join([
    r"idiota", r"estupid[oa]s?", r"imbecil(?:es)?", r"pendej[oa]s?", r"tarad[oa]s?", r"(?:que|eres|tan) brut[oa]",
    r"inutil(?:es)?", r"(?:hijue|jue|hijo de )puta", r"hp", r"gonorrea", r"malparid[oa]s?", r"mierda",
    r"maldit[oa]s?", r"carajo", r"puta", r"put[oa]", r"cabron(?:a)?", r"pirob[oa]", r"guevon(?:a)?",
    r"huevon(?:a)?", r"callate", r"cierra (?:el )?pico", r"te odio", r"no sirves(?: para nada)?",
    r"eres (?:un|una) (?:asco|basura|porqueria)",
]) + r")\b")

_LINDA = r"(?:lind[oa]|bonit[oa]|hermos[oa]|precios[oa]|divin[oa]|tiern[oa]|ternura)"
_CUMPLIDOS = re.compile("|".join([
    r"\b(?:gracias|te quiero|te amo|te adoro|me encantas|bien hecho|buen trabajo|te luciste)\b",
    r"^(?:muy bien|excelente|perfecto|genial)\b",          # «muy bien» suelto; «estoy muy bien» no
    r"\b(?:eres|estas) (?:muy |tan |la |el |lo |un |una )?(?:" + _LINDA +
    r"|genial|inteligente|maxim[oa]|mejor|crack|amor|bacan[oa]?|chever[eo])\b",
    r"\bque " + _LINDA + r"(?: eres| estas)?$",              # «qué linda»; «qué bonito día» no
]))


def animo_de(texto):
    """«enojado», «carino» o None. Si hay de los dos, gana el enojo («gracias, idiota»)."""
    plano = normalizar(texto or "")
    if _GROSERIAS.search(plano):
        return "enojado"
    if _CUMPLIDOS.search(plano):
        return "carino"
    return None

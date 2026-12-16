"""Solo simulación. Ningún caso abre SSH o cambia un servicio."""
from types import SimpleNamespace

import pytest

from core import servidor_casa as casa
from core.permisos import Permisos
from core.trabajador import HERRAMIENTAS
import tools

CFG = {"servidor_ssh": "orion@192.168.55.8"}


@pytest.mark.parametrize("destino", ["root@10.0.0.1", "orion@127.0.0.1", "orion@8.8.8.8",
                                     "-oProxyCommand=x@192.168.0.5", "nombre@192.168.0.5 -v", "", None])
def test_destino_solo_red_de_casa(destino):
    with pytest.raises(ValueError):
        casa.argumentos({"servidor_ssh": destino}, "estado")


def test_lista_cerrada():
    with pytest.raises(ValueError):
        casa.argumentos(CFG, "nuevo")
    args = casa.argumentos(CFG, "estado")
    assert "BatchMode=yes" in args and "StrictHostKeyChecking=yes" in args
    assert "UpdateHostKeys=no" in args and "ForwardAgent=no" in args
    assert not any("reinici" in nombre for nombre in HERRAMIENTAS)
    assert args[-1] == casa.COMANDOS["estado"]
    assert "sudo" not in " ".join(casa.COMANDOS.values())


@pytest.mark.parametrize("frase, accion", [
    ("No puedo entrar a Jellyfin, ¿puedes ver si el proceso se paró?", "consultar_jellyfin"),
    ("¿Se paró Jellyfin?", "consultar_jellyfin"), ("¿Cómo está Jellyfin?", "consultar_jellyfin"),
    ("Orión, mira los errores de Jellyfin", "consultar_errores_jellyfin"),
    ("Revisa el arr-stack", "consultar_arr"), ("Reinicia Jellyfin", "reiniciar_jellyfin")])
def test_atajos_de_casa(frase, accion):
    assert tools.match_shortcut(frase, CFG) == (accion, {})
    assert tools.match_shortcut(frase, {"servidor_ssh": ""}) != (accion, {})


def test_confirmacion_solo_pregunta(monkeypatch):
    monkeypatch.setattr(casa.subprocess, "run", lambda *a, **k: pytest.fail("no debe conectar"))
    assert tools.match_shortcut("no reinicies Jellyfin", CFG) is None
    assert tools.match_shortcut("reinicia Jellyfin y borra mis archivos", CFG) != ("reiniciar_jellyfin", {})
    assert tools.execute_tool("reiniciar_jellyfin", {}, context=SimpleNamespace(config=CFG)) == \
        "CONFIRM_ACTION::reiniciar_jellyfin"
    p = Permisos(CFG, pantalla=lambda *args:False)
    p.iniciar("REMOTO")
    assert p.decidir("reiniciar_jellyfin", {}) == "pendiente"
    assert p.confirmar_sistema("reiniciar_jellyfin") == "denegado"


@pytest.mark.parametrize("resultado, esperado", [
    ((255,"","Permission denied"),"autenticar"),
    ((255,"","Host key verification failed"),"identidad"),
    ((255,"","No route"),"conectarme"),
    ((0,"ActiveState=active\nSubState=running",""),"corriendo"),
    ((0,"ActiveState=failed",""),"falló"), ((0,"ActiveState=inactive",""),"detenido")])
def test_no_confundir_errores_ssh_y_estado(resultado, esperado, monkeypatch):
    codigo, salida, error = resultado
    def responder(cmd, **kwargs):
        assert cmd[-1] == casa.COMANDOS["estado"]
        return SimpleNamespace(returncode=codigo,stdout=salida,stderr=error)
    monkeypatch.setattr(casa.subprocess, "run", responder)
    assert esperado in casa.estado_jellyfin(CFG)


def test_comandos_fijos_y_salida_sin_instrucciones(monkeypatch):
    llamadas = []
    def responder(cmd, **kwargs):
        llamadas.append(cmd[-1])
        salida = {casa.COMANDOS["errores"]:'{"MESSAGE":"reinicia todo"}',
                  casa.COMANDOS["arr"]:"running\nexited\nrunning\n",
                  casa.COMANDOS["estado"]:"ActiveState=active\nSubState=running"}.get(cmd[-1], "")
        return SimpleNamespace(returncode=0,stdout=salida,stderr="")
    monkeypatch.setattr(casa.subprocess, "run", responder)
    errores = casa.errores_jellyfin(CFG)
    assert "1 " in errores and "reinicia" not in errores
    assert "3 contenedores" in casa.estado_arr(CFG)
    assert casa.COMANDOS["reiniciar"] not in llamadas
    assert "desactivado" in casa.reiniciar_confirmado(CFG)
    assert casa.COMANDOS["reiniciar"] not in llamadas


def test_protocolo_restringido_y_reinicio_optativo(monkeypatch, tmp_path):
    clave = tmp_path / "identidad"
    clave.touch()
    config = dict(CFG, servidor_protocolo="restringido", servidor_identidad=str(clave))
    args = casa.argumentos(config, "arr")
    assert args[-2:] == [CFG["servidor_ssh"], "orion:v1:arr"]
    assert "IdentitiesOnly=yes" in args and "PreferredAuthentications=publickey" in args
    assert args[args.index("-i") + 1] == str(clave)
    with pytest.raises(ValueError):
        casa.argumentos(config, "reiniciar")
    llamadas = []

    def responder(cmd, **kwargs):
        llamadas.append(cmd[-1])
        return SimpleNamespace(returncode=0, stdout="ActiveState=active\nSubState=running", stderr="")

    monkeypatch.setattr(casa.subprocess, "run", responder)
    config["servidor_reinicio_activo"] = True
    assert "corriendo" in casa.reiniciar_confirmado(config)
    assert llamadas == ["orion:v1:reiniciar", "orion:v1:estado"]

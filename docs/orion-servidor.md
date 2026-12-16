# Conectar Orión al servidor de casa

La prueba interactiva con `usuario@192.168.1.10` encontró Jellyfin activo en systemd. El estado de Docker quedó pendiente. Las consultas automáticas usan SSH sin pedir contraseña. La cuenta dedicada y su clave se crean una sola vez.

## En el portátil

Usá un archivo nuevo para la clave. Elegí una frase de paso y cargala en el agente SSH de tu sesión. Orión hereda el agente SSH al arrancar desde esa terminal.

```bash
mkdir -p ~/.ssh
test ! -e ~/.ssh/orion_casa && test ! -e ~/.ssh/orion_casa.pub &&
  ssh-keygen -t ed25519 -f ~/.ssh/orion_casa -C orion-casa
ssh-add ~/.ssh/orion_casa
cat ~/.ssh/orion_casa.pub
```

Si `ssh-add` indica que falta un agente, ejecutá `eval "$(ssh-agent -s)"` en esa misma terminal y repetí `ssh-add`. Solo se copia al servidor la clave pública que termina en `.pub`. [OpenSSH ssh-keygen](https://man.openbsd.org/ssh-keygen.1)

## En el servidor

Estos pasos requieren una sesión administrativa y los scripts revisados [orion-ssh](../scripts/servidor/orion-ssh) y [orion-servicio](../scripts/servidor/orion-servicio) copiados a un directorio temporal del servidor. Ejecutalos desde ese directorio. Si tu distribución ubica sudo, Docker o systemctl fuera de `/usr/bin`, ajustá sus rutas absolutas antes de instalarlos.

```bash
sudo useradd --create-home --shell /bin/sh orion
sudo install -d -o root -g root -m 0755 /usr/local/libexec
sudo install -o root -g root -m 0755 orion-ssh /usr/local/libexec/orion-ssh
sudo install -o root -g root -m 0755 orion-servicio /usr/local/libexec/orion-servicio
sudo install -d -o orion -g orion -m 0700 /home/orion/.ssh
sudo -u orion chmod go-w /home/orion
sudoedit /home/orion/.ssh/authorized_keys
```

En `authorized_keys`, agregá una sola línea con el contenido completo de la clave pública después del prefijo. El comando forzado del servidor solo reconoce las operaciones de Orión. [OpenSSH, formato de authorized_keys](https://man.openbsd.org/sshd.8)

```text
restrict,command="/usr/local/libexec/orion-ssh" ssh-ed25519 AAAA... orion-casa
```

```bash
sudo chown orion:orion /home/orion/.ssh/authorized_keys
sudo chmod 0600 /home/orion/.ssh/authorized_keys
sudo visudo -f /etc/sudoers.d/orion
```

Para habilitar únicamente los recuentos de errores y el estado de Docker, agregá estas dos reglas a ese archivo. La cuenta `orion` debe quedar fuera del grupo `docker`, cuyo acceso al daemon equivale a privilegios de administrador. Si tu proyecto Compose usa otro nombre, ajustá la etiqueta fija en el script antes de instalarlo. [Acceso al daemon de Docker](https://docs.docker.com/engine/install/linux-postinstall/) · [Etiquetas de Docker Compose](https://docs.docker.com/reference/compose-file/services/)

```sudoers
orion ALL=(root) NOPASSWD: /usr/local/libexec/orion-servicio errores
orion ALL=(root) NOPASSWD: /usr/local/libexec/orion-servicio arr
```

## Probar desde el portátil

```bash
ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o IdentitiesOnly=yes \
  -i ~/.ssh/orion_casa orion@192.168.1.10 orion:v1:estado
```

Esperá una salida de systemd con `LoadState`, `ActiveState` y `SubState`. Si la identidad del servidor cambió o falta, cotejá la huella de su clave de host desde una sesión confiable antes de actualizar `known_hosts`. Para un alias de uso manual, podés agregar este bloque a `~/.ssh/config`. Orión usa la IP privada y el archivo de identidad de su propia configuración. [Opciones del cliente OpenSSH](https://man.openbsd.org/ssh_config.5)

```sshconfig
Host orion-casa
    HostName 192.168.1.10
    User orion
    IdentityFile ~/.ssh/orion_casa
    IdentitiesOnly yes
    StrictHostKeyChecking yes
```

Agregá estas entradas al objeto existente de `config.local.json`, conservando tus otras preferencias. Podés usar la IPv4 del servidor en Tailscale después de verificar su clave de host para esa dirección.

```json
{
  "servidor_ssh": "orion@192.168.1.10",
  "servidor_protocolo": "restringido",
  "servidor_identidad": "~/.ssh/orion_casa",
  "servidor_reinicio_activo": false
}
```

Desde el repositorio, ejecutá `venv/bin/python scripts/comprobar_casa.py`. En el asistente podés decir «revisa si Jellyfin está corriendo» y «revisa el arr-stack».

## Reinicio opcional

Si decidís habilitarlo, agregá la regla `orion ALL=(root) NOPASSWD: /usr/local/libexec/orion-servicio reiniciar` con `visudo` y cambiá `servidor_reinicio_activo` a `true`. En la app, cada reinicio exige confirmación en la pantalla del portátil y la consulta siguiente informa el estado según systemd.

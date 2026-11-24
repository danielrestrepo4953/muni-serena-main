---
title: Despliegue
tags:
  - sgr
  - despliegue
  - ops
type: documento
---

# Despliegue (EC2)

> Esta nota conserva pasos de una instancia anterior. Para crear una instancia
> nueva con Amazon Linux 2023, sigue la
> [guía vigente de despliegue EC2](../docs/Guia-Despliegue-EC2-Amazon-Linux-2023.md);
> no reutilices el hostname, usuario SSH ni los detalles de infraestructura de
> esta nota.

- Servidor: `<usuario_ssh>@<host_produccion>:/var/www/muni-serena`.
- Servicio systemd `sgr.service` (gunicorn `127.0.0.1:8000`), Apache sirve estáticos.
- MySQL `sgr_laserena`; Gmail SMTP `<correo_smtp_institucional>`.

## Flujo
1. Backup: `mysqldump` + `git rev-parse HEAD`.
2. `git pull origin main`.
3. Antes de migrar una versión que incluya `correspondenciaApp.0004` o `0005`, ejecutar
   `python manage.py limpiar_cartas_legacy` para revisar la vista previa. Estas migraciones
   requieren eliminar las filas históricas de Carta: solo tras verificar el respaldo y
   autorizar la limpieza, ejecutar `python manage.py limpiar_cartas_legacy --apply`.
4. `manage.py check` y `manage.py migrate`.
5. `manage.py collectstatic --noinput`.
6. `systemctl restart sgr.service` y verificar HTTP 200.

La limpieza histórica elimina las filas Carta, pero conserva los compromisos de Agenda y
los archivos adjuntos almacenados. No ejecutar `--apply` sin revisar antes la vista previa
y confirmar un respaldo restaurable.

## Repositorio
GitHub SSH: `git@github.com:100100110100111001101100001/muni-serena.git` (rama `main`).

## ¿Por qué un cambio de CSS/iconos no se ve en la IP?
- El sitio se ve **por la IP** (`<host_produccion>`) es **producción en EC2**, no tu máquina local.
- En producción los estáticos los sirve **Apache desde `staticfiles/`**, no desde `static/`. Un cambio en `static/` (CSS, JS, imágenes) **no aparece** hasta correr `collectstatic`.
- Además, la instancia debe traer primero el código nuevo (`git pull`).
- Secuencia mínima para cambios de estáticos:
  ```bash
  cd /var/www/muni-serena
  git pull origin main
  source venv/bin/activate
  python manage.py collectstatic --noinput
  sudo systemctl restart sgr.service
  ```
- En el navegador hay que forzar recarga (**Ctrl + F5**): el CSS se cachea.

## Acceso desde Windows (Remii)
- La llave PEM (`<llave_privada>.pem`) **está** en la PC Windows (Remii), en `<ruta_llave_privada>`; también existe en la máquina Linux de weedw.
- Por eso desde Windows ya se puede **commitear/pushear** y también **desplegar a EC2** por SSH.
- Requisito en Windows: copiar la llave a `~/.ssh/` y restringir permisos (`icacls`), porque OpenSSH rechaza llaves accesibles por otros usuarios.
  ```bat
  copy "<ruta_llave_privada>" "%USERPROFILE%\.ssh\<llave_privada>.pem"
  icacls "%USERPROFILE%\.ssh\<llave_privada>.pem" /inheritance:r /grant:r "%USERNAME%:R"
  ssh -i "%USERPROFILE%\.ssh\<llave_privada>.pem" <usuario_ssh>@<host_produccion>
  ```
- Usuario SSH documentado: `<usuario_ssh>` (Amazon Linux 2023); si falla, probar `ubuntu`.

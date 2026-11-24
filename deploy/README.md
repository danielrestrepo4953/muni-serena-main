# Despliegue seguro de SGR La Serena

Estos archivos son plantillas. No se aplican solos y no contienen secretos.
Para una instalación nueva en Amazon Linux 2023, sigue primero la
[guía completa de EC2](../docs/Guia-Despliegue-EC2-Amazon-Linux-2023.md).
phpMyAdmin queda únicamente en loopback y se accede por túnel SSH; no publiques
su ruta ni el puerto 8081.

## 1. Apache: HTTPS obligatorio, HSTS, TRACE y phpMyAdmin

1. Copia `apache-sgr-security.conf.example` a `/etc/httpd/conf.d/sgr-security.conf`
   y ajusta dominio/IP.
2. En el vhost 443 (`sgr-ssl.conf`) agrega:
   - `RequestHeader set X-Forwarded-Proto "https"`
   - `ProxyPreserveHost On`
   - `Header always set Strict-Transport-Security "max-age=31536000; includeSubDomains"`
   - `SSLProtocol -all +TLSv1.2 +TLSv1.3`
3. Restringe `/phpmyadmin` por IP o elimina su exposición pública.
4. Valida y recarga:

```bash
sudo apachectl configtest
sudo systemctl reload httpd
```

5. Verifica desde fuera:

```bash
curl -sSI http://<host_produccion>/login/ | grep -iE 'HTTP/|location'
curl -sSI https://<host_produccion>/login/ | grep -iE 'strict-transport|set-cookie'
```

## 2. Django: configuración de producción

En `/var/www/muni-serena/.env`:

```env
DEV_MODE=False
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=<host_produccion>
DJANGO_CSRF_TRUSTED_ORIGINS=https://<host_produccion>
TRUST_PROXY_SSL_HEADER=True
ENABLE_DJANGO_ADMIN=False
ADMIN_ALLOWED_IPS=127.0.0.1,::1
```

Con `DEV_MODE=False` (o `DJANGO_DEBUG=False`) el código fuerza:

- `SESSION_COOKIE_SECURE=True`
- `CSRF_COOKIE_SECURE=True`
- `SECURE_SSL_REDIRECT=True`
- `SECURE_HSTS_SECONDS >= 31536000`
- `SECURE_HSTS_INCLUDE_SUBDOMAINS=True`
- `SECURE_PROXY_SSL_HEADER` para Apache

Después de desplegar:

```bash
cd /var/www/muni-serena
source venv/bin/activate
python manage.py check --deploy
python manage.py migrate
python manage.py collectstatic --noinput
sudo systemctl restart sgr.service
```

## 3. Backups automáticos

1. Copia `scripts/backup_sgr.sh` al servidor y hazlo ejecutable:

```bash
chmod 700 /var/www/muni-serena/scripts/backup_sgr.sh
sudo mkdir -p /var/backups/sgr && sudo chown <usuario_ssh>:<grupo_app> /var/backups/sgr
```

2. Crea una clave de cifrado de backups (fuera del repo, permisos 600):

```bash
sudo openssl rand -base64 48 | sudo tee /etc/sgr-backup.key >/dev/null
sudo chmod 600 /etc/sgr-backup.key
```

3. Crea `/etc/sgr-backup.env` (permisos 600) con las variables necesarias.
4. Instala el servicio y el timer:

```bash
sudo cp deploy/systemd/sgr-backup.service /etc/systemd/system/
sudo cp deploy/systemd/sgr-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now sgr-backup.timer
sudo systemctl start sgr-backup.service
```

5. Prueba una restauración en una base de pruebas antes de confiar en el respaldo.

## 4. Reglas de seguridad que no se deben revertir

- No servir HTTP sin redirección.
- No desactivar `Secure`/HSTS en producción.
- No volver a exponer `/admin/` ni `/phpmyadmin/` a Internet.
- No usar `@csrf_exempt` sin validar JSON y Origin.
- No versionar `.env`, claves, respaldos ni `media/`.

## 5. Hardening del servidor (checklist)

Aplicar y verificar en cada despliegue:

- **SSH:** solo clave pública, sin root, `AllowUsers` acotado, `MaxAuthTries 3`, MACs/KEX fuertes. Usar `deploy/ssh-hardening.conf.example` y validar con `sshd -t` antes de recargar.
- **Firewall:** permitir solo 22/80/443. MySQL/MariaDB y Gunicorn deben escuchar en `127.0.0.1`, nunca en `0.0.0.0`.
- **SO:** actualizaciones automáticas (`dnf-automatic`/`unattended-upgrades`), SELinux en enforcing, `auditd`, reloj sincronizado y `fail2ban` para SSH.
- **Apache:** `TraceEnable off`, `ServerTokens Prod`, `ServerSignature Off`, sin listados de directorios, `/phpmyadmin` restringido, `ProxyAddHeaders Off` y `RequestHeader set X-Forwarded-For "expr=%{REMOTE_ADDR}"`.
- **Aplicación:** `DEV_MODE=False`, `DJANGO_DEBUG=False`, `ENABLE_DJANGO_ADMIN=False`, `TRUSTED_PROXY_IPS=127.0.0.1,::1`, `.env` con permisos 600, secretos en SSM/Secrets Manager y `media/` fuera del docroot público.
- **Systemd:** usar `deploy/systemd/sgr.service.example` como base (`NoNewPrivileges`, `ProtectSystem=strict`, `PrivateTmp`, `ReadWritePaths` acotado).
- **Backups:** cifrados, con retención definida y prueba de restauración documentada.
- **Monitoreo:** alarmas de CloudWatch para 5xx, fallos de login, CPU/disco y errores de Gunicorn; retención de logs ≥ 90 días.
- **Parcheo:** `pip-audit` y `bandit` en CI; revisión mensual de CVEs y renovación TLS automatizada.
- **Verificación:** `ss -lntp`, `sshd -T`, `apachectl -S`, `curl -sSI https://<host>/login/`, `python manage.py check --deploy`.

## 6. Migración de períodos (bloqueante)

La migración `configurarMetasApp.0008_periodo_delegaciones` **falla si hay más de un período activo por delegación**. Antes de desplegar `origin/main`, revisa:

```sql
SELECT delegacion_id, COUNT(*) AS activos
FROM configurarMetasApp_periodo
WHERE estado = 'Activo'
GROUP BY delegacion_id
HAVING COUNT(*) > 1;
```

Deja un solo período activo por delegación (cierra o reprograma los demás) y vuelve a ejecutar `python manage.py migrate`. En el entorno local actual hay cuatro períodos activos por delegación, por lo que el `migrate` local se detuvo; la suite de tests usa una base limpia y no se ve afectada.

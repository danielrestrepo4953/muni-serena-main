# Guía de despliegue en Amazon EC2 (Amazon Linux 2023)

Guía para una instalación nueva de SGR La Serena. Está basada en Django 5.2,
`requirements.txt`, `sgr_project/settings.py` y las plantillas de `deploy/`.

## 1. Arquitectura y supuestos

- Una EC2 Amazon Linux 2023 ejecuta Apache, Gunicorn, Django y MariaDB.
- Apache publica HTTPS y los archivos estáticos; Gunicorn escucha solo en
  `127.0.0.1:8000`.
- La base MariaDB escucha solo localmente. No se publica el puerto 3306.
- phpMyAdmin escucha solo en `127.0.0.1:8081`; se usa desde el computador del
  administrador mediante túnel SSH. No se abre ese puerto en el Security Group.
- Las evidencias permanecen en EBS (`media/`) y se respaldan cifradas en S3.
- El nombre HTTPS temporal será `<IP-ELASTICA>.sslip.io`. El certificado, Django
  y WebAuthn deben usar ese hostname, no la URL con la IP sola. `sslip.io` es
  un servicio DNS de terceros; para uso institucional estable, reemplázalo por
  un dominio propio.
- No se conocen aún la región ni el volumen exacto. Elige la misma región para
  EC2, S3 y SES; para usuarios en Chile, compara latencia y costo de `sa-east-1`
  y `us-east-1`.

Para una revisión académica con poca concurrencia, parte con una instancia
`t3.medium` x86_64 (2 vCPU, 4 GiB) y un volumen EBS gp3 cifrado de 30 GiB.
Dimensiona el disco según las evidencias que cargarás y revisa memoria, CPU,
espacio y créditos de CPU durante las pruebas. Tener muchos registros no
equivale a muchas solicitudes simultáneas; la carga de datos sintéticos de la
sección 10 permite probar el volumen por separado.

## 2. Crear los recursos de AWS

### 2.1 Crear la VPC y una subred pública

En la consola de AWS, selecciona primero la región donde crearás EC2 y S3.
Luego abre **VPC → Your VPCs → Create VPC** y elige **VPC and more**:

1. Nombre: `sgr-vpc`.
2. IPv4 CIDR: `10.0.0.0/16` (si no se superpone con otra red que debas conectar).
   No habilites IPv6 para esta instalación inicial.
3. Tenancy: `Default`.
4. Número de Availability Zones: `1`.
5. Número de public subnets: `1`; número de private subnets: `0`.
6. NAT gateways: `None`. La EC2 estará en la subred pública y usará una Elastic
   IP; no hace falta un NAT Gateway para salir a Internet.
7. VPC endpoints: `None` por ahora.
8. Asegúrate de que **DNS resolution** y **DNS hostnames** estén habilitados.

El asistente creará la VPC, la subred, un Internet Gateway y una tabla de rutas.
Antes de crear la EC2, verifica:

- La tabla asociada a la subred contiene la ruta local `10.0.0.0/16` y
  `0.0.0.0/0` con destino al `igw-...` creado para esa VPC.
- En las opciones de la subred está habilitada la asignación automática de IPv4
  pública. Si está desactivada, selecciónala en **Subnet actions → Edit subnet
  settings → Enable auto-assign public IPv4 address**.

Una subred no es pública solo por tener un nombre que diga “public”: necesita
una ruta al Internet Gateway. Y para que una instancia en ella tenga salida
IPv4 directa a Internet, necesita además una IPv4 pública o Elastic IP.

### 2.2 Crear el Security Group y lanzar la instancia

En **EC2 → Security Groups → Create security group**, selecciona `sgr-vpc` y
configura las reglas de entrada así:

| Tipo | Puerto | Origen |
|---|---:|---|
| SSH | 22 | `My IP` (tu IP pública `/32`) |
| HTTP | 80 | `0.0.0.0/0` |
| HTTPS | 443 | `0.0.0.0/0` |

Deja la salida predeterminada permitida, necesaria para instalar paquetes,
descargar código, validar TLS y enviar backups. No crees reglas de entrada para
MySQL/MariaDB, Gunicorn ni phpMyAdmin. La Network ACL predeterminada puede
quedarse sin cambios para este despliegue.

Al lanzar la instancia EC2, elige:

- AMI: Amazon Linux 2023 x86_64.
- Tipo inicial recomendado: `t3.medium`.
- VPC: `sgr-vpc`; subnet: la única subred pública creada.
- Auto-assign public IP: `Enable` durante el arranque.
- Security Group: `sgr-ec2` (el que acabas de crear).
- No crees access keys de AWS para la instancia. El perfil IAM se crea en la
  sección 2.3 y se asocia antes de instalar AWS CLI y usar S3/Secrets Manager.

Después de lanzar la instancia, crea una **Elastic IP** en **EC2 → Elastic IP
addresses → Allocate Elastic IP address** y asígnala a esa instancia con
**Actions → Associate Elastic IP address**. Usa esa dirección estable para
SSH y para formar el hostname `<IP-ELASTICA>.sslip.io`. No dejes una Elastic IP
asignada pero sin asociar, porque puede generar costo.

### 2.3 Crear bucket e instance profile IAM

1. Crea un bucket S3 privado para respaldos. Activa Block Public Access,
   cifrado del bucket y una regla Lifecycle con retención (por ejemplo, 30 días).
   No guardes allí archivos públicamente accesibles.
2. Limita la política IAM de la instancia al bucket/prefijo de respaldos:
   permisos de ubicación/listado del bucket y `s3:PutObject`,
   `s3:GetObject` para restaurar, y permisos multipart sobre `sgr/*` para
   respaldos grandes. Si usarás un PAT de GitHub en Secrets Manager, permite
   `secretsmanager:GetSecretValue` solo para ese secreto. La clave de cifrado
   de backups debe quedar fuera de ese secreto accesible por la aplicación;
   guárdala en un secreto de recuperación que solo administradores puedan leer.
3. Crea un **IAM role** con trusted entity **EC2**, adjunta la política anterior
   y asígnalo a la instancia mediante un instance profile. En la consola:
   **EC2 → Instances → selecciona la instancia → Actions → Security → Modify
   IAM role**. Comprueba que el rol aparece en **IAM role** antes de seguir.
   No uses access keys permanentes en archivos de configuración.
4. Calcula el hostname exacto: si la Elastic IP fuera `203.0.113.10`, sería
   `203.0.113.10.sslip.io`. El ejemplo es ilustrativo; usa la IP real asignada.

Como referencia, la política IAM debe limitar los recursos al bucket y a ese
secreto (reemplaza los marcadores). Si habilitas cifrado SSE-KMS con una clave
administrada por el cliente, agrega solo los permisos KMS requeridos:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": "s3:ListBucket",
      "Resource": "arn:aws:s3:::BUCKET",
      "Condition": { "StringLike": { "s3:prefix": ["sgr", "sgr/*"] } }
    },
    {
      "Effect": "Allow",
      "Action": ["s3:GetBucketLocation", "s3:ListBucketMultipartUploads"],
      "Resource": "arn:aws:s3:::BUCKET"
    },
    {
      "Effect": "Allow",
      "Action": [
        "s3:GetObject",
        "s3:PutObject",
        "s3:AbortMultipartUpload",
        "s3:ListMultipartUploadParts"
      ],
      "Resource": "arn:aws:s3:::BUCKET/sgr/*"
    },
    {
      "Effect": "Allow",
      "Action": "secretsmanager:GetSecretValue",
      "Resource": "arn:aws:secretsmanager:REGION:ACCOUNT_ID:secret:sgr/github-read-token-*"
    }
  ]
}
```

Si el bucket usa SSE-KMS con una clave administrada por ti, agrega solo los
permisos KMS requeridos. Mantén la clave de cifrado OpenSSL de los backups en
un secreto separado, sin permiso `GetSecretValue` para el instance profile.

### 2.4 Verificar conectividad

Conéctate por SSH desde tu IP permitida y ejecuta:

```bash
curl -4 https://checkip.amazonaws.com
getent hosts amazonlinux.com
```

El primer comando debe devolver la IPv4 pública/Elastic IP de la instancia y el
segundo debe resolver direcciones IP. Si no funciona, revisa en este orden:
subnet asociada, ruta `0.0.0.0/0 → igw-...`, asignación/Asociación de IP pública,
Security Group de salida y DNS de la VPC. No abras puertos de base de datos para
solucionar un problema de conectividad.

## 3. Conectar e instalar paquetes

Desde tu computador:

```bash
ssh -i /ruta/a/llave.pem ec2-user@IP_ELASTICA
```

En la instancia:

```bash
sudo dnf update -y
sudo dnf install -y git tar gzip openssl gcc pkgconf-pkg-config \
  python3.11 python3.11-pip python3.11-devel \
  mariadb105-server mariadb105-devel \
  httpd mod_ssl php8.5 php8.5-cli php8.5-fpm php8.5-mysqlnd \
  php8.5-mbstring php8.5-xml php8.5-zip php8.5-gd
```

Este paso instala los componentes de sistema operativo, antes de instalar el
código Python:

| Componente | Paquetes |
|---|---|
| Python y compilación de dependencias | `python3.11`, `python3.11-pip`, `python3.11-devel`, `gcc`, `pkgconf-pkg-config` |
| MariaDB y headers para `mysqlclient` | `mariadb105-server`, `mariadb105-devel` |
| Servidor web y TLS | `httpd`, `mod_ssl` |
| PHP de phpMyAdmin | `php8.5`, `php8.5-cli`, `php8.5-fpm`, `php8.5-mysqlnd`, `php8.5-mbstring`, `php8.5-xml`, `php8.5-zip`, `php8.5-gd` |
| Utilidades de instalación | `git`, `tar`, `gzip`, `openssl`; `curl-minimal` viene con Amazon Linux 2023 |

La aplicación requiere Python 3.10 o superior. Confirma la versión y los
paquetes antes de continuar. Apache incluye los módulos de proxy y headers en
sus paquetes; en Amazon Linux no se usa `a2enmod`:

```bash
python3.11 --version
sudo dnf info mariadb105-server mariadb105-devel
rpm -q httpd mod_ssl mariadb105-server mariadb105-devel python3.11 \
  php8.5-fpm php8.5-mysqlnd php8.5-mbstring php8.5-xml php8.5-zip php8.5-gd
sudo httpd -M | grep -E 'ssl_module|headers_module|rewrite_module|proxy_module|proxy_http_module'
```

Amazon Linux 2023 publica los paquetes PHP con nombres versionados. Este ejemplo
usa la familia `php8.5`; si la versión disponible en tus repositorios cambia,
elige una versión coherente para todos los paquetes `phpX.Y-*` y comprueba que
sea compatible con la versión vigente de phpMyAdmin. No instales el paquete
genérico `curl`: `curl-minimal` ya proporciona el comando `curl` y evita un
conflicto entre paquetes.

Si un paquete MariaDB no está disponible en los repositorios de tu AMI, consulta
`dnf search <nombre>` y `dnf provides '*/mysql_config'`; instala el paquete de
desarrollo MariaDB que provea las cabeceras y `pkg-config` antes de ejecutar
`pip install`. `mysqlclient` se compila durante la instalación de dependencias.

Instala AWS CLI v2 con el [instalador oficial de AWS](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html)
y configura la región local (esto no guarda credenciales):

```bash
curl -fsSL https://awscli.amazonaws.com/v2/install.sh -o /tmp/awscli-install.sh
sudo bash /tmp/awscli-install.sh --system
rm -f /tmp/awscli-install.sh
aws --version
AWS_REGION=sa-east-1 # Reemplaza por la región elegida para tus recursos.
aws configure set region "$AWS_REGION"
aws sts get-caller-identity
```

`aws sts get-caller-identity` debe identificar el rol de la instancia. No uses
`aws configure` para guardar access keys.

## 4. Iniciar y asegurar MariaDB

```bash
sudo systemctl enable --now mariadb
sudo mariadb-secure-installation
sudo ss -lntp | grep 3306
```

Fija el listener TCP a loopback, para que MariaDB no quede expuesto aunque
cambie otra configuración:

```bash
sudo tee /etc/my.cnf.d/sgr.cnf >/dev/null <<'EOF'
[mysqld]
bind-address=127.0.0.1
EOF
sudo systemctl restart mariadb
sudo ss -lntp | grep 3306
```

Entra por socket como administrador local y crea una base y usuario de
aplicación con una contraseña aleatoria propia; no uses el usuario `root`
desde Django:

```bash
sudo env MYSQL_HISTFILE=/dev/null mariadb
```

En el prompt de MariaDB, reemplaza el marcador por una contraseña fuerte y
ejecuta:

```sql
CREATE DATABASE sgr_laserena CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
CREATE USER 'sgr_user'@'127.0.0.1' IDENTIFIED BY '<CONTRASENA-LARGA-Y-UNICA>';
GRANT ALL PRIVILEGES ON sgr_laserena.* TO 'sgr_user'@'127.0.0.1';
FLUSH PRIVILEGES;
EXIT;
```

Los privilegios se limitan a la base de la aplicación. phpMyAdmin debe
autenticarse con `sgr_user`, nunca con el administrador de MariaDB.

## 5. Clonar el repositorio privado por HTTPS

Crea un fine-grained Personal Access Token de GitHub con acceso **solo lectura
de Contents** al repositorio `danielrestrepo4953/muni-serena-main`. Guárdalo
como texto simple en AWS Secrets Manager, por ejemplo con nombre
`sgr/github-read-token`. No lo pongas en la URL de `git clone`, en el historial
del shell ni en el repositorio.

El siguiente bloque obtiene el token desde Secrets Manager, crea una
configuración temporal protegida en `/dev/shm` (RAM) para la autenticación
HTTPS y la elimina al salir. No pongas el token en la URL ni en el historial:

```bash
sudo install -d -o ec2-user -g ec2-user -m 0751 /var/www
(
set -euo pipefail
umask 077
AUTH_CONFIG="$(mktemp /dev/shm/sgr-git-auth.XXXXXX)"
trap 'rm -f "$AUTH_CONFIG"' EXIT
aws secretsmanager get-secret-value \
  --secret-id sgr/github-read-token \
  --query SecretString --output text |
  python3.11 -c 'import base64,sys; t=sys.stdin.read().strip(); print("[http]\n\textraHeader = Authorization: Basic " + base64.b64encode(("danielrestrepo4953:"+t).encode()).decode())' \
  > "$AUTH_CONFIG"
GIT_CONFIG_GLOBAL="$AUTH_CONFIG" GIT_TERMINAL_PROMPT=0 \
  git -c credential.helper= clone --depth 1 \
  https://github.com/danielrestrepo4953/muni-serena-main.git \
  /var/www/muni-serena
)
```

Si AWS CLI devuelve `AccessDenied`, revisa el instance profile y el nombre/
región del secreto. Para futuros `git pull`, vuelve a usar un PAT de solo
lectura mediante el mismo mecanismo; no configures `credential.helper store`.

## 6. Crear el entorno Python

```bash
cd /var/www/muni-serena
python3.11 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip check
python -m pip show Django mysqlclient gunicorn
venv/bin/gunicorn --version
```

`requirements.txt` instala Django, `mysqlclient`, Gunicorn, Argon2, criptografía,
reportes, Pillow, WebAuthn, TOTP y QR. Gunicorn queda instalado dentro de
`venv`; más adelante `systemd` lo ejecutará como servidor WSGI, no con
`runserver`. No instales `requirements-dev.txt` en producción: contiene
herramientas de auditoría y carga.

## 7. Configurar secretos y producción

Genera dos valores distintos: `DJANGO_SECRET_KEY` y la clave Fernet
`FIELD_ENCRYPTION_KEY`. La segunda es imprescindible en producción y no puede
perderse: sin ella los datos sensibles cifrados no se pueden descifrar. Guárdala
también en el almacén seguro de recuperación, fuera de la EC2.

```bash
cd /var/www/muni-serena
cp .env.example .env
chmod 600 .env
python -c "import secrets; print(secrets.token_urlsafe(64))"
venv/bin/python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Edita `.env`; no copies el hostname ilustrativo ni la IP antigua que pudiera
aparecer en ejemplos. Usa valores equivalentes a estos:

```dotenv
DEV_MODE=False
DJANGO_DEBUG=False
DJANGO_SECRET_KEY=<CLAVE-DJANGO-ALEATORIA>
DJANGO_ALLOWED_HOSTS=<HOST.sslip.io>

FIELD_ENCRYPTION_KEY=<CLAVE-FERNET-GENERADA>

DB_ENGINE=mysql
DB_NAME=sgr_laserena
DB_USER=sgr_user
DB_PASSWORD=<CONTRASENA-MARIADB>
DB_HOST=127.0.0.1
DB_PORT=3306

TRUST_PROXY_SSL_HEADER=True
TRUSTED_PROXY_IPS=127.0.0.1,::1
DJANGO_CSRF_TRUSTED_ORIGINS=https://<HOST.sslip.io>
PASSKEY_RP_ID=<HOST.sslip.io>
PASSKEY_ORIGIN=https://<HOST.sslip.io>
PASSKEY_RP_NAME=SGR La Serena

ENABLE_DJANGO_ADMIN=False
ADMIN_ALLOWED_IPS=127.0.0.1,::1
API_MASK_PII=True
```

`PASSKEY_RP_ID` es solo el hostname, sin esquema ni puerto. `PASSKEY_ORIGIN`
incluye `https://`. En `DJANGO_ALLOWED_HOSTS` no incluyas el esquema.

Cuando esté disponible el correo, configura `EMAIL_HOST`, `EMAIL_PORT=587`,
`EMAIL_USE_TLS=True`, `EMAIL_USE_SSL=False`, `EMAIL_HOST_USER`,
`EMAIL_HOST_PASSWORD` y `DEFAULT_FROM_EMAIL`. Recomendación: Amazon SES con
identidad/remitente verificado en la misma región y credenciales SMTP de SES
(no son las access keys de IAM). Las cuentas SES nuevas están en sandbox:
solo pueden enviar a destinatarios verificados hasta obtener acceso de
producción. Sigue el [procedimiento de SES](https://docs.aws.amazon.com/ses/latest/dg/request-production-access.html).

Sin SMTP probado, la aplicación puede iniciar, pero recuperación de contraseña
y los correos de alta no funcionarán. No habilites cuentas de usuarios reales
hasta probar esos flujos. No configures un backend de correo de consola en
producción.

## 8. HTTPS con Elastic IP y sslip.io

Usa siempre el hostname `<IP-ELASTICA>.sslip.io`; visitar el sitio por IP
directa produce una advertencia de certificado y no es un origen válido para
WebAuthn. El certificado TLS debe existir **antes** de activar la aplicación
con `DEV_MODE=False`, ya que Django fuerza redirección HTTPS y cookies seguras.

Define el hostname que corresponde a la Elastic IP:

```bash
HOST='203.0.113.10.sslip.io' # Reemplaza por <IP-ELASTICA>.sslip.io.
```

Instala [acme.sh](https://github.com/acmesh-official/acme.sh) desde su
repositorio oficial y usa Let's Encrypt con validación HTTP-01. Antes de emitir,
el hostname debe resolver a la Elastic IP y el puerto 80 debe estar accesible.
Prepara Apache con un vhost HTTP que sirva
`/.well-known/acme-challenge/` desde `/var/www/acme/.well-known/acme-challenge/`
y redirija las demás rutas a HTTPS. Primero crea solo el vhost `*:80` mostrado
más abajo; no añadas aún el vhost `*:443` porque sus archivos de certificado
todavía no existen. Inicia Apache para responder el desafío HTTP:

```bash
sudo install -d -m 755 /var/www/acme/.well-known/acme-challenge
sudo tee /etc/httpd/conf.d/sgr-acme.conf >/dev/null <<EOF
<VirtualHost *:80>
    ServerName ${HOST}
    Alias /.well-known/acme-challenge/ /var/www/acme/.well-known/acme-challenge/
    <Directory /var/www/acme/.well-known/acme-challenge>
        Options None
        AllowOverride None
        Require all granted
    </Directory>
    RewriteEngine On
    RewriteCond %{REQUEST_URI} !^/\\.well-known/acme-challenge/
    RewriteRule ^ https://${HOST}%{REQUEST_URI} [R=301,L]
</VirtualHost>
EOF
sudo apachectl configtest
sudo systemctl enable --now httpd
```

```bash
sudo dnf install -y cronie
sudo systemctl enable --now crond
sudo git clone --depth 1 https://github.com/acmesh-official/acme.sh.git /opt/acme.sh
sudo -i
unset SUDO_USER SUDO_COMMAND SUDO_UID SUDO_GID
cd /opt/acme.sh
./acme.sh --install --home /root/.acme.sh
HOST='<IP-ELASTICA>.sslip.io'
cd /root/.acme.sh
./acme.sh --issue --server letsencrypt \
  --webroot /var/www/acme -d "$HOST"
install -d -m 700 /etc/pki/tls/private
./acme.sh --install-cert -d "$HOST" \
  --key-file /etc/pki/tls/private/sgr.key \
  --fullchain-file /etc/pki/tls/certs/sgr-fullchain.crt
chmod 600 /etc/pki/tls/private/sgr.key
exit
```

Después de emitir el certificado, añade el vhost `*:443` y reinstala los
archivos con el hook de recarga:

```bash
sudo rm /etc/httpd/conf.d/sgr-acme.conf
# Crea /etc/httpd/conf.d/sgr.conf con los dos vhosts del siguiente ejemplo.
sudo apachectl configtest
sudo -i
unset SUDO_USER SUDO_COMMAND SUDO_UID SUDO_GID
HOST='<IP-ELASTICA>.sslip.io'
cd /root/.acme.sh
./acme.sh --install-cert -d "$HOST" \
  --key-file /etc/pki/tls/private/sgr.key \
  --fullchain-file /etc/pki/tls/certs/sgr-fullchain.crt \
  --reloadcmd "systemctl reload httpd"
systemctl reload httpd
exit
```

Usa el [modo webroot de acme.sh](https://github.com/acmesh-official/acme.sh/wiki/How-to-issue-a-cert);
`cronie` proporciona la tarea de renovación que instala `acme.sh`. Ejecuta sus
comandos dentro de una sesión root (`sudo -i`), sin anteponer `sudo`, porque
acme.sh rechaza operaciones invocadas desde `sudo`. Verifica que una renovación
de prueba pueda llegar al challenge HTTP sin redirigirlo.

Instala `httpd` y completa `/etc/httpd/conf.d/sgr.conf` con el hostname real y
las rutas del certificado:

```apache
TraceEnable off
ServerTokens Prod
ServerSignature Off

<VirtualHost *:80>
    ServerName <HOST.sslip.io>
    Alias /.well-known/acme-challenge/ /var/www/acme/.well-known/acme-challenge/
    <Directory /var/www/acme/.well-known/acme-challenge>
        Options None
        AllowOverride None
        Require all granted
    </Directory>
    RewriteEngine On
    RewriteCond %{REQUEST_URI} !^/\.well-known/acme-challenge/
    RewriteRule ^ https://<HOST.sslip.io>%{REQUEST_URI} [R=301,L]
</VirtualHost>

<VirtualHost *:443>
    ServerName <HOST.sslip.io>
    SSLEngine on
    SSLCertificateFile /etc/pki/tls/certs/sgr-fullchain.crt
    SSLCertificateKeyFile /etc/pki/tls/private/sgr.key
    SSLProtocol -all +TLSv1.2 +TLSv1.3

    RequestHeader set X-Forwarded-Proto "https"
    RequestHeader set X-Forwarded-For "expr=%{REMOTE_ADDR}"
    ProxyPreserveHost On
    ProxyAddHeaders Off

    ProxyPass /static/ !
    Alias /static/ /var/www/muni-serena/staticfiles/
    <Directory /var/www/muni-serena/staticfiles>
        Options -Indexes
        Require all granted
    </Directory>

    <Directory /var/www/muni-serena/media>
        Options -Indexes
        Require all denied
    </Directory>

    ProxyPass /phpmyadmin !
    <Location /phpmyadmin>
        Require all denied
    </Location>
    ProxyPass / http://127.0.0.1:8000/
    ProxyPassReverse / http://127.0.0.1:8000/
</VirtualHost>
```

Confirma que Apache tenga habilitados `ssl`, `headers`, `rewrite`, `proxy` y
`proxy_http`; ejecuta `sudo apachectl configtest` antes de iniciar/recargar.
La exclusión de `/.well-known/acme-challenge/` permite renovar el certificado
sin detener Apache. `media/` no debe tener un `Alias`: Django valida acceso a
evidencias y sirve esos archivos protegidos.

Si SELinux está en modo `Enforcing`, instala
`policycoreutils-python-utils` y ejecuta:

```bash
sudo dnf install -y policycoreutils-python-utils
sudo setsebool -P httpd_can_network_connect on
sudo restorecon -Rv /var/www
```

Esto permite el proxy local a Gunicorn y aplica los contextos estándar.
Conserva SELinux en enforcing; no lo desactives para corregir errores de
permisos.

La plantilla adicional está en
[`deploy/apache-sgr-security.conf.example`](../deploy/apache-sgr-security.conf.example).
Adáptala al hostname nuevo; no reutilices una IP de una instalación anterior.

## 9. phpMyAdmin privado con túnel SSH

En Amazon Linux 2023 puede que phpMyAdmin no esté en los repositorios habilitados.
Instala PHP-FPM y extensiones (sección 3), descarga una versión soportada desde
[phpmyadmin.net](https://www.phpmyadmin.net/downloads/), y verifica el SHA-256
publicado en la misma página antes de extraerla en `/var/www/phpmyadmin`.
Mantén phpMyAdmin actualizado; no uses una copia antigua de un paquete externo.

Configura phpMyAdmin para autenticación `cookie`, host `127.0.0.1` y
`AllowNoPassword=false`. Genera un `blowfish_secret` aleatorio y protege
`config.inc.php` para que solo root y Apache puedan leerlo. No configures
`auth_type=config` ni credenciales de MariaDB dentro de ese archivo.
Verifica el hash del archivo antes de extraerlo; el SHA-256 se descarga desde la
misma página oficial que el archivo.
En la página oficial de descargas, selecciona una versión soportada y copia su
versión actual en `PMA_VERSION` antes de descargar:

```bash
PMA_VERSION='X.Y.Z' # Reemplaza por la versión soportada indicada en phpmyadmin.net.
PMA_FILE="phpMyAdmin-${PMA_VERSION}-all-languages.tar.gz"
curl -fLO "https://files.phpmyadmin.net/phpMyAdmin/${PMA_VERSION}/${PMA_FILE}"
curl -fLO "https://files.phpmyadmin.net/phpMyAdmin/${PMA_VERSION}/${PMA_FILE}.sha256"
sha256sum --check "${PMA_FILE}.sha256"
sudo install -d -o root -g apache -m 0750 /var/www/phpmyadmin
sudo tar -xzf "$PMA_FILE" --strip-components=1 -C /var/www/phpmyadmin
sudo chown -R root:apache /var/www/phpmyadmin
sudo find /var/www/phpmyadmin -type d -exec chmod 750 {} +
sudo find /var/www/phpmyadmin -type f -exec chmod 640 {} +
```

Crea la configuración local desde la plantilla y edita el secreto:

```bash
sudo cp /var/www/phpmyadmin/config.sample.inc.php /var/www/phpmyadmin/config.inc.php
openssl rand -hex 32
sudoedit /var/www/phpmyadmin/config.inc.php
```

En `config.inc.php`, establece `$cfg['blowfish_secret']` al valor generado,
`$i = 1`, `$cfg['Servers'][$i]['auth_type'] = 'cookie'`,
`$cfg['Servers'][$i]['host'] = '127.0.0.1'` y
`$cfg['Servers'][$i]['AllowNoPassword'] = false`. Protege el archivo:

```bash
sudo chown root:apache /var/www/phpmyadmin/config.inc.php
sudo chmod 640 /var/www/phpmyadmin/config.inc.php
```

Habilita PHP-FPM y comprueba la configuración de Apache suministrada por el
paquete (`/etc/httpd/conf.d/php.conf`). Crea un vhost separado, ligado solo a
loopback, por ejemplo en `/etc/httpd/conf.d/phpmyadmin-local.conf`:

```apache
Listen 127.0.0.1:8081
<VirtualHost 127.0.0.1:8081>
    ServerName localhost
    Alias /phpmyadmin /var/www/phpmyadmin
    <Directory /var/www/phpmyadmin>
        Options -Indexes
        AllowOverride None
        Require local
    </Directory>
</VirtualHost>
```

No agregues `Listen 8081` sin la dirección `127.0.0.1` y no crees un Alias
público. Si SELinux está `Enforcing`, instala `policycoreutils-python-utils` y
confirma con `sudo semanage port -l` que TCP 8081 esté asociado al tipo
`http_port_t`; si no está asignado, usa
`sudo semanage port -a -t http_port_t -p tcp 8081`. No cambies a ciegas un tipo
de puerto existente. Tras validar `sudo apachectl configtest`, inicia PHP-FPM y
recarga Apache:

```bash
sudo restorecon -Rv /var/www/phpmyadmin
sudo systemctl enable --now php-fpm
sudo apachectl configtest
sudo systemctl reload httpd
curl -sSI http://127.0.0.1:8081/phpmyadmin/
```
Desde tu computador, abre el túnel:

```bash
ssh -N -L 8081:127.0.0.1:8081 -i /ruta/a/llave.pem ec2-user@IP_ELASTICA
```

Mientras el túnel esté activo, entra a `http://127.0.0.1:8081/phpmyadmin` y
autentícate como `sgr_user`. No uses `http://<IP-ELASTICA>/phpmyadmin` ni
publiques el puerto 8081.

El túnel requiere permitir forwarding local en SSH. Si aplicas
[`deploy/ssh-hardening.conf.example`](../deploy/ssh-hardening.conf.example),
usa `AllowTcpForwarding local` y `PermitOpen 127.0.0.1:8081` (no
`AllowTcpForwarding no`). Valida `sudo sshd -t` y conserva abierta la sesión
actual antes de recargar `sshd`.

## 10. Datos iniciales y registros para la revisión

Una base nueva no requiere importar datos ni ejecutar limpiezas históricas.
Después de configurar `.env`, crea tablas y el superusuario real:

```bash
cd /var/www/muni-serena
source venv/bin/activate
python manage.py check --deploy
python manage.py migrate
python manage.py createsuperuser
```

Si `migrate` falla antes de aplicar cambios con un error `1146` que menciona
`configurarMetasApp_itemmeta`, y confirmaste que la base está vacía y no proviene
de un respaldo anterior, ejecuta `python manage.py migrate --skip-checks` una sola
vez para crear el esquema; después ejecuta `python manage.py check --deploy`.
No uses `--fake` ni crees tablas manualmente. Si restauraste una base anterior,
detente y compara primero las entradas de `django_migrations` con las tablas
existentes: el registro puede no coincidir con el esquema restaurado.

Las migraciones `correspondenciaApp.0004` y `.0005` no requieren limpiar nada en
una base recién creada. No ejecutes `limpiar_cartas_legacy --apply` en este
escenario. En una actualización de una base existente, primero toma backup,
revisa la vista previa del comando y las notas de migración antes de aplicar
cualquier limpieza.

Como indicaste que la evaluación requiere muchos registros, el repositorio trae
un comando idempotente para generar datos sintéticos con nombres y valores
marcados como `Demo`. **No son datos reales** y no deben mezclarse con
información ciudadana real. Después de crear el superusuario, ejecuta si
necesitas ese conjunto de demostración:

```bash
python manage.py crear_roles_base
python manage.py cargar_datos_legacy --force
python manage.py poblar_datos_demo --cantidad 1
```

La carga inicial agrega catálogos/delegaciones ilustrativos; `poblar_datos_demo
--cantidad 1` crea cientos de vecinos, atenciones y otros registros (más de mil
registros sintéticos en total). Aumenta `--cantidad` solo después de comprobar
espacio, tiempos y rendimiento. `cargar_datos_legacy` está protegido en
producción y `--force` lo ejecuta explícitamente: úsalo solo si quieres cargar
esos datos de muestra. No uses `crear_cuentas_demo` en producción. Crea cuentas
reales desde el superusuario y asigna roles desde las interfaces del sistema.

Finalmente, recoge estáticos:

```bash
python manage.py collectstatic --noinput
```

## 11. Servicio Gunicorn y permisos

Separa el usuario de despliegue (`ec2-user`) del proceso web:

```bash
sudo groupadd --system sgr
sudo useradd --system --gid sgr --home-dir /var/lib/sgr --shell /sbin/nologin sgr
sudo chown ec2-user:sgr /var/www
sudo chmod 751 /var/www
sudo install -d -o ec2-user -g sgr -m 0750 \
  /var/www/muni-serena/media /var/www/muni-serena/logs
sudo chown -R ec2-user:sgr /var/www/muni-serena
sudo find /var/www/muni-serena -type d -exec chmod 750 {} +
sudo find /var/www/muni-serena -type f -exec chmod 640 {} +
sudo chmod 750 /var/www/muni-serena/venv/bin/gunicorn
sudo chmod 751 /var/www/muni-serena
sudo chown ec2-user:sgr /var/www/muni-serena/.env
sudo chmod 640 /var/www/muni-serena/.env
sudo chown sgr:ec2-user /var/www/muni-serena/media
sudo chown -R sgr:ec2-user /var/www/muni-serena/logs
sudo chmod 2750 /var/www/muni-serena/media
sudo find /var/www/muni-serena/logs -type d -exec chmod 2750 {} +
sudo find /var/www/muni-serena/logs -type f -exec chmod 640 {} +
sudo find /var/www/muni-serena/staticfiles -type d -exec chmod 755 {} +
sudo find /var/www/muni-serena/staticfiles -type f -exec chmod 644 {} +
```

Apache sirve `staticfiles/`; su contenido debe ser legible por Apache. El
usuario `sgr` necesita lectura del código/venv y escritura solo en `media/` y
`logs/`. En el ejemplo `sgr.service`, configura `User=sgr` y `Group=sgr`;
conserva `ProtectSystem=strict` y limita
`ReadWritePaths` a `media` y `logs`. Django carga `.env` con `python-dotenv`;
no agregues ese archivo también como `EnvironmentFile` de systemd.

Gunicorn ya quedó instalado desde `requirements.txt`. Instala y ajusta la unidad
`systemd` para mantenerlo activo después de cerrar la sesión SSH y reiniciar la
EC2:

```bash
sudo cp deploy/systemd/sgr.service.example /etc/systemd/system/sgr.service
sudoedit /etc/systemd/system/sgr.service
sudo systemctl daemon-reload
sudo systemctl enable --now sgr.service
sudo systemctl enable --now httpd php-fpm
sudo systemctl status mariadb httpd php-fpm sgr --no-pager
```

La unidad debe ejecutar como usuario/grupo `sgr` y contener:

```ini
WorkingDirectory=/var/www/muni-serena
StateDirectory=sgr
ExecStart=/var/www/muni-serena/venv/bin/gunicorn sgr_project.wsgi:application --bind 127.0.0.1:8000 --workers 2 --timeout 60 --access-logfile - --error-logfile -
```

`StateDirectory=sgr` habilita escritura en `/var/lib/sgr` bajo
`ProtectSystem=strict`; los archivos de `logs/` también deben pertenecer a `sgr`
para que el handler de Django pueda abrir `django.log`.

No publiques Gunicorn con `0.0.0.0`. Comprueba los logs con
`sudo journalctl -u sgr.service -n 100 --no-pager` y
`sudo journalctl -u httpd -n 100 --no-pager`.
Una vez aplicados estos permisos, ejecuta también los comandos de Django como
el usuario `sgr`, que es propietario de `logs/`; por ejemplo:
`sudo -u sgr /var/www/muni-serena/venv/bin/python /var/www/muni-serena/manage.py check --deploy`.
No hagas `chmod 777` en `logs/`.

## 12. Correo transaccional

Para SES, verifica la dirección remitente o el dominio, genera credenciales SMTP
específicas de SES y configúralas en `.env` (idealmente obtenidas desde un
gestor de secretos). El endpoint SMTP tiene la forma
`email-smtp.<region>.amazonaws.com`, puerto 587 con STARTTLS. Usa una dirección
`DEFAULT_FROM_EMAIL` verificada. Prueba recuperación de contraseña y alta de
cuenta con un destinatario controlado; no consideres completo el despliegue
hasta verificar el envío real. No abras el puerto SMTP 25 en la EC2.

## 13. Activación diaria de períodos

El proyecto incluye `procesar_periodos_programados`; programa su ejecución
diaria para activar períodos cuya fecha de inicio llegó y cerrar los vencidos.
El proceso usa la zona horaria `America/Santiago`; el timer corre a las 06:00
UTC para quedar después de medianoche en Chile durante el horario estándar y de
verano.

Como `sgr`, instala una unidad y timer systemd:

```bash
sudo tee /etc/systemd/system/sgr-periodos.service >/dev/null <<'EOF'
[Unit]
Description=Procesar períodos programados de SGR
After=network-online.target mariadb.service
Requires=mariadb.service

[Service]
Type=oneshot
User=sgr
Group=sgr
WorkingDirectory=/var/www/muni-serena
ExecStart=/var/www/muni-serena/venv/bin/python manage.py procesar_periodos_programados
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/var/www/muni-serena/logs
UMask=0027
EOF

sudo tee /etc/systemd/system/sgr-periodos.timer >/dev/null <<'EOF'
[Unit]
Description=Ejecución diaria de períodos programados SGR

[Timer]
OnCalendar=*-*-* 06:00:00 UTC
Persistent=true
RandomizedDelaySec=15m

[Install]
WantedBy=timers.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now sgr-periodos.timer
sudo systemctl list-timers sgr-periodos.timer
```

Comprueba el estado y errores con `sudo systemctl status sgr-periodos.timer` y
`sudo journalctl -u sgr-periodos.service --since today --no-pager`.

## 14. Backups cifrados en S3

El script `scripts/backup_sgr.sh` respalda la base MariaDB y `media/`, cifra los
archivos si `SGR_BACKUP_KEY_FILE` está definido, genera SHA-256, sube a S3 y
limpia los archivos locales vencidos. La copia local por sí sola no protege
contra pérdida de la EC2.

Genera la clave en un equipo administrativo seguro y guarda una copia recuperable
fuera de la EC2 (por ejemplo, Secrets Manager con acceso administrativo
restringido). Transfiérela por SCP y luego elimínala del directorio temporal:

```bash
# En tu computador:
umask 077
openssl rand -base64 48 > "$HOME/sgr-backup.key"
scp -i /ruta/a/llave.pem "$HOME/sgr-backup.key" \
  ec2-user@IP_ELASTICA:/tmp/sgr-backup.key

# En la EC2:
sudo install -o ec2-user -g ec2-user -m 600 \
  /tmp/sgr-backup.key /etc/sgr-backup.key
rm -f /tmp/sgr-backup.key
```

Guarda una copia recuperable fuera de la EC2 y del bucket de backups. Si la
clave se pierde, los archivos `.enc` no podrán recuperarse. Nunca la guardes en
el repositorio.

Crea `/etc/sgr-backup.env` con permisos `600`:

```dotenv
SGR_BASE_DIR=/var/www/muni-serena
SGR_BACKUP_DIR=/var/backups/sgr
SGR_BACKUP_KEY_FILE=/etc/sgr-backup.key
SGR_BACKUP_S3_BUCKET=s3://<BUCKET-PRIVADO>/sgr
SGR_BACKUP_RETENTION_DAYS=14
```

Instala el directorio, el servicio y el timer incluidos:

```bash
sudo install -d -o ec2-user -g ec2-user -m 700 /var/backups/sgr
sudo chmod 700 /var/www/muni-serena/scripts/backup_sgr.sh
sudo cp deploy/systemd/sgr-backup.service /etc/systemd/system/
sudo cp deploy/systemd/sgr-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now sgr-backup.timer
sudo systemctl start sgr-backup.service
sudo systemctl status sgr-backup.service --no-pager
```

El timer corre cada día a las 03:00 UTC. Verifica objetos y checksums en el
bucket y realiza una restauración de prueba en una base aislada antes de confiar
en el respaldo. Para restaurar un backup cifrado: descarga el `.enc`, comprueba
el `.sha256`, descifra con `openssl enc -d -aes-256-cbc -pbkdf2` usando la clave
original, descomprime el `.gz` e importa el SQL en una base de recuperación.
Restaura `media` desde su tarball cifrado y valida la aplicación sin sobrescribir
la base activa.

## 15. Verificación final

```bash
cd /var/www/muni-serena
source venv/bin/activate
HOST='203.0.113.10.sslip.io' # Reemplaza por el hostname real.
python manage.py check --deploy
sudo apachectl configtest
sudo systemctl is-active mariadb httpd php-fpm sgr
sudo systemctl list-timers sgr-backup.timer sgr-periodos.timer
sudo ss -lntp
curl -sSI "https://${HOST}/login/"
```

Confirma que:

- `/login/` responde por HTTPS sin error de certificado y HTTP redirige a HTTPS.
- Passkeys pueden registrarse y autenticarse usando exactamente
  `https://<HOST.sslip.io>`.
- En `ss -lntp`, MariaDB, Gunicorn y phpMyAdmin aparecen solo en loopback.
- No hay listeners públicos para 3306, 8000 o 8081.
- phpMyAdmin abre únicamente con el túnel SSH; el usuario SQL no es `root`.
- `collectstatic` se ejecutó y los recursos estáticos cargan.
- El login, cambio/recuperación de contraseña, carga y lectura autorizada de
  evidencias funcionan.
- El backup terminó, llegó al bucket privado y puede restaurarse.

## 16. Despliegues posteriores

Antes de actualizar, haz y verifica un backup. Luego:

```bash
cd /var/www/muni-serena
git pull --ff-only origin main
source venv/bin/activate
python -m pip install -r requirements.txt
python manage.py check --deploy
python manage.py migrate
python manage.py collectstatic --noinput
sudo systemctl restart sgr.service
sudo systemctl status sgr.service --no-pager
```

Algunas migraciones históricas requieren atención si la base ya tiene datos:
`correspondenciaApp.0004`/`.0005` detienen la migración si hay cartas antiguas;
`configurarMetasApp.0008` detiene la migración si existen períodos activos
duplicados por delegación. Resuelve cada caso con backup y revisión previa; no
apliques comandos `--apply` a ciegas.

## Referencias

- [Amazon Linux 2023](https://docs.aws.amazon.com/linux/al2023/ug/)
- [AWS CLI v2 para Linux](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html)
- [Requisitos oficiales de phpMyAdmin](https://docs.phpmyadmin.net/en/latest/require.html)
- [Descargas y checksums de phpMyAdmin](https://www.phpmyadmin.net/downloads/)
- [Amazon SES: salir del sandbox](https://docs.aws.amazon.com/ses/latest/dg/request-production-access.html)
- [acme.sh: emisión por webroot](https://github.com/acmesh-official/acme.sh/wiki/How-to-issue-a-cert)

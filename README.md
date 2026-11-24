# SGR La Serena — Sistema de Gestión de Requerimientos Municipal

> **Estado auditado 2026-11-06 (`d20b63e`):** **182 tests OK** y EC2 en el mismo commit.
> Documentos: [`docs/Auditoria-Inicial.md`](docs/Auditoria-Inicial.md) (rúbrica/diseño),
> [`docs/Auditoria-Seguridad.md`](docs/Auditoria-Seguridad.md) (seguridad web),
> [`docs/Auditoria-RF-RNF.md`](docs/Auditoria-RF-RNF.md) (38 RF / 18 RNF) y
> [`docs/Matriz-Trazabilidad.md`](docs/Matriz-Trazabilidad.md). `/admin/` queda **deshabilitado
> por defecto en producción** (`ENABLE_DJANGO_ADMIN=False`); si se habilita, exige una IP
> permitida en `ADMIN_ALLOWED_IPS`. Las operaciones se hacen por las interfaces propias.

Proyecto Django del **proyecto integrado** para la Municipalidad de La Serena
(Programación Back End — TI3041, Inacap La Serena).

**Evaluación Sumativa N°1:** sitio web modular con aplicaciones Django que leían su
información desde archivos JSON.

**Evaluación Sumativa N°2:** esa misma solución evoluciona a una aplicación web con
**base de datos relacional**, administración completa desde **Django Admin** y
despliegue en **AWS EC2**, manteniendo las aplicaciones originales y sus plantillas.

**Evaluación Sumativa N°3:** se elimina el uso de **Django Admin** para las operaciones
(todo se hace desde interfaces propias con Django Templates + Bootstrap), se agrega un
sistema de **autenticación y autorización por perfiles**, **dashboards diferenciados**
(Administrador / Supervisor / Administrativo) y **recuperación de contraseña con código OTP
y enlace con token** enviados al correo.

---

## 1. Qué cambió respecto de la Sumativa 1

| Antes (Sumativa 1) | Ahora (Sumativa 2) |
|---|---|
| `DATABASES = {}` y datos en `*/data/*.json` | Base de datos MySQL/MariaDB |
| Datos leídos con `json.load()` en `services.py` | Modelos Django y consultas **ORM** |
| Listas fijas dentro de las vistas | Registros persistidos en tablas |
| `admin.py` vacíos | Todas las entidades registradas y administrables |
| `SECRET_KEY` y credenciales en el código | Variables de entorno con `python-dotenv` |
| Sin migraciones | Migraciones por cada aplicación |

> Los archivos JSON originales y los `services.py` se conservan en el repositorio como
> respaldo histórico. La información que contenían se traspasó a la base de datos con el
> comando `cargar_datos_legacy` (ver punto 6).

---

## 2. Requisitos

- Python 3.10 o superior
- SQLite para desarrollo local (incluido con Python)
- MySQL o MariaDB para producción (administrable con **phpMyAdmin**)
- Git

## 3. Estructura del proyecto

```
muni-serena/
├── manage.py
├── requirements.txt
├── .env.example              ← plantilla de variables de entorno
├── sgr_project/              ← configuración del proyecto (settings, urls, wsgi)
├── gestion_institucional/    ← Delegaciones (Delegacion)
├── ficha_desempeno/          ← Funcionario, ItemDesempeno
├── agenda_colectiva/         ← Compromiso vecinal
├── atencion_social/          ← CasoSocial, AtencionCaso
├── evidenciasApp/            ← Evidencia
├── configurarMetasApp/       ← Definiciones de períodos y metas
├── gestorPeriodosApp/        ← Programación global con vínculos técnicos por delegación
├── auditoriaApp/             ← RegistroAuditoria
├── resumenAlcaldeApp/        ← ResumenDelegacion
├── templates/                ← plantillas globales y barra de acciones
├── static/                   ← Bootstrap local, imágenes
└── scripts/                  ← exportación del sitio estático (docs/)
```

## 4. Modelo de datos

Todas las aplicaciones usan el **ORM de Django** y están relacionadas:

| Entidad | Aplicación | Campos principales | Relaciones |
|---|---|---|---|
| `Delegacion` | gestion_institucional | nombre, encargado, direccion, tipo | — |
| `Funcionario` | ficha_desempeno | nombre, cargo, meta_trimestre, avance_actual | **FK → Delegacion** (PROTECT) |
| `ItemDesempeno` | ficha_desempeno | nombre, meta, avance, ponderador | **FK → Funcionario**, programación y origen heredado |
| `Compromiso` | agenda_colectiva | vecino, telefono, descripcion, estado, fecha_compromiso | **FK → Delegacion**, **FK → Funcionario** |
| `CasoSocial` | atencion_social | rut_vecino, nombre_vecino, direccion, telefono | — |
| `AtencionCaso` | atencion_social | etapa, fecha, servicio, observacion, resultado | **FK → CasoSocial** (CASCADE), único (caso, etapa) |
| `Evidencia` | evidenciasApp | titulo, responsable, fecha, imagen, estado | — |
| `Periodo` | configurarMetasApp | nombre, umbrales, reglas de cálculo | definición compartible por delegaciones |
| `ItemMeta` | configurarMetasApp | nombre, meta, ponderacion | **FK → Periodo** (CASCADE) |
| `InstanciaProgramacion` | gestorPeriodosApp | plantilla, número de instancia, creador | **FK → Periodo**, cada programación repetida tiene identidad propia |
| `ProgramacionPeriodo` | gestorPeriodosApp | instancia, delegación, fechas, orden, estado | **FK → InstanciaProgramacion** y **FK → Periodo**, una fila técnica por delegación |
| `RegistroAuditoria` | auditoriaApp | fecha, hora, usuario, evento, identificador, valor_antiguo, valor_nuevo | — |
| `ResumenDelegacion` | resumenAlcaldeApp | periodo, atenciones_diarias, actividades_cumplidas, cumplimiento_diario, avance_meta, dias_restantes | **FK → Delegacion**, único (delegacion, periodo) |

---

## 5. Puesta en marcha

### 5.1 Clonar y crear el entorno virtual

```bash
git clone https://github.com/100100110100111001101100001/muni-serena.git
cd muni-serena
python3 -m venv venv
source venv/bin/activate          # En Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 5.2 Crear la base de datos y el usuario (phpMyAdmin o consola)

Para producción con phpMyAdmin: pestaña **Bases de datos** → crear `sgr_laserena` con cotejamiento
`utf8mb4_general_ci`. En la pestaña **Usuarios** crear el usuario y darle todos los
privilegios sobre esa base.

Por consola MySQL/MariaDB:

```sql
CREATE DATABASE sgr_laserena CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
CREATE USER 'sgr_user'@'localhost' IDENTIFIED BY 'tu_password_segura';
GRANT ALL PRIVILEGES ON sgr_laserena.* TO 'sgr_user'@'localhost';
FLUSH PRIVILEGES;
```

### 5.3 Configurar las variables de entorno

```bash
cp .env.example .env
```

Editar `.env` con los datos reales (el archivo `.env` **no** se sube al repositorio):

```
DJANGO_SECRET_KEY=una-clave-larga-y-unica
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost,IP_O_DNS_DE_LA_EC2

DB_ENGINE=sqlite
# Para producción, usar DB_ENGINE=mysql y los valores MySQL anteriores
DB_NAME=sgr_laserena
DB_USER=sgr_user
DB_PASSWORD=tu_password_segura
DB_HOST=127.0.0.1
DB_PORT=3306

# Correo (sin SMTP en desarrollo; SMTP se configura cuando esté disponible)
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_USE_SSL=False
EMAIL_HOST=
EMAIL_HOST_USER=
EMAIL_HOST_PASSWORD=
DEFAULT_FROM_EMAIL=SGR La Serena <sgr@example.invalid>

# Deep Link incluido solo en los correos solicitados desde la API Android
ANDROID_RECOVERY_DEEP_LINK=sgr://password-reset
ANDROID_APPLICATION_ID=com.example.proyectointegradomuni

# En producción el código FUERZA estos valores; no los desactives.
SESSION_COOKIE_SECURE=True
CSRF_COOKIE_SECURE=True
SECURE_SSL_REDIRECT=True
TRUST_PROXY_SSL_HEADER=True
SECURE_HSTS_SECONDS=31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS=True
SECURE_HSTS_PRELOAD=False
DJANGO_CSRF_TRUSTED_ORIGINS=https://34.232.97.236.sslip.io

# Admin deshabilitado por defecto; si se habilita, limitar por IP.
ENABLE_DJANGO_ADMIN=False
ADMIN_ALLOWED_IPS=127.0.0.1,::1
API_MASK_PII=True
```

Con `DEV_MODE=True`, el backend predeterminado es la consola de Django y la base es SQLite: no requiere Internet, dominio, SES, MySQL ni credenciales SMTP; los correos (credenciales y enlaces de recuperación) aparecen en la terminal de desarrollo, que debe permanecer privada. En producción establece `DEV_MODE=False`, `DJANGO_DEBUG=False`, una clave secreta propia y SMTP institucional. Django impide usar los backends de consola/archivo de correo en ese modo.

### 5.4 Integración Android para recuperación

La API expone `POST /api/password-reset/request/` y
`POST /api/password-reset/confirm/`. El primer endpoint recibe un correo y responde de
forma genérica. Si corresponde, envía un correo cuyo botón apunta al puente HTTP
`GET /api/password-reset/open/?uid=...&token=...`; ese puente valida el token y ofrece
abrir el Deep Link `sgr://password-reset?uid=...&token=...`, que debe declarar Android
mediante un `intent-filter`. El enlace web `/login/recuperar/<uid>/<token>/` se mantiene
como respaldo.

Después de iniciar sesión, Android puede consultar el usuario actual mediante:

```http
GET /api/me/
```

La respuesta contiene datos básicos de la cuenta, `roles` como grupos Django y
`application_roles` como los roles efectivos actuales de `rolCRUDApp`. La solicitud debe
usar la misma cookie de sesión Django creada por `/api/login/`.

La atención social se consulta desde Android mediante:

```http
GET /api/social/casos/
GET /api/social/casos/<id>/
```

Estas rutas aplican el filtro de delegación y requieren el permiso `social.view`. La
primera devuelve casos y metadatos resumidos; la segunda incluye el historial de hasta
tres atenciones. Las operaciones de crear, editar y eliminar todavía se mantienen en
la web hasta definir sus contratos JSON y permisos de escritura.

Para habilitar el flujo completo fuera de local se necesita:

1. Configurar SMTP real, `DEFAULT_FROM_EMAIL` y un remitente autorizado.
2. Publicar Django detrás de HTTPS y configurar `DJANGO_ALLOWED_HOSTS`, cookies seguras y `DJANGO_CSRF_TRUSTED_ORIGINS`.
3. Configurar `ANDROID_RECOVERY_DEEP_LINK` igual al esquema declarado por la app `com.example.proyectointegradomuni`.
4. Registrar el `intent-filter` en Android y leer `uid` y `token` desde la URI recibida.
5. Conservar `sessionid` y `csrftoken` en el cliente HTTP Android; no usar `session_token` como Bearer.
6. Probar el enlace desde la aplicación de correo, desde un navegador sin la app instalada y con token vencido o reutilizado.

### 5.4 Migrar y cargar los datos

```bash
python manage.py migrate
python manage.py cargar_datos_legacy     # traspasa el contenido de los JSON
python manage.py createsuperuser         # usa un correo real al crear la cuenta
python manage.py runserver
```

Las fechas y estados de una definición de `Periodo` ya no activan metas globalmente. Se
programan desde **Metas → Programar períodos**, con fechas y secuencia propias por
delegación. Después de desplegar una versión que incluya nuevas migraciones, toma un
respaldo y ejecuta `python manage.py migrate` antes de habilitar el planificador. La
migración crea programaciones iniciales para períodos existentes que tengan fechas completas.

Para normalizar los ponderadores guardados de los ítems activos ya existentes, primero
revisa la vista previa y aplícala solo después de verificar el respaldo:

```bash
python manage.py normalizar_ponderadores_periodos
python manage.py normalizar_ponderadores_periodos --apply
python manage.py normalizar_ponderadores_periodos
```

Sin `--apply` el comando no escribe datos. La aplicación normaliza por funcionario y
programación (o por período legacy), conserva `ItemMeta.ponderacion` y bloquea la operación
si encuentra un grupo sin ponderación positiva.

En AWS, configura cron o EventBridge para ejecutar diariamente:

```bash
python manage.py procesar_periodos_programados
```

El comando es idempotente; activa los períodos cuya fecha llegó y cierra los vencidos.
Procesa todas las delegaciones dentro de una transacción global: si detecta rangos
superpuestos en cualquiera de ellas, no cambia ningún estado y termina con error para que
el planificador pueda detectar la ejecución fallida.
Para verificar una fecha específica en una copia de pruebas usa
`python manage.py procesar_periodos_programados --fecha AAAA-MM-DD`.

Si una instancia vencida sigue programada, primero revisa en una copia de pruebas la causa
y corrige las fechas superpuestas o cualquier otro bloqueo. Para una recuperación
excepcional, `reparar_programacion_periodo` valida la cobertura completa, fechas y conflictos
antes de iniciar todas las delegaciones con sus transiciones y auditoría habituales. Sin
`--apply` solo muestra una vista previa; especifica el ID del período, número de instancia y
cantidad esperada de delegaciones:

```bash
python manage.py reparar_programacion_periodo \
  --periodo-id ID --instancia NUMERO --delegaciones-esperadas CANTIDAD
python manage.py reparar_programacion_periodo \
  --periodo-id ID --instancia NUMERO --delegaciones-esperadas CANTIDAD --apply
```

El comando exige una programación por cada delegación registrada, solo activa instancias
íntegramente programadas cuya fecha llegó y no modifica otras instancias ni períodos base
sin programación. La fecha efectiva conserva la fecha de inicio programada. Como en un inicio
normal, puede traspasar ítems pendientes y actividades no resueltas del período cerrado
anterior. Revisa primero la vista previa y el respaldo; nunca uses `--apply` sin verificar el
período y la instancia objetivo. Confirma también en el entorno de despliegue que el proceso
diario está configurado y que los errores de ejecución llegan a una alerta operativa; esa
configuración no forma parte de este repositorio.

Al primer ingreso, el superusuario ya puede operar (no hay verificación por correo). Los permisos se siembran por migración y los roles se asignan a cada cuenta desde **Usuarios** (Cuentas de acceso) y **Roles** (interfaces propias, sin Django Admin). Una cuenta autenticada sin rol queda limitada a su perfil. Las rutas verifican los permisos en el servidor.

> Para probar los tres perfiles y los dashboards en local:
> `python manage.py crear_cuentas_demo` crea una cuenta por perfil y un superusuario con credenciales conocidas (solo desarrollo).

> Si necesitas una simulación local rápida sin servidor MySQL, usa `DB_ENGINE=sqlite`
> en el `.env`. La revisión con phpMyAdmin se hace con `DB_ENGINE=mysql`.

### 5.5 Funciones de seguridad

- Registro: solo `admin`/`superadmin` pueden crear cuentas desde `/login/registro/` (el autorregistro público está deshabilitado y no hay enlace en el login); la cuenta queda **activa de inmediato**, sin verificación por código.
- Correo de bienvenida: al crear una cuenta (desde **Usuarios → Crear cuenta** o desde Registro) se envía la contraseña generada **y un enlace** para que el usuario defina la suya.
- Recuperación: `/login/recuperar/` envía al correo un **código OTP de 6 dígitos** (15 min, un solo uso) y un **enlace con token firmado** (vigencia 30 min, un solo uso); la respuesta no confirma si el correo está registrado. El código se valida en `/login/recuperar/codigo/` y el enlace abre `/login/recuperar/<uidb64>/<token>/` para definir la nueva contraseña.
- Perfil y cambio de contraseña: `/login/perfil/`; el cambio de contraseña pide la contraseña actual y la nueva en un solo paso (sin código por correo).
- Contraseñas: mínimo 12 caracteres, mayúscula, minúscula, número y carácter especial, junto con los validadores de Django.
- HTTPS: en producción (`DEV_MODE=False` o `DJANGO_DEBUG=False`) se fuerza `SECURE_SSL_REDIRECT`, HSTS de un año, cookies `Secure` y `X-Forwarded-Proto` para Apache. No se puede degradar a HTTP desde el `.env` salvo con `ENFORCE_SECURE_PRODUCTION=False`, pensado solo para mantenimiento.
- API: `/api/login/` y recuperación aceptan solo `application/json`; rechazan formularios y orígenes cruzados. El cliente Android usa HTTPS con el hostname `34.232.97.236.sslip.io`.
- Minimización: en producción la API enmascara RUT, teléfono, dirección y correo (`API_MASK_PII=True`).
- Superficie: `/admin/` está deshabilitado por defecto y `TRACE/TRACK/CONNECT` se rechazan. Las páginas HTML y la API envían `Cache-Control: no-store`.
- Intentos de login: máximo cinco por cuenta e IP, con bloqueo de 15 minutos. Los identificadores de limitación se guardan como HMAC, no como nombre/IP concatenados.
- Sesión: expira tras **10 minutos de inactividad real**. Mientras la página está abierta y hay actividad (teclado, mouse, scroll) se envía un latido cada 2 minutos a `/login/sesion/activa/`, de modo que llenar formularios no cierra la sesión.
- Auditoría: registra eventos, usuario, fecha, hora, IP y valor antiguo/nuevo; los registros son de solo lectura en la interfaz de Auditoría.
- Permisos: la migración crea permisos `módulo.acción` (`view`, `create`, `edit`, `delete`, `manage`). Se asignan a roles y estos a cuentas desde las interfaces **Usuarios** y **Roles**.
- SweetAlert2 se sirve en las páginas Django con mensajes y confirmaciones globales.
- Para probar sin MySQL ni SMTP real: `python manage.py test --settings=sgr_project.test_settings`.

Todas las cuentas quedan operativas al crearse. Si a una cuenta le falta correo, simplemente no recibe las credenciales por correo: entrégaselas por un canal seguro desde el mensaje que muestra la interfaz al crearla.

---

## 6. Migración de datos JSON → base de datos

El comando `cargar_datos_legacy` lee los archivos históricos y los convierte en registros:

- `ficha_desempeno/data/funcionarios.json` → `Funcionario` + `ItemDesempeno`
- `agenda_colectiva/data/tubo_trabajo.json` → `Compromiso`
- `atencion_social/data/casos_sociales.json` → `CasoSocial` + `AtencionCaso`
- `configurarMetasApp/data/data.json` → `Periodo` + `ItemMeta`
- Delegaciones, evidencias, auditoría y resumen del alcalde → tablas propias

Es **idempotente**: se puede ejecutar más de una vez sin duplicar información.

La base de **juntas vecinales** se carga aparte, también de forma idempotente:
`python manage.py cargar_juntas_vecinales --archivo <planilla.xlsx>` (admite `--dry-run`,
`--limite` y `--territorio-default`). Mapea los territorios del archivo a las delegaciones
existentes y sanitiza las celdas.

## 7. Operaciones desde interfaces propias (sin Django Admin)

Desde la Evaluación Sumativa N°3 **no se usa Django Admin** para administrar el sistema:
todas las operaciones se realizan desde interfaces construidas con Django Templates,
Bootstrap, formularios Django, ORM, autenticación y permisos/grupos.

- **Mantenedores y transacciones**: cada listado incluye Crear, Buscar, Listar, Modificar y
  Eliminar, con validaciones y paginación, visibles solo según el permiso del rol.
- **Usuarios y roles**: se gestionan desde `Usuarios` (cuentas de acceso) y `Roles`
  (permisos y capacidades), no desde el panel de administración.
- El endpoint `/admin/` fue **eliminado**: el superusuario sigue existiendo y opera con las
  interfaces propias (Usuarios, Roles, Delegaciones, etc.).

## 8. Rutas de la aplicación

| Módulo | URL |
|---|---|
| Dashboard por perfil | `/dashboard/` |
| Inicio / delegaciones | `/` |
| Fichas de desempeño | `/desempeno/personal/` |
| Agenda colectiva (Kanban) | `/agenda/kanban/` |
| Casos sociales | `/social/casos/` |
| Evidencias | `/evidencias/` |
| Configurar metas | `/metas/` |
| Auditoría | `/auditoria/` |
| Calificaciones tributarias | `/calificaciones/` |
| Resumen del alcalde | `/resumen-alcalde/` |
| Registro (solo admin) | `/login/registro/` |
| Recuperación de contraseña (OTP + enlace con token) | `/login/recuperar/` |
| Mi perfil / cambio de contraseña | `/login/perfil/` |

Cada listado incluye acciones de **Crear, Editar, Eliminar y Buscar**, que solo se
muestran cuando el rol del usuario tiene el permiso correspondiente. La búsqueda funciona
de verdad: envía el parámetro `?q=` y la vista filtra con ORM (`icontains` sobre los
campos del modelo).

## 8.1 Dashboard por perfil

`/dashboard/` muestra un panel distinto según el perfil de la cuenta. El nivel se
clasifica a partir de los roles (sin cambios de esquema):

| Perfil | Roles que lo activan | Alcance |
|---|---|---|
| Administrador | superusuario, Alcalde, Administrador | Acceso total al sistema |
| Supervisor | Coordinador, Verificador | Permisos intermedios |
| Administrativo | Delegado, Funcionario | Permisos mínimos |

Cada panel arma sus tarjetas (mantenedores, transacciones y administración) a partir de
los mismos permisos que el sidebar, por lo que el comportamiento varía según el perfil
autenticado. El perfil **Administrativo** no muestra el bloque de administración
(operaciones críticas), reforzando la restricción también en el servidor mediante
`@role_permission_required`.

---

## 9. Preparación para dominio y HTTPS

La instancia ya cuenta con TLS (Let's Encrypt para `34.232.97.236.sslip.io`). En producción el código fuerza `SECURE_SSL_REDIRECT`, HSTS de un año, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE` y `SECURE_PROXY_SSL_HEADER`; el `.env` no puede degradarlo salvo con `ENFORCE_SECURE_PRODUCTION=False` durante una ventana de mantenimiento. Apache debe redirigir el puerto 80 a 443, enviar `X-Forwarded-Proto: https` y deshabilitar `TRACE`. La plantilla está en `deploy/apache-sgr-security.conf.example`.

Configura `DEV_MODE=False`, `DJANGO_DEBUG=False`, una `DJANGO_SECRET_KEY` única, `DJANGO_ALLOWED_HOSTS=34.232.97.236.sslip.io` y `DJANGO_CSRF_TRUSTED_ORIGINS=https://34.232.97.236.sslip.io`. Deja `SECURE_HSTS_PRELOAD=False` hasta validar todos los subdominios; actívalo después si el dominio es estable.

## 10. Despliegue en AWS EC2 (resumen)

```bash
sudo apt update
sudo apt install python3-venv python3-pip git mysql-server phpmyadmin
# además, para compilar mysqlclient:
sudo apt install python3-dev default-libmysqlclient-dev build-essential pkg-config

git clone https://github.com/100100110100111001101100001/muni-serena.git
cd muni-serena
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env      # ajustar credenciales y DJANGO_ALLOWED_HOSTS
python manage.py migrate
python manage.py cargar_datos_legacy
python manage.py createsuperuser      # configura correo válido; SMTP se habilita cuando esté disponible
python manage.py collectstatic --noinput
gunicorn --bind 0.0.0.0:8000 sgr_project.wsgi:application
```

Antes de habilitar cuentas para usuarios reales en EC2, configura un SMTP institucional en `.env`; sin transporte de correo, la verificación solo puede completarse por la consola del servidor y no debe usarse como flujo público. Tras instalar el certificado en Nginx, activa los flags descritos en la sección anterior; no habilites cookies seguras, redirect o HSTS mientras el sitio siga en HTTP.

Verificación con phpMyAdmin: ingresar a `http://IP_EC2/phpmyadmin`, elegir la base
`sgr_laserena` y comprobar las tablas `gestion_institucional_delegacion`,
`ficha_desempeno_funcionario`, `agenda_colectiva_compromiso`, etc., sus relaciones y sus
registros.

---

## 11. Tecnologías

- Django 5.x + ORM
- MySQL / MariaDB administrado con phpMyAdmin
- `python-dotenv` para variables de entorno
- Bootstrap 5 (local, en `static/`)
- AWS EC2 (Linux) + Gunicorn

## 12. Matriz de Resumen del Estado de Módulos

| Módulo | Estado |
|---|---|
| Login (usuario/correo + contraseña) | Operativo |
| Recuperación de contraseña (OTP + enlace con token) | Operativo |
| Dashboards por perfil (Administrador / Supervisor / Administrativo) | Operativo |
| Delegaciones | Operativo |
| Roles y permisos | Operativo |
| Usuarios (perfiles y cuentas) | Operativo |
| Ítems y metas | Operativo |
| Tipo de Atención | Operativo |
| Sub Atención | Operativo |
| Ingreso de atención ciudadana | Operativo |
| Vecinos y juntas vecinales (con base municipal) | Operativo |
| Calificaciones tributarias (HDU) | Operativo |
| Reportes / Exportar a Excel | Operativo |
| Evidencias, agenda, desempeño, resumen | Operativo (módulos complementarios) |
| Integración Android/IoT | Pendiente (planificado) |

## 13. Créditos

Proyecto integrado — Inacap La Serena, Programación Back End (TI3041).

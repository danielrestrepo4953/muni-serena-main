---
title: Bitácora de Cambios
tags:
  - sgr
  - bitacora
  - retroalimentacion
type: bitacora
---

# Bitácora de Cambios

Registro de cambios y retroalimentación propia para iterar sobre el SGR sin repetir errores.

## Checklist de errores recurrentes

- [ ] Conectividad: antes de culpar al servidor, verificar si el dispositivo tiene internet.
- [ ] Formularios: re-renderizar con errores específicos por campo, no `redirect` + mensaje genérico.
- [ ] Teléfono Chile: validar `+569XXXXXXXX` y `9XXXXXXXX`, no solo longitud/prefijo.
- [ ] Correos: mantener la identidad visual de la app (colores), no texto plano.
- [ ] Seguridad: reflejar en la UI los límites (cooldown, bloqueos) con temporizador visible.
- [ ] Git: `main` es la **única rama viva del remoto** (`develop`, `feature/*` y `sumativa2` fueron eliminadas). Trabajar y commitear sobre `main`.
- [ ] Autorización: no comparar roles por nombre; usar permisos (`role_permission_required`) y capacidades (`capability_required`).
- [ ] Memoria: al Obsidian va **solo lo que llega a producción**. Lo que se hace solo en la venv/local (cuentas de prueba, `db.sqlite3`, dependencias, pruebas sueltas) **no se documenta** aquí.

## 2026-11-16

### Integración de `rama_daniel`
- Se integró el commit de `rama_daniel`: autocompletado de beneficiarios por prefijo de RUT, asociación `CasoSocial ↔ Vecino`, sincronización de datos del caso y endpoints de sugerencias/detalle.
- Migraciones renumeradas para convivir con las de directiva/organización: `vecinosApp.0012/0013` y `atencion_social.0007–0010`.
- Se mantuvieron `tipo_solicitante`, `organizacion` y los roles de directiva; la búsqueda de casos usa `huella_rut`.
- Suite: **326 tests OK**, bandit verde.

### Despliegue a producción (integración rama_daniel)
- EC2 actualizada de `ea24422` a **`22fc4f2`**; respaldo previo `backup_sgr_20261116_160004.sql`.
- Migraciones `vecinosApp.0012/0013` y `atencion_social.0007–0010` aplicadas; `collectstatic` copió el JS de autocompletado; `sgr.service` activo.
- Verificación: `https_login=200` y `http_login=200`.

### Despliegue a producción (passkeys + HTTPS)
- HTTPS en `https://<host_produccion>` con certificado gratuito de Let’s Encrypt (`acme.sh` webroot), Apache en 443 (`sgr-ssl.conf`) y `firewalld` con `https`.
- Renovación automática: `sgr-cert-renew.timer` (systemd, diario) ejecuta `sgr-cert-renew.sh`, copia el certificado y recarga Apache.
- `webauthn` instalado en la venv; migraciones `loginApp.0009/0010` aplicadas; `collectstatic` y reinicio.
- Verificación: `https_login=200`, `http_login=200`, JS de passkey 200. Respaldos previos `backup_sgr_20261116_153301.sql` y posteriores.

### Passkeys con HTTPS gratuito (sslip.io)
- **HTTPS:** `<host_produccion>` resuelve a la IP (sslip.io). Certificado gratuito de Let’s Encrypt emitido con `acme.sh` (webroot) y Apache en 443 (`sgr-ssl.conf`); `firewalld` habilitó `https`.
- **Passkeys:** nuevo `PasskeyCredential` (migración `loginApp.0009`) y endpoints `/login/passkey/...` para registrar, listar, eliminar e iniciar sesión sin contraseña. Usa `webauthn` (gratuito) y requiere HTTPS.
- **UI:** botón “Ingresar con passkey” en el login y “Registrar passkey” en Mi perfil. En HTTP avisa que se debe usar `https://<host_produccion>`.
- **Login:** placeholder del identificador ahora “RUT o correo”; el inicio de sesión con usuario sigue funcionando.
- Renovación: script `sgr-cert-renew.sh` + cron diario que renueva con `acme.sh` y recarga Apache.
- Suite: **317 tests OK**, bandit/pip-audit verdes.

### Despliegue a producción (backlog lote 1)
- EC2 actualizada de `b31935b` a **`1d57e85`**; respaldo previo `backup_sgr_20261116_144752.sql`.
- Migración `correspondenciaApp.0003` aplicada, `collectstatic` copió 2 archivos, `sgr.service` activo.
- Verificación: `/login/` 200 y API de Open-Meteo accesible desde EC2 (200).

### Despliegue a producción (backlog lote 2)
- EC2 actualizada de `3a79f5b` a **`414367e`**; respaldo previo `backup_sgr_20261116_150527.sql`.
- Migraciones `vecinosApp.0010/0011` y `atencion_social.0006` aplicadas; `sgr.service` activo y `/login/` 200.
- Advertencia MariaDB `models.W036`: el constraint condicional de `MiembroDirectiva` no se crea en la base; la validación de roles por organización queda en modelo/formulario.

### Backlog 19 puntos — lote 2
- **Calendario (1):** nueva vista `/agenda/calendario/` con navegación mensual y compromisos por día; botón “Calendario” en el kanban.
- **Organizaciones y roles (3, 4):** nuevo `MiembroDirectiva` (junta, vecino, cargo) con migraciones `vecinosApp.0010/0011`. Un cargo no se repite entre organizaciones y cada cargo tiene un titular por junta; una persona puede tener cargos distintos en la misma organización. El formulario de junta sincroniza directiva.
- **Atención por RUT (3):** `CasoSocial` gana `tipo_solicitante` (persona natural / presidente de organización) y `organizacion` (migración `atencion_social.0006`); el formulario valida que el RUT corresponda al presidente de la organización elegida.
- Suite: **313 tests OK**, bandit verde.

### Backlog 19 puntos — cierre
- **7 (UI Android):** selector de estado y “Solo mis compromisos” en la agenda móvil; las tarjetas muestran actividades y archivos de evidencia. La subida de archivos sigue disponible por la API/web (`/api/evidencias/`).
- **11 (programación general):** nueva vista `Programación general` que aplica el mismo período y fechas a todas las delegaciones activas en un paso, evita conflictos y audita el resultado.
- **13 (passkey):** implementado con WebAuthn + HTTPS gratuito (`<host_produccion>`), registro desde Mi perfil y login sin contraseña.
- Con esto quedan cubiertos los 19 puntos del backlog; el único matiz es que la app móvil muestra y filtra evidencias, pero la subida se hace por web/API.
- Suite: **318 tests OK**, bandit verde.

### Despliegue a producción (programación general)
- EC2 actualizada a **`464975f`**; `manage.py check` OK, sin migraciones pendientes, `sgr.service` activo.
- Verificación: `https_login=200` y `http_login=200`.

### Backlog 19 puntos — lote 1
- **Kanban (5):** los encabezados de columna filtran por estado (`?estado=`) y muestran solo la columna elegida, con “Ver todos”.
- **Actividades (6):** filtro por período (`?periodo=`) en el listado.
- **Modales (12):** ancho ampliado a `min(1000px, 94vw)` para compromisos y formularios en general.
- **Login (16):** ahora acepta usuario, correo o RUT (con o sin puntos); la app Android permite identificador/RUT y muestra el placeholder correspondiente.
- **Footer (17):** correo de contacto SGR y horario de atención.
- **Atención social (19):** el select de subtipo se filtra según el tipo elegido, también al abrir el modal.
- **Resumen general (14):** filtro por trimestre para los compromisos y su total.
- **Cartas (9, 10, 18):** visibilidad por delegación, campo `compromiso` asociado (migración `correspondenciaApp.0003`), columna en el listado y vista **kanban** por estado.
- **Clima (2):** Open-Meteo (sin API key) con caché de 30 min en Inicio, usando las coordenadas de la delegación activa.
- **Android (8):** opción “Recordar usuario” con `SharedPreferences` (no guarda la contraseña).
- **API agenda (7, parcial):** `/api/tubo/` acepta `?estado=` y `?mine=1` y entrega actividades con sus evidencias; falta la UI de filtros en la app.
- Suite: **304 tests OK**, bandit verde.

#### Pendiente del backlog (requiere diseño o infraestructura)
- **1** Calendario dentro de la agenda colectiva.
- **3** Organizaciones comunitarias completas y atención como persona natural/presidente por RUT.
- **4** Roles distintos por organización (modelo de membresía por organización).
- **7 (UI)** Filtros y asociación de evidencias en la agenda Android.
- **11** Programación de períodos global para todas las delegaciones.
- **13** Passkey: bloqueado hasta habilitar HTTPS/TLS en producción.

### Tour interactivo de primer ingreso y accesibilidad
- `SecurityProfile.tour_completado` (migración `loginApp/0008`) y `mostrar_tour` en el context processor; no se muestra mientras la cuenta debe cambiar la contraseña.
- Nuevos `POST /login/tour/completado/` y `POST /login/tour/reiniciar/`; botón **Repetir tour** en Mi perfil.
- `static/js/sgr-tour.js`: 10 pasos con spotlight, popup, botones Anterior/Siguiente/Omitir, navegación Tab/←/→/Esc, foco atrapado, `aria-live`, `inert` en el fondo, `prefers-reduced-motion` y posición responsive.
- Accesibilidad general: enlace **Saltar al contenido principal**, `main` focusable y se eliminó el `<main>` anidado de Mi perfil.
- Fondo satelital más visible: blur de 2 px, velo blanco 22–40 %, zoom 3 m/px y **fondo fijo al viewport** para que la imagen siga viéndose al hacer scroll; tablas y tarjetas translúcidas; la columna Delegación sigue blanca sólida.
- Suite: **301 tests OK**.

### Fondo satelital difuminado por delegación
- `Delegacion` gana `latitud`/`longitud` (migración `0010`) y la migración `0011` geolocaliza las delegaciones existentes por nombre, con respaldo en la comuna.
- `imagen_satelital_url` / `miniatura_satelital_url` generan imágenes de **Esri World Imagery** (sin API key); si no hay coordenadas se usan las de la comuna.
- El fondo satelital difuminado se aplica al **área de contenido de la aplicación** (efecto cristalino), usando la delegación activa; la columna **Delegación** queda en blanco sólido. Se mantiene el encabezado satelital del tablero de delegación.
- Coordenadas editables en el formulario y crédito de la imagen.
- Suite: **297 tests OK**.

### Despliegue a producción (tour y fondo visible)
- EC2 actualizada de `af81b7a` a **`c52c9c2`**; respaldo previo `backup_sgr_20261116_141734.sql`.
- Migración `loginApp.0008` aplicada (`tour_completado`), `collectstatic` copió `sgr-tour.js` y el CSS, `sgr.service` activo.
- Verificación: `/login/` 200, `/static/js/sgr-tour.js` 200 y estilos del tour presentes en el CSS público.
- Ajuste posterior en **`2eea6ea`**: fondo satelital fijo al viewport (`background-attachment: fixed`), blur de 2 px y velo 22–40 % para que la imagen siga visible al hacer scroll; `collectstatic`, reinicio y `/login/` 200.

### Despliegue a producción (fondo satelital)
- EC2 actualizada de `7940be9` a **`4f93190`**; respaldo previo `backup_sgr_20261116_134843.sql` (1.4 MB).
- Migraciones `gestion_institucional.0010` y `0011` aplicadas; delegaciones existentes geolocalizadas por nombre (Avenida del Mar, Centro, Costanera, Perales, Juan Pablo II, etc.).
- `collectstatic` copió el CSS actualizado, `sgr.service` activo, `/login/` 200 e imagen satelital de Esri 200.
- Ajuste posterior en **`1d6a6a3`**: la imagen pasa al fondo cristalino del área de contenido y la columna Delegación queda blanca sólida; `collectstatic`, reinicio y `/login/` 200.

### Despliegue a producción
- EC2 `/var/www/muni-serena` actualizada de `13df6ca` a **`fb1b223`** con `git pull --ff-only`; respaldo previo `backup_sgr_20261116_132248.sql` (1.4 MB).
- `manage.py check` sin issues, `migrate` sin migraciones pendientes y `collectstatic` copió `sgr-session-keepalive.js`.
- `systemctl restart sgr.service` → activo. Verificación: `/login/` 200 local y público; `/static/js/sgr-session-keepalive.js` 200.

### Búsqueda inteligente (nombre, RUT y código)
- Nuevo `sgr_project/busqueda.py`: detecta RUT con o sin puntos (y busca por los hashes ciegos en todos sus formatos), códigos `COMP-`, `ACT-`, `EVI-`, `CTA-` y filtros de texto parcial.
- `buscar_global` ahora cubre delegaciones, funcionarios, casos sociales, compromisos, vecinos, evidencias, actividades, cartas, usuarios, juntas vecinales y atenciones ciudadanas; respeta el aislamiento por delegación y solo muestra módulos con permiso.
- Los listados de vecinos, casos sociales, juntas y fichas de desempeño también buscan por RUT/código; juntas suma número de personalidad jurídica y registro.
- Placeholder y ayuda de la búsqueda actualizados. Suite: **293 tests OK**.

### Recuperación de contraseña vuelve a pedir código OTP
- **Web:** `/login/recuperar/` ahora envía un **código de 6 dígitos** (15 min, un solo uso) además del enlace con token. El código se valida en `/login/recuperar/codigo/`; si es correcto, redirige al formulario de nueva contraseña con token firmado. Reenvío en `/login/recuperar/reenviar-codigo/` con cooldown de 60 s.
- **API:** nuevo `POST /api/password-reset/verify/` (`email` + `code`) que valida el OTP y devuelve `uid` y `token` para `/api/password-reset/confirm/`. El correo de la API incluye el código, el enlace de apertura y el Deep Link.
- **Android:** nueva pantalla `VerificarCodigoRecuperacion` (código → token → `ResetPasswordActivity`); `ResetPasswordActivity` acepta `uid`/`token` por extras además del Deep Link.
- `emitir_codigo` acepta `enlaces` para adjuntar el código y los enlaces en el mismo correo; se eliminaron los envíos solo-enlace (`enviar_correo_recuperacion`, `enviar_correo_recuperacion_android`).
- Documentación actualizada: `README.md`, `NOTAS.md`, `docs/Documento-Tecnico-Sumativa3.md`, `docs/auditoria-eval3.md`, [[apiApp]] y este vault.
- Suite: **202 tests OK** (nuevo test del OTP de recuperación web y del endpoint API de verificación).

### Inactividad real de sesión (10 minutos sin interacción)
- El middleware `SessionIdleTimeoutMiddleware` ya medía desde `last_activity`; el problema era que llenar un formulario no genera peticiones, así que la sesión vencía igual a los 10 minutos de tener la página abierta.
- Nuevo endpoint `GET /login/sesion/activa/` (`mantener_sesion`) que renueva `last_activity`.
- Nuevo `static/js/sgr-session-keepalive.js`: escucha teclado, mouse, scroll, touch e input; si hubo actividad envía un latido cada 2 minutos. Sin actividad no envía nada, por lo que el cierre a los 10 minutos se mantiene.
- El mensaje de cierre ahora calcula los minutos desde `SESSION_IDLE_TIMEOUT`.

### Campos numéricos, texto y texto sugerido
- Nuevo `sgr_project/forms.py` (`SgrFormMixin`, `SgrForm`, `SgrModelForm`, `aplicar_texto_sugerido`): todos los formularios reciben **placeholder** (texto sugerido), `inputmode`/`type` según el campo (numérico, decimal, correo, teléfono) y mantienen la etiqueta visible sobre el campo.
- Nuevo validador `validar_telefono` (móvil/fijo chileno con +56 opcional y separadores) aplicado a vecinos, juntas, casos sociales y cartas.
- Validadores de coherencia añadidos a textos que no los tenían (servicio social, motivo de reconocimiento, cargo de respaldo, estatus/pronunciamiento de cartas, comuna).
- La secuencia de evento de calificaciones ahora exige solo dígitos; los campos numéricos de Django siguen rechazando texto en el servidor.
- Suite: **204 tests OK**.

### Integración con `main` y CI verde
- Se rebasó el cambio sobre los 50 commits nuevos del remoto (overhaul de períodos, drag & drop del kanban, directivos de juntas). En los módulos que ya habían sido reimplementados se conservó la versión del remoto y se reaplicaron encima los cambios de acceso y formularios.
- El kanban ahora mueve el compromiso a cualquier etapa (incluido retroceder) y registra el historial; el test de `loginApp` se alineó a esa regla.
- Se corrigieron los tests que ya venían en rojo en `origin/main`: la aprobación de actividades exige evidencia y el cierre de un compromiso exige que el responsable tenga ficha de desempeño.
- Gate de producción: **286 tests OK**, `pip-audit` sin vulnerabilidades y `bandit` en verde.

### Puntos Clave con aprobación RF/RNF
- [[Puntos Clave]] ahora tiene aprobación explícita (✅ Aprobado / 🟡 Parcial / ❌ Brecha / ⚪ No verificable) para los puntos de funcionamiento, los **38 RF**, los **18 RNF**, las **reglas operativas**, la **pauta Sumativa 3**, la **rúbrica de análisis y diseño** y los **hallazgos de seguridad SEC-01 a SEC-21**.
- Resumen: RF 16 aprobados, 20 parciales y 2 brechas (RF-014 y RF-020); RNF 2 aprobados, 13 parciales, 2 brechas (RNF-006 y RNF-010) y 1 no verificable (RNF-012).

## 2026-11-02

### Tubo de cartas, calendario trimestral, evidencias por origen y API móvil
- **Evidencias por origen:** `Evidencia` gana `origen` (`movil`/`escritorio`) y `compromiso` (vinculado al tubo). El móvil solo acepta fotos; el escritorio acepta fotos o documentos (Word/PDF/Excel). Formulario y dropzone validan según origen.
- **Verificador en el tubo:** el rol `Verificador` recibe `agenda.view`; el kanban/tabla muestran las evidencias vinculadas a cada compromiso y permiten validarlas desde ahí.
- **Reasignación de compromisos:** capacidad `reasigna_compromisos` (delegado para arriba); cambia el responsable sin retroceder etapas y respetando el aislamiento por delegación.
- **Vista en tabla:** alternador kanban/tabla en el tubo (`?vista=tabla`).
- **Tubo de cartas (`correspondenciaApp`):** cartas de oficina de partes dirigidas a la Alcaldesa, acceso delegado para arriba y plazo de 15 días con indicador de vencimiento.
- **Calendario trimestral (`calendarioApp`):** `Trimestre` + `Compromiso.trimestre`; al cerrar un trimestre los compromisos no realizados se arrastran al siguiente.
- **API móvil (`apiApp`):** endpoints JSON de login, tubo, subida de evidencia y validación (sesión + CSRF, sin DRF).
- Migraciones nuevas: `correspondenciaApp.0001`, `calendarioApp.0001`, `agenda_colectiva.0007`, `evidenciasApp.0008`, `rolCRUDApp.0017` (capacidades) y `rolCRUDApp.0018` (permisos `cartas`/`calendario`).
- `crear_roles_base` actualiza Alcalde/Administrador/Coordinador/Delegado con los nuevos permisos y capacidades; `Verificador` gana `agenda.view`.
- Suite: **164 tests OK**.

### Calificaciones Tributarias (HDU) + alineación SGR + Django Admin fuera
- **Nuevo módulo `calificacionesApp`** (HDU_Inacap): mantenedor con filtros por mercado
  (Acciones/CFI/Fondos mutuos), origen y período comercial; **ingreso manual de montos y factores**
  (con cálculo de factores desde montos); **carga masiva CSV** con previsualización y validación
  previa; datos **locales** del corredor (no alteran Bolsa) y **log** de altas/modificaciones/borrados.
- **Validación HDU**: la suma de los factores 8 al 16 no puede superar 1 (modelo, formulario y CSV).
- **Alineación SGR** (`Guia_Proyecto_Software_SGR_Alumnos.pdf`): semáforo contra la **meta esperada al
  día** (verde ≥ esperado; ámbar 60 %–esperado; rojo < 60 %), tope ponderado **150 %** configurable
  (`Periodo.maximo_computable`) y `Actividad.codigo` **único e inmutable** (`ACT-XXXXXXXX`). Los
  **períodos cerrados** bloquean actividades y compromisos.
- **Auditoría**: `registrar_evento` guarda **valor antiguo/nuevo** (cambio de estado y validación de evidencia).
- **Django Admin eliminado**: se quitó `path('admin/')` y los enlaces `/admin/` residuales. El
  **superusuario sigue existiendo** y opera por las interfaces propias (Usuarios, Roles, etc.).
- **Base de juntas vecinales**: `JuntaVecinal` gana `socios_activos`, `fecha_constitucion`,
  `fecha_inscripcion` y `numero_registro_directorio`; el comando idempotente
  `cargar_juntas_vecinales` cargó **2.709 juntas** desde la planilla municipal (territorios
  mapeados a las 6 delegaciones; **22 sin territorio** quedaron en `Centro`). Sanitiza celdas
  (controles/espacios) y no duplica al reejecutar.
- **Coherencia roles × módulos**: comando `matriz_roles` y tests que verifican que cada módulo
  tiene sus permisos y que Alcalde/Administrador cubren todo mientras los roles operativos
  mantienen sus restricciones (sin `usuarios.*`/`roles.*`). Se reforzaron Delegado
  (`juntas.*`, `evidencias.view`, `resumen.view`), Funcionario (`juntas.view`, `actividades.view/create`)
  y Verificador (`actividades.view`, `reportes.view`).
- **Migraciones**: `calificacionesApp.0001`, `configurarMetasApp.0006`, `ficha_desempeno.0008`,
  `vecinosApp.0006`, `rolCRUDApp.0019_seed_calificaciones`. Suite: **174 tests OK**.

## 2026-11-01

### Despliegue a producción del inicio por rol + juntas vecinales
- La instancia EC2 estaba en `cc2f8ee`; se desplegó `92536b6` (Inicio con panel por rol —Alcalde y Coordinador comparten panel—, compromisos sin retroceso de etapas y módulo de **Juntas Vecinales**).
- Flujo aplicado: backup `mysqldump` (`backup_sgr_20261101_012255.sql`, 662 KB) + `git rev-parse HEAD` de rollback → `git pull origin main` → `check` → `migrate` → `collectstatic` → `systemctl restart sgr.service`.
- Migraciones aplicadas: `atencion_social.0004`, `gestion_institucional.0009`, `loginApp.0007`, `rolCRUDApp.0015_seed_actividades`, `rolCRUDApp.0016_seed_juntas`, `vecinosApp.0005`.
- Verificación: `/login/` **200**, rutas protegidas **302** (redirigen a login) y estáticos **200** (`staticfiles/` servido por Apache).

### Los roles quedan afectados por los módulos nuevos
- Los 10 permisos nuevos (`actividades.*` y `juntas.*`) estaban en el catálogo (**76 permisos**) pero **ningún rol los tenía**. Se ejecutó `crear_roles_base` en producción: **Alcalde y Administrador +10** (quedan con los 76) y **Funcionario +2**.
- `Alcalde` había quedado con `tipo_rol='user'` en la instancia; se alineó a **`admin`** (definición canónica de `crear_roles_base`) para que `es_vision_global()` le dé visión total.
- **Trampa:** `crear_roles_base` solo fija `tipo_rol` **al crear** el rol (`get_or_create` con `defaults`); en roles ya existentes no lo corrige. Hay que alinearlo aparte.

### Fichas de desempeño ligadas a las cuentas de acceso
- `vincular_funcionarios` creó **15 fichas** (una por cuenta no superusuario) y las dejó enlazadas; las **43 fichas existentes no se tocaron** (dry-run previo: creadas 15, enlazadas 0, actualizadas 0). Habilita el select de funcionarios del módulo de actividades.
- Las fichas creadas quedaron con `pk` 45–59 (reversibles si se necesitan quitar).

## 2026-10-23

### Correcciones del listado `Tareas.txt` (25 puntos) + seguridad y estrés
- **Identidad de cuentas (puntos 5, 13, 14):** `Compromiso.responsable` pasó de `Funcionario` a
  **cuenta de usuario** (`AUTH_USER_MODEL`); migración con backfill por nombre (los valores
  viejos eran claves de `Funcionario`, no se reutilizan). `Funcionario.cuenta` enlaza la ficha
  con la cuenta para mostrar su **rol**. `CuentaForm` ahora **exige delegación** (salvo Alcalde).
- **Agenda colectiva (puntos 2, 3, 6, 18, 19, 20, 21, 22, 24):** `Compromiso` gana `area_apoyo`
  (FK a `ItemMeta`), `caso_social` y `actividad` (orígenes opcionales); nuevo modelo
  `CompromisoAvance` para **observaciones de avance** al cambiar de estado; sección de
  **próximos a vencer**; vista y plantilla de **resumen colectivo** (`/agenda/resumen/`, antes
  huérfana); modelo `Reconocimiento` (felicitaciones/penalizaciones).
- **Actividades y evidencias (puntos 1, 7, 15, 16, 17, 23):** nuevo modelo `Actividad` con
  **CRUD completo** (`/desempeno/actividades/`); `Evidencia` gana `observacion`, `validado_por`
  y `validado_en`, con **bandeja de pendientes** para el verificador; rol `Funcionario` ahora
  tiene `evidencias.view/create`. Cumplimiento **ponderado** por ítem y promedio por delegación.
- **Metas/períodos/catálogos/roles (puntos 8–12):** `Periodo` gana fechas, estado, umbral
  mínimo, máximo computable y umbrales de semáforo (días restantes **dinámicos**); se elimina el
  **rebalanceo automático** de ponderaciones (ahora deben sumar 100 o se muestra error);
  `rol.items` (M2M a `ItemMeta`) permite **asignar ítems a roles**; nuevo catálogo
  `ActividadServicio` (`/catalogos/actividades-servicios/`).
- **Meta esperada al día (punto 25):** ya no está fija en 46/91; se deriva del período vigente
  (`periodo_vigente()`), con las constantes como respaldo.
- **Búsqueda sin recargar (punto 4):** el listado de cuentas devuelve solo el fragmento de tabla
  (`_cuentas_tabla.html`) por AJAX y `static/js/sgr-ajax-search.js` lo inyecta sin recargar.

### Seguridad
- **Aislamiento por delegación** aplicado en `atencion_social` (nuevo `CasoSocial.delegacion` +
  `creado_por`), `reportesApp`, `resumenAlcaldeApp`, `dashboardApp`, `usuariosCRUDApp` y
  `validar_evidencia` (IDOR).
- **Inyección de fórmulas (CWE-1236)** neutralizada en `sgr_project/exportar.sanear_celda` y en
  la exportación de reportes.
- **Uploads:** `EvidenciaUploadForm` valida el **contenido real** con Pillow, no solo la extensión.
- **Configuración:** `SESSION_COOKIE_SECURE`/`CSRF_COOKIE_SECURE`/`SECURE_SSL_REDIRECT`/HSTS se
  activan por defecto cuando `DEV_MODE=False` (anulables por entorno); `Django>=5.1` (se usa
  `LoginRequiredMiddleware`) y `Pillow` agregados a `requirements.txt`.
- Tests nuevos: `rolCRUDApp`, aislamiento por delegación, saneamiento de export/upload, ajuste
  de HTTPS y regresión del kanban sin responsable. Suite: **126 tests OK**.

### Pruebas de estrés (Locust)
- `scripts/locustfile.py` ampliado (login con CSRF + módulos y exportaciones pesadas; modo
  anónimo con `SGR_LOGIN=0`).
- Resultados locales y en EC2 en `docs/pruebas-estres-sgr.md`. Hallazgos: 500 en
  `/agenda/kanban/` por encadenar `responsable.username` con `responsable=None`
  (**corregido**), `database is locked` de SQLite bajo escritura concurrente (no aplica a
  MariaDB) y **0 % de errores en EC2** (134 reqs, prom. 418 ms).

### Editar un período ya no revienta los ítems ni la auditoría
- `_guardar_periodo` hacía `periodo.items.all().delete()` + `bulk_create` en **cada** guardado:
  registraba una "Eliminación ítem de meta" por ítem (ruido en auditoría) y destruía la
  identidad de los `ItemMeta` —referenciados por `Compromiso.area_apoyo` (SET_NULL) y por el
  M2M `rol.items`—. Ahora se hace **upsert por ítem** (id oculto en el formset, `transaction.atomic`)
  y solo se escribe/crea/elimina lo que realmente cambia.

## 2026-10-22

### Dashboards por perfil (Administrador / Supervisor / Administrativo)
- Nueva app `dashboardApp` (sin modelos) con la vista `dashboard` y la ruta `/dashboard/`.
- El nivel del perfil se deduce de los roles **sin cambios de esquema**: superusuario/Alcalde/Administrador → *administrador*; Coordinador/Verificador → *supervisor*; Delegado/Funcionario → *administrativo*.
- El panel arma sus tarjetas (mantenedores, transacciones, administración) con los mismos permisos que el sidebar; el perfil *administrativo* no muestra el bloque de administración (operaciones críticas). Enlace **Dashboard** en el sidebar y botón "Ir al dashboard" en Mi perfil.
- Se mantiene el landing en `/login/perfil/` (no se tocó el flujo de login). Comando `crear_cuentas_demo` (solo desarrollo) crea una cuenta por perfil + superusuario con credenciales conocidas.

### Recuperación de contraseña con enlace + token
- Se reemplazó el código OTP de la recuperación por un **enlace con token firmado** (`loginApp/tokens.py`; `PASSWORD_RESET_TIMEOUT` = 30 min; un solo uso: se invalida al cambiar la contraseña o al reactivar la cuenta).
- Rutas: `/login/recuperar/` (envía enlace) y `/login/recuperar/<uidb64>/<token>/` (nueva contraseña). Se eliminaron `/login/recuperar/codigo/` y `/login/recuperar/nueva/`.
- El OTP se mantiene para verificación de correo y cambio de contraseña autenticado. Tests de recuperación reescritos (suite 98 tests OK).

### Documentación
- README y NOTAS actualizados (las operaciones ya no pasan por Django Admin) y `docs/Documento-Tecnico-Sumativa3.md` como base del documento técnico.

## 2026-10-16

### Formularios en popup (modal) en todo el sistema
- Se agregó una infraestructura de modal reutilizable:
  - `sgr_project/modal.py` (`es_peticion_ajax`, `guardado_ok`, `respuesta_formulario`): las vistas devuelven **JSON `{redirect}`** al guardar por modal, el formulario con **200** al abrir (GET) y **400** con los errores por campo si la validación falla.
  - `templates/partials/modal_form.html` (shell único `#sgrModalForm` en `base.html`), `partials/form_fields.html` (campos+errores) y `partials/modal_form_body.html` (cuerpo genérico).
  - `static/js/sgr-modal-form.js`: abre el modal desde `[data-modal-url]`, envía por `fetch`, sigue el `redirect` o inyecta los errores; emite `sgr:modal-cargado` para reiniciar los scripts del formulario.
- Los formularios de crear/editar de **delegaciones, vecinos, catálogos, metas, usuarios, cuentas, roles, evidencias y desempeño** ahora se abren en modal desde su listado (antes eran páginas o formularios inline). Los botones de "crear/editar" pasaron de `<a href>` a `<button data-modal-url>`.
- Se conserva la página completa como *fallback* (sin JS) y se dejó el modal del agenda como estaba.
- Scripts por-formulario reinicializables: `sgr-permisos.js` (guardas `data-bj-ready`), `sgr-password-toggle.js`, `sgr-evidencia-dropzone.js` y `sgr-metas-form.js` escuchan `sgr:modal-cargado`.
- Ver [[Arquitectura]] y [[evidenciasApp]].

### Subida de evidencias — asignación automática al perfil que ingresa
- `Evidencia` ahora tiene `subido_por` (FK a la cuenta) y `subido_en` (fecha/hora de subida automática, `default=timezone.now, editable=False`). Migración `evidenciasApp/0005`.
- El campo `responsable` ya **no** se escribe a mano: se asigna con `nombre_de_usuario(request.user)` (`sgr_project/utils.py`), o sea el nombre del perfil con el que se ingresó. `fecha` sigue siendo automática (`timezone.localdate`, `editable=False`).
- `EvidenciaUploadForm` ya no pide `responsable`; el título exige mínimo 3 caracteres y texto coherente.

### Validación de nombres coherentes (anti "caracteres al azar")
- `sgr_project/validators.py`: `validar_nombre` ahora, además del conjunto de caracteres, aplica una heurística que rechaza cadenas tipo `asdf qwer`, `qwerty`, `zxcvb`, `qwrtz` (vocal por palabra, proporción de vocales ≥ 25% en palabras de 4+ letras, sin 4+ consonantes seguidas, sin 3+ repetidas y lista de "machaque" de teclado). Nuevo `validar_texto_coherente` para títulos/nombres de catálogo.
- Se aplica a: nombres/apellidos de usuario, funcionarios, encargados de delegación, `Vecino.nombre`, `CasoSocial.nombre_vecino`, `Compromiso.vecino`, y a los títulos/nombres de catálogo (tipo/sub atención, período/ítem de meta, ítem de desempeño, rol, `Evidencia.titulo`).

### Publicación y despliegue
- Ramas: `main` sigue siendo la única rama viva (producción).
- La llave PEM (`<llave_privada>.pem`) ahora también está en la PC Windows (Remii), así que el **despliegue a EC2 se puede hacer desde Windows**, no solo desde weedw. Ver [[Despliegue]] y [[Entornos de trabajo]].

### Retroalimentación / aprendizajes
- Los *validators* de Django **sí** generan migraciones `AlterField` (el campo se descompone con `validators`): hay que correr `makemigrations` al cambiarlos, aunque no toquen la base.
- Un `<input>`/`<script>` insertado con `innerHTML` **no ejecuta** su script: toda la lógica de formularios del modal (permisos, dropzone, ítems de metas) vive en archivos `.js` que escuchan `sgr:modal-cargado`.
- Al agregar `auto_now_add=True` en un `makemigrations` interactivo, Django pregunta por el valor de las filas existentes. Se usó `default=timezone.now` para evitar el prompt.
- Se destrabaron 2 tests de `loginApp` que fallaban en `main`: tras el cambio de "alcance por delegación" (2026-10-14) la cuenta de prueba no tenía `security_profile.delegacion`, por lo que la creación/cambio de estado de un compromiso fallaba en modo *fail-closed*. Se fija la delegación en el test. La auditoría de esos eventos la hace la señal `post_save` de `auditoriaApp`, no la vista.

## 2026-10-14

### Sincronización de rama y entornos
- El clon local estaba en `sumativa2` con mucho trabajo sin commitear (app `mantenedores/`, `docs/`, marca). Se respaldó en la rama local **`wip-local-sumativa2`** antes de pasar a **`main`**.
- Al hacer `git fetch` se confirmó que el remoto borró `develop`, `feature/agenda-colectiva`, `feature/estudiante2-analisis`, `feature/gestion-territorial` y `sumativa2`: **solo queda `main`**.
- El venv de Windows se completó con `cryptography`, `argon2-cffi` y `openpyxl` (faltaban). `mysqlclient` y `gunicorn` son solo para Linux/producción.
- El `db.sqlite3` local era inconsistente con las migraciones de `main` (registros sin tablas). Se respaldó como `db.sqlite3.bak-sumativa2` y se recreó con `migrate`.
- Detalle de máquinas y comandos en [[Entornos de trabajo]].

### Agenda colectiva — visión independiente por delegación
- El kanban ahora **filtra por la delegación de la cuenta**:
  - **Delegado** (cuenta con `SecurityProfile.delegacion`): ve **solo** los compromisos de su municipio.
  - **Alcalde / Administrador** (`tipo_rol=admin`) o **superusuario**: **visión global** (todas las delegaciones).
  - Delegado **sin delegación** asignada: **no ve ninguno** (fail-closed; no se asume visión total por dato faltante).
- **Qué es "visión global":** capacidad de **supervisión** (ver todos los tableros/delegaciones), **no** acceso a datos sensibles ni a cuentas/contraseñas. El login mantiene su control (correo verificado, OTP, bloqueos) y los permisos por módulo siguen aplicándose.
- El alcance aplica también a las acciones: al **crear** el territorio queda limitado a su delegación, y **cambiar estado** / **eliminar** solo operan sobre compromisos de su municipio (antes cualquier cuenta podía tocar cualquier compromiso por ID).
- Helpers nuevos en `loginApp/security.py`: `delegacion_de(user)` y `es_vision_global(user)` (esta última exige rol `tipo_rol='admin'` o superusuario).
- En el tablero se muestra un badge con el alcance ("Viendo solo: …" / "Visión total").
- Ver [[agenda_colectiva]].

### Evidencias — fecha registrada automáticamente
- `Evidencia.fecha` pasó a `DateField(default=timezone.localdate, editable=False)`: se registra **sola** al subir (fecha del servidor).
- Se quitó el input de fecha del formulario y del `dashboard`. Migración `evidenciasApp/0004_alter_evidencia_fecha`.
- Ver [[evidenciasApp]].

### Verificación
- `manage.py check` sin issues; `migrate` aplicó todo (incluida `evidenciasApp.0004`).
- Prueba funcional con delegados y alcalde: delegado "Avenida del Mar" ve 1, delegado "Centro" ve 2, delegado sin delegación ve 0, alcalde ve 4 (todas). Formulario: delegado 1 opción de territorio, sin delegación 0, alcalde las 6. Evidencia creada sin fecha de usuario → se guardó con la fecha de hoy.

### Retroalimentación / aprendizajes
- `get_or_create(user=...)` deja cacheada la relación inversa **en memoria**: al probar `user.security_profile` en un script hay que releer el usuario desde la BD (las requests reales sí lo hacen). Un falso positivo de este tipo hizo parecer que el filtro no funcionaba.
- El proyecto autoriza por permisos/capacidades, no por nombre de rol ni por `tipo_rol` en las vistas; el alcance por delegación es lo primero que usa `security_profile.delegacion`.

### Delegación obligatoria para toda la escala de trabajadores (excepto el Alcalde)
- `ficha_desempeno.Funcionario`: `delegacion` pasó a `null=True, blank=True` + `clean()` exige delegación salvo que el `cargo` sea Alcalde/Alcaldesa. Migración `ficha_desempeno/0003`.
- `usuariosCRUDApp.usuario`: misma regla, según su **cargo** (`rol`). Migración `usuariosCRUDApp/0010`.
- Helpers nuevos en `sgr_project/validators.py`: `normalizar_texto()` y `es_cargo_alcalde()` (compara sin acentos ni mayúsculas).
- `UsuarioForm.delegacion` pasó a `required=False` (la regla la aplica el modelo); las plantillas muestran "Sin delegación (Alcalde)" cuando va vacía.
- Verificación: Alcalde/Alcaldesa sin delegación → válido; trabajador sin delegación → rechazado (campo `delegacion`); trabajador con delegación → válido.
- Ver [[ficha_desempeno]] y [[usuariosCRUDApp]].

### Iconos web con la identidad institucional
- Todos los **Bootstrap Icons** usan el rojo institucional (`--sgr-red #b80003`) por defecto.
- Dentro de botones rellenos, `badge` y `alert` heredan el color del texto para no perder contraste.
- Regla en `static/css/sgr-theme.css` (se carga después de `bootstrap-icons.css`, por lo que aplica).
- Botones de acción `btn-outline-primary` (editar, gestionar permisos, agregar ítem): Bootstrap 5.3 los trae con **azul fijo** (`#0d6efd`) y el tema no los pisaba; ahora usan el rojo institucional.

### Regla de publicación: tests verdes → commit + push directo
- Se creó el **mod** `publicar-verde` (`~/.commandcode/mods/publicar-verde.ts`) con el comando `/publicar [mensaje]`: corre los tests de la venv (`manage.py test --settings sgr_project.test_settings`) y, **solo si pasan**, hace `git add -A`, commit y `git push origin main`. Si fallan, **no toca git**.
- Se creó la **skill** `publicar-verde` (`~/.commandcode/skills/publicar-verde/SKILL.md`) con la misma regla paso a paso, para que cualquier agente la siga cuando se pida "publicar" / "subir a producción".
- **Regla dura:** `main` es producción; nunca se publica con tests en rojo. El push usa el credential helper del sistema (nunca un token en archivos).
- Nota: `.commandcode/` está en `.gitignore`, así que el mod y la skill viven en la carpeta personal de Command Code y no se versionan en el repo.

### Producción (EC2) no refleja los cambios hasta desplegar
- El sitio se ve **por la IP** (`<host_produccion>`) es **producción en EC2**. Los commits ya están en GitHub, pero la instancia no los tiene: falta `git pull` + `collectstatic` + `systemctl restart sgr.service`.
- En producción los estáticos los sirve **Apache desde `staticfiles/`**, por eso un cambio de CSS/iconos **no aparece** hasta correr `collectstatic`.
- En la PC **Windows no está la llave PEM** (vive en la máquina Linux de weedw); desde Windows solo se puede commitear/pushear. El despliegue lo hace quien tenga la llave. Ver [[Despliegue]].

## 2026-10-13

### IoT — recuperación de contraseña
- [[iotAppAndroid]]: se agregó pre-chequeo de red con `NetworkMonitor` en las pantallas de recuperación. Sin internet muestra "Sin conexión" en lugar de culpar al servidor EC2.
- [[iotBackendEc2]]: `solicitar_recuperacion.php` envía un correo HTML con los colores de la app; código con dígitos separados.

### Verificación de correo — timer de reenvío
- [[loginApp]]: la vista `verificar_correo` calcula los segundos restantes del cooldown de reenvío (`OTP_RESEND_DELAY` de 60s).
- `security_form.html` deshabilita "Reenviar código" y muestra contador regresivo.

### Retroalimentación / aprendizajes
- "No se pudo conectar con el servidor EC2" no siempre es el backend: primero verificar el internet del dispositivo.
- Los límites de seguridad deben verse en la UI (contador visible), no solo en backend.

## 2026-10-12

### Delegación de poderes del Alcalde
- [[rolCRUDApp]]: el rol `Alcalde` (`tipo_rol=admin`) mantiene todos los permisos y capacidades.
- [[loginApp]]: se agregó `SecurityProfile.delegacion` (FK a `Delegacion`) para ligar cada cuenta a un territorio.
- [[usuariosCRUDApp]]: `CuentaForm` asigna rol + delegación y registra `asignado_por`.

### Validaciones del compromiso vecinal
- [[agenda_colectiva]]: al crear un compromiso inválido, la vista re-renderiza el tablero con el modal abierto y muestra errores por campo.
- Se corrigió la validación de teléfono (móvil chileno) y se aplicó `validar_nombre` al campo vecino.

### Retroalimentación / aprendizajes
- No perder los errores de campo con `redirect` + `messages.error` genérico.
- Registrar cada cambio aquí mantiene la [[INICIO|memoria en grafos]] actualizada.

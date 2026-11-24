# Documento Técnico — SGR La Serena (Evaluación Sumativa N°3)

Programación Back End (TI3041) — Inacap La Serena.
Sistema de Gestión de Requerimientos de la Ilustre Municipalidad de La Serena.

> Documento técnico de la Evaluación Sumativa 3. Incluye las evidencias de interfaces
> (capturas tomadas de la aplicación), el flujo de autenticación, la estructura de roles,
> el modelo de datos y las evidencias de despliegue.

---

## 1. Descripción del proyecto

### 1.1 Objetivo
Evolucionar la aplicación Django construida en las evaluaciones anteriores a un entorno
más cercano a producción: **eliminar la dependencia de Django Admin** para la gestión y
trasladar todas las operaciones a **interfaces propias con Django Templates**, incorporando
**autenticación y autorización por perfiles**, **dashboards diferenciados** y
**recuperación de contraseña por correo**.

### 1.2 Problemática abordada
La Municipalidad de La Serena gestiona requerimientos y atenciones territoriales de forma
descentralizada (delegaciones). Se necesita una plataforma web donde distintos funcionarios,
con distintos niveles de responsabilidad, registren y consulten información según su
territorio y su perfil, sin exponer datos fuera de su ámbito y sin depender del panel técnico
de Django.

### 1.3 Funcionalidades desarrolladas
- Autenticación propia (usuario o correo + contraseña), con verificación de correo por OTP.
- Recuperación de contraseña por **código OTP de 6 dígitos** y **enlace con token** enviados al correo.
- Autorización por **roles y permisos** (`módulo.acción`) validada en el servidor.
- **Dashboards por perfil** (Administrador / Supervisor / Administrativo).
- Mantenedores CRUD completos (Delegaciones, Desempeño, Actividades, Agenda, Atención social,
  Evidencias, Metas, Catálogos, Vecinos, Juntas vecinales, Cartas, Calendario, Usuarios, Roles)
  con búsqueda, paginación y validaciones.
- Transacciones operacionales (Ingreso de atención ciudadana, Registro de actividades, Tubo de
  trabajo, Tubo de cartas) con dos o más entidades relacionadas.
- Auditoría de eventos, reportes y exportación a Excel.
- API JSON para la app móvil (login, tubo, subida y validación de evidencias).
- Mantenedor de **Calificaciones Tributarias** (HDU): montos y factores, carga masiva CSV con
  previsualización, validación de factores y datos locales del corredor.

---

## 2. Seguridad

### 2.1 Estructura de roles
Los roles se administran desde la interfaz **Roles** (no desde Django Admin). Roles base:

| Rol | Tipo | Nivel de dashboard |
|---|---|---|
| Alcalde | admin | Administrador |
| Administrador | admin | Administrador |
| Coordinador | user | Supervisor |
| Verificador | user | Supervisor |
| Delegado | user | Administrativo |
| Funcionario | user | Administrativo |

### 2.2 Permisos implementados
Cada módulo expone permisos `módulo.acción`: `view`, `create`, `edit`, `delete` y `manage`
(este último expande a todos). Los permisos se agrupan por módulo, se asignan a los roles y
los roles a las cuentas. Las vistas se protegen con `@role_permission_required('módulo.acción')`
y `@login_required`; el sidebar y los botones se ocultan según el permiso (defensa en UI +
defensa en servidor). Además hay capacidades especiales (`valida_evidencias`,
`abrir_periodos`, `consultar_auditoria`, `reasigna_compromisos`, `gestiona_trimestres`).

### 2.3 Flujo de autenticación
1. **Login** (`/login/`): usuario o correo + contraseña. Tras validar, si el correo no está
   verificado se envía un OTP y se redirige a verificarlo. Máximo 5 intentos por cuenta e IP
   (bloqueo 15 min).
2. **Verificación de correo**: OTP de 6 dígitos (15 min, un solo uso).
3. **Sesión**: la cuenta sin rol queda limitada a su perfil; las rutas verifican permisos.
4. **Recuperación de contraseña**: `/login/recuperar/` envía un **código OTP de 6 dígitos**
   (15 min, un solo uso) y un **enlace con token firmado** (`/login/recuperar/<uidb64>/<token>/`,
   vigencia 30 min, un solo uso). El código se valida en `/login/recuperar/codigo/`. El enlace se
   invalida al cambiar la contraseña o al reactivar la cuenta. La respuesta no revela si el correo existe.
5. **Cambio de contraseña autenticado** (`/login/perfil/contrasena/`): exige contraseña actual
   y un OTP por correo.
6. **Cierre de sesión** (`/login/logout/`, POST).

### 2.4 Dashboards por perfil
El panel de inicio (`/`) clasifica la cuenta por sus roles y muestra un panel distinto:
métricas y tarjetas de mantenedores, transacciones y administración filtradas por permisos.
El perfil **Administrativo** no muestra el bloque de administración.

---

## 3. Base de datos

### 3.1 Modelo entidad-relación
Base relacional (MySQL/MariaDB en producción; SQLite en desarrollo) gestionada con el **ORM**
de Django y **migraciones** por aplicación.

**Entidades principales y relaciones:**

- `Delegacion` (territorio) — 1:N con `Funcionario`, `Compromiso`, `Vecino`, `JuntaVecinal`,
  `Carta`, `Actividad`, `AtencionCiudadana`, `Evidencia`.
- `Funcionario` → `Delegacion` (PROTECT); `Funcionario` 1:N `ItemDesempeno` (CASCADE);
  `Funcionario` 1:N `Actividad` y `Reconocimiento`.
- `Compromiso` → `Delegacion`, → `User` (responsable), → `ItemMeta` (área de apoyo),
  → `CasoSocial`/`Actividad` (orígenes) y → `Trimestre`; `Compromiso` 1:N `CompromisoAvance`.
- `Evidencia` → `Delegacion`, → `User` (subida/validada) y → `Compromiso` (vinculado).
- `JuntaVecinal` → `Delegacion`; `Vecino` → `Delegacion` y → `JuntaVecinal`.
- `Carta` → `Delegacion` y → `Funcionario`.
- `CasoSocial` 1:N `AtencionCaso` (CASCADE), único por (caso, etapa).
- `Periodo` 1:N `ItemMeta` (CASCADE).
- `AtencionCiudadana` → `TipoAtencion`, `SubAtencion`, `Delegacion` y usuario responsable.
- Autorización: cuenta (`User`) 1:N `UserRole` → `rol` 1:N `RolPermiso` → `permiso`.
- `usuario` (perfil municipal) → `rol` (cargo) y → `Delegacion`; `usuario` ↔ `ItemMeta` (`UsuarioItem`).
- Seguridad: `SecurityProfile` (1:1 con la cuenta) y `LoginAttempt`.
- Auditoría: `RegistroAuditoria` (evento, usuario, fecha, hora, valores antiguo/nuevo).

### 3.2 Migraciones y consistencia
Cada app tiene sus migraciones (incluidas `correspondenciaApp.0001`, `calendarioApp.0001`,
`agenda_colectiva.0007`, `evidenciasApp.0008`, `rolCRUDApp.0017` y `rolCRUDApp.0018`). La
migración inicial siembra permisos y roles; los datos de referencia se cargan con
`cargar_datos_legacy` (idempotente). Se conservan restricciones de integridad
(FK PROTECT/CASCADE, `unique_together`).

---

### 3.3 Módulo de Calificaciones Tributarias (`calificacionesApp`)

Implementa el HDU del corredor sobre la base de datos relacional y el ORM:

- **Modelo `CalificacionTributaria`**: mercado (Acciones, CFI, Fondos mutuos), origen
  (Corredor / Sistema), período comercial (año), instrumento, secuencia de evento, dividendo,
  fecha de pago, descripción, ISFUT, tipo de sociedad, valor histórico, factor de actualización,
  **montos** y **factores 8 a 37** (JSON), fuente de ingreso y bandera `es_local`.
- **Filtros** por mercado, origen y período comercial, más búsqueda por instrumento/descripción.
- **Ingreso manual** de montos y factores, con acción **Calcular** que convierte montos a factores
  (`factor_i = monto_i / Σ montos 8..19`).
- **Carga masiva CSV** con previsualización fila a fila y validación previa de formato; la llave
  `(ejercicio, mercado, instrumento, secuencia, dividendo)` **actualiza** registros existentes.
- **Regla HDU**: la suma de los factores 8 al 16 no puede superar **1** (modelo, formulario y CSV).
- **Datos locales**: cada fila se marca con su origen y `es_local=True`; no modifica los registros
  de Bolsa.
- **Auditoría**: altas, modificaciones y eliminaciones quedan en `RegistroAuditoria` (con valor
  antiguo/nuevo donde aplica).
- **Permisos**: `calificaciones.view/create/edit/delete`; ruta `/calificaciones/`.

### 3.4 Alineación con la Guía SGR

- **Cumplimiento ponderado** = Σ (avance/meta × 100 × ponderador/100), con tope
  **`Periodo.maximo_computable`** (línea base **150 %**, configurable).
- **Meta esperada al día** = días transcurridos / días totales × 100 (desde las fechas del período).
- **Semáforo**: verde si avance ≥ meta esperada; ámbar si avance ≥ 60 % de la esperada y menor;
  rojo si < 60 %.
- **Código único de evidencia**: `Actividad.codigo` (`ACT-XXXXXXXX`), inmutable y buscable.
- **Períodos cerrados**: bloquean el registro de actividades y compromisos (`periodo_cerrado_en`).
- **Auditoría**: eventos críticos conservan usuario, fecha, hora, IP y valor antiguo/nuevo.
- **Django Admin**: eliminado del flujo (`/admin/` ya no existe); el superusuario opera por las
  interfaces propias.

### 3.5 Base de juntas vecinales y coherencia de roles

- `JuntaVecinal` incorpora los datos de la planilla municipal (`socios_activos`,
  `fecha_constitucion`, `fecha_inscripcion`, `numero_registro_directorio`). El comando
  **`cargar_juntas_vecinales`** (idempotente, `--dry-run`, `--limite`, `--territorio-default`)
  carga **2.709 juntas** y mapea los territorios del archivo a las delegaciones existentes.
- El comando **`matriz_roles`** imprime la matriz **módulo × rol** (Ver/Crear/Editar/Eliminar).
  Los tests `CoherenciaModulosRolesTests` verifican que cada módulo tenga sus permisos y que
  Alcalde/Administrador cubran todo, sin que los roles operativos reciban administración crítica.

## 4. Evidencia de interfaces

### 4.1 Login
![Login](evidencias-sumativa3/01-login.png)

### Capturas a tomar

- [ ] **Login** (`/login/`).
- [ ] **Recuperación de contraseña**: solicitud (`/login/recuperar/`), correo recibido con el
      botón y el enlace, y pantalla de nueva contraseña.
- [ ] **Dashboard Administrador** (`/dashboard/` con cuenta `admin`).
- [ ] **Dashboard Supervisor** (`/dashboard/` con cuenta `supervisor`).
- [ ] **Dashboard Administrativo** (`/dashboard/` con cuenta `administrativo`).
- [ ] **Mantenedores**: listado + crear/editar/eliminar/buscar (p. ej. Delegaciones, Vecinos).
- [ ] **Transacciones**: flujo de Ingreso de atención ciudadana.
- [ ] **Calificaciones Tributarias**: listado con filtros, ingreso manual de montos/factores y
      carga masiva CSV con previsualización.
- [ ] **Roles y permisos** desde la interfaz propia.

### 4.2 Recuperación de contraseña
![Recuperar contraseña](evidencias-sumativa3/02-recuperar.png)

### 4.3 Dashboard Administrador
![Dashboard Administrador](evidencias-sumativa3/03-dashboard-admin.png)

### 4.4 Dashboard Supervisor
![Dashboard Supervisor](evidencias-sumativa3/07-dashboard-supervisor.png)

### 4.5 Dashboard Administrativo
![Dashboard Administrativo](evidencias-sumativa3/08-dashboard-administrativo.png)

### 4.6 Mantenedores (CRUD)
Listado de vecinos con búsqueda, paginación y acciones de crear/editar/eliminar.

![Mantenedor Vecinos](evidencias-sumativa3/04-mantenedor-vecinos.png)

### 4.7 Transacciones
Ingreso de atención ciudadana (tipo/sub atención, delegación y responsable).

![Transacción Atenciones](evidencias-sumativa3/05-transaccion-atenciones.png)

### 4.8 Roles y permisos desde la interfaz propia
![Roles y permisos](evidencias-sumativa3/06-roles-permisos.png)

---

## 5. Evidencia de AWS

- **Instancia EC2**: `<usuario_ssh>@<host_produccion>` (`/var/www/muni-serena`), servicio `sgr.service`
  (Gunicorn `127.0.0.1:8000`), Apache sirve los estáticos. Verificado `systemctl is-active
  sgr.service` → `active`.
- **Aplicación desplegada**: el flujo de despliegue aplicado fue backup `mysqldump` + `git
  rev-parse HEAD` → `git pull origin main` → `manage.py check` → `migrate` → `collectstatic`
  → `systemctl restart sgr.service`; el login respondió HTTP 200 en el servidor.

![Aplicación en EC2 — Login](evidencias-sumativa3/09-aws-ec2-login.png)

---

## 6. Evidencia de GitHub

Repositorio (verificado vía API de GitHub):

- **Nombre**: `100100110100111001101100001/muni-serena`
- **Visibilidad**: privado
- **Descripción**: "trabajo para la muni de serena en proyecto integrado"
- **Rama por defecto**: `main`
- **Lenguaje**: Python
- **Último push**: 2026-11-02

Historial de commits (desarrollo incremental, vía API):

```text
1a33a7e  2026-11-02  docs: agrega evidencia de AWS con la app corriendo en EC2
7b6593f  2026-11-02  docs: informe tecnico Sumativa 3 con evidencias de interfaces
1635e94  2026-11-02  feat: tubo de cartas, calendario trimestral, evidencias por origen y API movil
c966db7  2026-11-01  docs(bitacora): despliegue a produccion, roles con los modulos nuevos y fichas vinculadas
92536b6  2026-11-01  feat(inicio+agenda+juntas): paneles de inicio por rol, sin retroceso de etapas y juntas vecinales
cc2f8ee  2026-10-23  fix(metas): no registrar 'Items de metas definidos' si solo cambio el nombre del periodo
878a917  2026-10-23  docs: resultados de estres en EC2 y bitacora del fix de items de periodo
c0bce9c  2026-10-23  fix(metas): editar un periodo ya no borra/recrea los items (auditoria y FKs)
46171d9  2026-10-23  feat(tareas+seguridad): 25 correcciones, aislamiento por delegacion, endurecimiento y CRUD de actividades
4df7fa8  2026-10-22  feat(acceso+roles+agenda): cambio obligatorio de contrasena, tipos de rol, 403 como alerta y estado de gestiones
9e11994  2026-10-22  feat(cuentas): modo --solo-test para crear el usuario de pruebas en produccion
7cd71b3  2026-10-22  feat(ui+acceso): frontend institucional La Serena, dashboards por rol, recuperacion con enlace y cuentas demo
```

> Captura del repositorio en la web: al ser privado, la vista requiere sesión de la cuenta
> propietaria; los datos anteriores se obtuvieron vía API con token de acceso.

---

## 7. Evidencia de IA

### 7.1 Prompts utilizados
- Requerimientos de la aplicación (tubo de trabajo, evidencias por origen, tubo de cartas,
  calendario trimestral, reasignación de compromisos, vista en tabla).
- Reglas de la **matriz SGR** (Nuevo Requerimiento): máximo 7 actividades diarias, cierre
  semanal, actividades sin nombre/teléfono no puntúan, tope por ítem, felicitaciones con
  respaldo formal, semáforo de ausencias, reclamos.
- Requerimientos de la **Evaluación Sumativa 3** (autenticación, perfiles, dashboards,
  recuperación de contraseña, mantenedores y transacciones sin Django Admin).

### 7.2 Respuestas obtenidas y aplicación práctica
- Se generaron las apps `correspondenciaApp` (tubo de cartas), `calendarioApp` (trimestres) y
  `apiApp` (API móvil), integradas a `INSTALLED_APPS`, URLs, navegación y permisos.
- Se amplió `Evidencia` con `origen` y `compromiso`, y el formulario/dropzone valida el tipo
  de archivo según origen (móvil solo fotos, escritorio fotos/documentos).
- Se agregaron las capacidades `reasigna_compromisos` y `gestiona_trimestres` al modelo `rol`
  y al comando `crear_roles_base`.
- Se documentó todo el cambio en el vault de Obsidian (`obsidian/`).

---

## 8. Tecnologías

- Django 5.x + ORM · MySQL/MariaDB (phpMyAdmin) en producción, SQLite en desarrollo.
- Django Templates + Bootstrap 5 (local) + SweetAlert2.
- `python-dotenv` para variables de entorno.
- AWS EC2 (Linux) + Gunicorn.

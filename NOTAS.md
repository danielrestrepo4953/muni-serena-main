# SGR La Serena — Notas y Puntos Clave

Sistema de Gestión de Requerimientos de la Ilustre Municipalidad de La Serena.
Backend **Django 5.2** (Python 3.11 en EC2, 3.14 en dev), frontend con **Bootstrap 5**
servido en local (sin CDN), base de datos **MySQL** en producción (SQLite en dev) y
**SweetAlert2** para los avisos.

> **Estado auditado:** `main` en `d20b63e`, **182 tests OK**, EC2 en el mismo commit.
> Documentos: `docs/Auditoria-Inicial.md` (rúbrica/diseño),
> `docs/Auditoria-Seguridad.md` (seguridad web), `docs/Auditoria-RF-RNF.md`
> (38 RF/18 RNF y riesgos) y `docs/Matriz-Trazabilidad.md`.

## Arquitectura (apps y responsabilidad)

| App | Responsabilidad |
| --- | --- |
| `gestion_institucional` | Delegaciones municipales y panel de inicio por rol |
| `ficha_desempeno` | Funcionarios, ítems, actividades, reconocimientos y tableros |
| `ActividadesApp` | Actividades con evidencias y verificación |
| `agenda_colectiva` | Compromisos vecinales (tubo/kanban, editable con versión) |
| `atencion_social` | Casos sociales y atenciones secuenciales |
| `vecinosApp` | Vecinos y juntas vecinales |
| `evidenciasApp` | Evidencias fotográficas con validación |
| `configurarMetasApp` | Períodos, ítems, cierre y comparación |
| `catalogosApp` | Unidades, tipos/sub atenciones, áreas de apoyo y actividades-servicios |
| `atencionCiudadanaApp` | Ingreso de atención ciudadana |
| `reportesApp` | Reportes, búsqueda global y exportación Excel/PDF |
| `resumenAlcaldeApp` | Resumen por delegación en vivo |
| `usuariosCRUDApp` | Cuentas de acceso y perfil municipal heredado |
| `rolCRUDApp` | Roles, permisos, tipos de rol y capacidades |
| `loginApp` | Autenticación, OTP, recuperación y seguridad |
| `auditoriaApp` | Trazabilidad, alertas y comentarios |
| `correspondenciaApp` | Tubo de cartas |
| `calendarioApp` | Calendario trimestral |
| `calificacionesApp` | Calificaciones tributarias (HDU) |
| `apiApp` | API JSON para la app móvil |

## Modelo de datos (relaciones clave)

- `usuario` → `rol` (Cargo) y `usuario` → `Delegacion` (territorio).
- `usuario` ↔ `ItemMeta` vía `UsuarioItem`.
- `Funcionario` → `Delegacion` y → `User` (`cuenta`); `Funcionario` ↔ `ItemDesempeno`.
- `ItemDesempeno` → `ItemMeta` (`item_meta`).
- `Compromiso` → `Delegacion` (territorio), → `User` (responsable), → `AreaApoyo`
  (`area_apoyo`), → `CasoSocial`/`Actividad` (orígenes) y → `Trimestre`; versionado
  (`version`).
- `ActividadesApp.Actividad` → `Funcionario`, `ItemDesempeno`, `Compromiso` y `User`;
  `EvidenciaActividad` y `VerificacionActividad`.
- `CasoSocial` ↔ `AtencionCaso` (máx. 3 etapas, `unique_together` caso+etapa).
- `Vecino` → `Delegacion` y → `JuntaVecinal`.
- `Evidencia` → `Delegacion`, `User`, `Compromiso` y `ItemMeta`; código `EVI-`.
- `Carta` → `Delegacion` y → `Funcionario`.
- `Periodo` → `Delegacion` (nullable = global) y `User` (`cerrado_por`);
  `ItemMeta` → `Periodo`.
- `Alerta` → `Delegacion`; `Comentario` con `GenericForeignKey`.
- `User` → `UserRole` → `rol`; `SecurityProfile` → `Delegacion` y M2M
  `delegaciones_autorizadas`.

## Seguridad aplicada (resumen)

- **Autenticación propia:** usuario o correo + contraseña; 5 intentos → bloqueo 15 min.
- **Cuentas nuevas:** se crean verificadas y operativas; el correo envía contraseña + enlace
  opcional para definir una propia. No exigen OTP ni cambio obligatorio.
- **OTP:** 6 dígitos, hasheados, un solo uso, 15 min, máx. 5 intentos, reenvío 60 s; se
  usa para verificación de correo, recuperación y cambio de contraseña autenticado.
- **Recuperación:** código OTP de 6 dígitos + enlace con token firmado (30 min, un solo uso);
  la cuenta se desactiva hasta restablecerla. Web en `/login/recuperar/codigo/`; Android usa
  `/api/password-reset/request/`, `/api/password-reset/verify/` y
  `/api/password-reset/confirm/` (deep link `sgr://password-reset` como respaldo).
- **Contraseñas:** mínimo 12 caracteres, complejidad y bloqueo de comunes; Argon2id.
- **Datos sensibles cifrados** (Fernet): RUT, correo, teléfono, dirección, observaciones;
  búsqueda/unicidad por índice ciego HMAC.
- **Cabeceras:** CSP, X-Frame-Options DENY, nosniff, Referrer-Policy, Permissions-Policy;
  CSRF en todo POST.
- **Sesión:** cierre a los 10 minutos de inactividad real (`SESSION_IDLE_TIMEOUT`); la página
  envía un latido (`/login/sesion/activa/`) cada 2 minutos mientras hay actividad, por lo que
  llenar formularios no la cierra.
- **Autorización en backend:** `@role_permission_required` + `@capability_required`, con
  aislamiento por delegación.
- **HTTPS:** TLS 1.2/1.3 con Let's Encrypt; en producción se fuerzan HSTS, cookies `Secure`
  y redirección HTTPS. `/admin/` está deshabilitado por defecto y la API de login/recuperación
  acepta solo JSON con validación de origen.
- **Brechas abiertas:** respaldo automático/restore pendiente de desplegar, SELinux en
  Permissive, MFA obligatorio pendiente y monitoreo de infraestructura incompleto. Ver
  `PROYECTO INTEGRADO/Peritaje-Seguridad-Externo-SGR-2026-11-21.txt`.

## Reglas de negocio

- **Username auto-generado:** `nombre + apellido paterno`, sin acentos, incremental y único.
- **Compromiso editable** con bloqueo optimista (`version`); fecha ≥ +3 días y cambios de
  etapa con historial (se permite retroceder desde el kanban).
- **Ponderaciones** deben sumar exactamente **100%**; no se rebalancean.
- **Períodos:** fechas, estado, umbrales, máximo computable (default 150%), cierre y
  `permite_edicion` (aún no aplicado en la vista).
- **Evidencias:** solo fotografías (1.5 MB); `ActividadesApp` acepta imágenes, PDF, Word,
  Excel y texto.
- **Atención social:** máximo 3 gestiones; opción de ingresar al tubo.
- **Cálculos:** cumplimiento ponderado con tope; meta esperada desde los días del período.
  **Ojo:** el semáforo usa 80/60 absolutos, no la meta esperada (ver auditoría).
- **Reportes:** Excel/PDF con máscara de RUT/teléfono; búsqueda global con aislamiento.
- **Reglas operativas pendientes:** tope 7 actividades/día, cierre semanal, tope 120% por
  ítem, ausencias/vacaciones y felicitaciones con respaldo.

## Despliegue (EC2)

- Servidor: `<usuario_ssh>@<host_produccion>:/var/www/muni-serena` (key PEM en
  `~/PROYECTO INTEGRADO/<llave_privada>.pem`).
- Servicio systemd `sgr.service` (gunicorn en `127.0.0.1:8000`), Apache sirve estáticos.
- Base de datos MySQL `sgr_laserena`; correo Gmail SMTP `<correo_smtp_institucional>`.
- Flujo: `git pull origin main` → `manage.py check` → `migrate` → `collectstatic` →
  `systemctl restart sgr.service`.
- Backup previo: `mysqldump` + `git rev-parse HEAD` (rollback).
- **Verificado 2026-11-06:** EC2 en `d20b63e`, servicio activo, `/login/` 200, migraciones
  aplicadas. Advertencia MariaDB `models.W036` (constraint condicional de período activo).

## Credenciales de prueba

- Cuentas de login y roles se crean vía "Cuentas de acceso" y "Roles" (no usar Django Admin).
- No exponer secretos en el repo; ver `.env` local/servidor.

## Migraciones

Cada app Django tiene su propia carpeta `muni-serena/<app>/migrations/`. Estado actual:

| App | Migraciones |
| --- | --- |
| `gestion_institucional` | 0001–0009 |
| `ficha_desempeno` | 0001–0010 |
| `ActividadesApp` | 0001 |
| `agenda_colectiva` | 0001–0009 |
| `atencion_social` | 0001–0004 |
| `atencionCiudadanaApp` | 0001 |
| `vecinosApp` | 0001–0007 |
| `evidenciasApp` | 0001–0009 |
| `configurarMetasApp` | 0001–0007 |
| `catalogosApp` | 0001–0005 |
| `resumenAlcaldeApp` | 0001 |
| `usuariosCRUDApp` | 0001–0010 |
| `rolCRUDApp` | 0001–0019 (incluye siembras/seed) |
| `loginApp` | 0001–0007 |
| `auditoriaApp` | 0001–0003 |
| `calificacionesApp` | 0001 |
| `correspondenciaApp` | 0001 |
| `calendarioApp` | 0001 |

`reportesApp`, `apiApp` y `sgr_project` no tienen modelos → no tienen carpeta `migrations/`.

## Comandos útiles

```bash
python manage.py check
python manage.py test --settings=sgr_project.test_settings   # 182 tests
python manage.py cargar_datos_legacy   # datos de referencia (idempotente)
python manage.py crear_roles_base       # roles y matriz de permisos
python manage.py generar_alertas        # alertas operativas
python manage.py matriz_roles           # matriz módulo × rol
```

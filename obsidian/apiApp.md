---
title: apiApp
tags:
  - modulo
  - api
  - movil
type: modulo
---

# apiApp

API JSON para la app móvil (sin DRF; `JsonResponse` + sesión/CSRF).

## Endpoints
- `POST /api/login/` — login (JSON o form), devuelve `session_token`, `csrf_token` y `user`.
- `GET /api/me/` — datos del usuario autenticado, grupos Django y roles efectivos de la aplicación.
- `GET /api/csrf/` — token CSRF.
- `POST /api/password-reset/request/` — solicita recuperación y envía un correo con Deep Link Android y enlace web de respaldo.
- `POST /api/password-reset/confirm/` — confirma `uid`, `token`, `new_password1` y `new_password2`.
- `GET /api/password-reset/open/` — puente HTTP del botón del correo; valida el token y ofrece abrir el Deep Link Android.
- `GET /api/tubo/` — compromisos visibles con sus evidencias.
- `GET /api/social/casos/` — casos sociales visibles para la delegación del usuario; admite `?q=` por nombre.
- `GET /api/social/casos/<id>/` — detalle de un caso social con su historial de atenciones.
- `POST /api/evidencias/` — subir evidencia (multipart; `origen`, `compromiso`/`compromiso_id`).
- `POST /api/evidencias/<id>/validar/` — validar (capacidad `valida_evidencias`).

## Autenticación
Sesión Django + CSRF. `api_login_required` valida sesión y correo verificado y devuelve 401/403 en JSON.

Después de un login exitoso, Android puede consultar `GET /api/me/` usando la misma
cookie `sessionid`. La respuesta contiene `user.roles` (grupos nativos de Django) y
`user.application_roles` (asignaciones de `rolCRUDApp.UserRole`, que son las que usa
actualmente la autorización de los módulos web). No se incluyen contraseñas ni tokens
en esta respuesta.

La recuperación de contraseña es anónima y devuelve una respuesta genérica para no
revelar si el correo existe. El correo incluye un **código OTP de 6 dígitos** (15 min, un solo
uso) que se valida con `POST /api/password-reset/verify/` (`email` + `code`); la respuesta
entrega `uid` y `token` para `POST /api/password-reset/confirm/`. El correo también incluye un
Deep Link con formato `sgr://password-reset?uid=...&token=...` y el enlace web equivalente.
Ambos usan el mismo token firmado, con vigencia de 30 minutos y un solo uso. El esquema se
configura con `ANDROID_RECOVERY_DEEP_LINK` y por defecto es `sgr://password-reset`.

La app Android abre `VerificarCodigoRecuperacion` tras solicitar el código y, al validarlo,
pasa `uid` y `token` como extras a `ResetPasswordActivity` (el Deep Link sigue funcionando
como respaldo).

El botón HTML del correo no apunta directamente al esquema `sgr://`, porque algunos
clientes como Outlook eliminan o desactivan esos enlaces personalizados. Apunta a
`/api/password-reset/open/?uid=...&token=...`; esa página HTTP valida el token y luego
ofrece/ intenta abrir el Deep Link.

La aplicación Android debe conservar las cookies `sessionid` y `csrftoken`. El valor
`session_token` de login identifica la sesión en Django, pero no es un token Bearer.
Los endpoints anónimos de recuperación no requieren sesión; las operaciones autenticadas
deben enviar el encabezado `X-CSRFToken` obtenido desde `/api/csrf/`.

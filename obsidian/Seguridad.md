---
title: Seguridad
tags:
  - sgr
  - seguridad
type: documento
---

# Seguridad

Ver detalle en [[loginApp]] y [[NOTAS]].

- **OTP** 6 dígitos con `secrets`, hasheados, uso único, 15 min, máx. 5 intentos, 3/hora en recuperación.
- **Contraseñas** 12+ caracteres, complejidad, bloqueo de comunes, Argon2id.
- **Anti-enumeración** en login/registro/recuperación.
- **Brute-force**: 5 intentos → bloqueo 15 min.
- **Cifrado** Fernet + índice ciego HMAC.
- **Cabeceras** CSP, X-Frame-Options DENY, nosniff, Referrer-Policy, Permissions-Policy.
- **CSRF** y autorización en backend (`@role_permission_required`).

## Notas
- No loguear claves/tokens/RUT/correos.
- Errores genéricos al usuario; detalle solo en logs del servidor.

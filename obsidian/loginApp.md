---
title: loginApp
tags:
  - modulo
  - autenticacion
  - seguridad
type: modulo
---

# loginApp

Autenticación, verificación de correo, recuperación/cambio de contraseña y seguridad.

## Modelos
- `SecurityProfile`: OTP hasheado, verificación de correo, bloqueos, límites de recuperación, `recuperacion_en_curso`, `tour_completado`; `delegacion` (territorio) de la cuenta.
- `LoginAttempt`: intentos y bloqueos por cuenta/IP.

## Flujos
- Login → OTP de verificación (si correo no verificado).
- Recuperación: solicitud → OTP → nueva contraseña (cuenta congelada durante el proceso).
- Cambio de contraseña con OTP.
- **Tour de bienvenida:** se muestra una vez en el primer ingreso (`tour_completado`); se puede repetir desde **Mi perfil** (`POST /login/tour/reiniciar/`) y se marca completado con `POST /login/tour/completado/`.
- El tour es accesible: foco atrapado en el diálogo, `aria-live`, navegación con Tab/←/→/Esc, `inert` en el fondo, `prefers-reduced-motion` y diseño responsive. La app incluye un enlace "Saltar al contenido principal".

## Relaciones
- 1:1 con `User` (cuenta de [[usuariosCRUDApp]]).
- Roles vía [[rolCRUDApp]].

## Notas
Ver [[Seguridad]] y [[Puntos Clave]].

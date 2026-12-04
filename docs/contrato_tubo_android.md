# Contrato Android para el alcance del Tubo

Las consultas conservan la sesión autenticada existente y usan `GET`.
La cuenta debe tener el correo verificado y el permiso `movil.tubo`.
El permiso adicional `movil.vision_global` habilita la consulta de todas
las delegaciones activas. La migración solo registra el código. Su asignación
corresponde al superadministrador.

## Integración

1. Consultar `GET /api/me/` y leer el arreglo `mobile_permissions` de la
   raíz. Si incluye `movil.tubo` y `movil.vision_global`, mostrar un
   interruptor con **Mi delegación** y **Todas las delegaciones**. Si falta
   el código de visión global o el arreglo, usar el flujo local.
2. Enviar la consulta correspondiente al alcance elegido.
3. Al recibir `403 permission_denied` para el alcance global, actualizar el
   perfil y volver al alcance local si la cuenta conserva `movil.tubo`.

| Selección | Solicitud |
| --- | --- |
| Mi delegación | `GET /api/tubo/` o `GET /api/tubo/?alcance=local` |
| Todas las delegaciones | `GET /api/tubo/?alcance=global` |

El modo local usa siempre la delegación principal del perfil, aunque haya
otras delegaciones autorizadas o se haya elegido otra en la web. Si la
delegación principal falta o está inactiva, la API devuelve una lista vacía.
Cambiar el alcance de la consulta no modifica la sesión ni el perfil.

El servidor devuelve `400 invalid_scope` ante cualquier `delegacion_id`,
`alcance=delegacion` o un alcance repetido o desconocido. El endpoint
`/api/tubo/delegaciones/` se retiró.

Los filtros existentes `estado` y `mine=1` se pueden combinar con ambos
alcances. La respuesta conserva `ok` y `compromisos`, e incluye `alcance`
en la raíz con valor `local` o `global`. Cada compromiso conserva
`territorio` como nombre e incluye `territorio_id`.

| HTTP | `error` | Tratamiento |
| --- | --- | --- |
| 400 | `invalid_scope` | Enviar uno de los dos alcances admitidos. |
| 401 | `authentication_required` | Recuperar la sesión con el flujo existente. |
| 403 | `email_not_verified` | Aplicar el flujo de verificación existente. |
| 403 | `permission_denied` | Actualizar `/api/me/` y revisar los permisos. |

El alcance se aplica al Tubo y a la lectura de sus adjuntos visibles.
Atención social y la carga y validación de evidencias conservan sus propios
permisos y alcance.

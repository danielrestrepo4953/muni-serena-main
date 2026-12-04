# Contrato Android para el alcance del Tubo

Las consultas conservan la sesión autenticada existente y usan `GET`.
La cuenta debe tener el correo verificado y el permiso `movil.tubo`.
El permiso adicional `movil.vision_global` habilita la consulta de todas
las delegaciones activas y la selección individual. La migración solo registra el código. Su asignación
corresponde al superadministrador.

## Integración

1. Consultar `GET /api/me/` y leer el arreglo `mobile_permissions` de la
   raíz. Si incluye `movil.tubo` y `movil.vision_global`, mostrar un
   selector con **Mi delegación**, **Todas las delegaciones** y las opciones de
   `GET /api/tubo/delegaciones/`. Si falta
   el código de visión global o el arreglo, usar el flujo local.
2. Enviar la consulta correspondiente al alcance elegido.
3. Al recibir `403 permission_denied` para el alcance global, actualizar el
   perfil y volver al alcance local si la cuenta conserva `movil.tubo`.

| Selección | Solicitud |
| --- | --- |
| Mi delegación | `GET /api/tubo/` o `GET /api/tubo/?alcance=local` |
| Todas las delegaciones | `GET /api/tubo/?alcance=global` |
| Delegación específica | `GET /api/tubo/?alcance=delegacion&delegacion_id=<id>` |

El modo local usa siempre la delegación principal del perfil, aunque haya
otras delegaciones autorizadas o se haya elegido otra en la web. Si la
delegación principal falta o está inactiva, la API devuelve una lista vacía.
Cambiar el alcance de la consulta no modifica la sesión ni el perfil.

`GET /api/me/` incluye `user.delegacion_principal: {id, nombre, activa} | null`.
`GET /api/tubo/delegaciones/` devuelve `{ok, delegaciones: [{id, nombre, es_principal}]}`
incluidas las delegaciones autorizadas sin compromisos. El servidor devuelve
`400 invalid_scope` si el alcance está repetido, es desconocido o se combina
incorrectamente con `delegacion_id`. Una delegación fuera de alcance,
inactiva o inexistente devuelve `404 not_found`.

Los filtros existentes `estado` y `mine=1` se pueden combinar con ambos
alcances. La respuesta conserva `ok` y `compromisos`, e incluye `alcance`
en la raíz con valor `local`, `global` o `delegacion`, y `delegacion` con
`{id, nombre}` o `null`. Cada compromiso conserva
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

## Cumplimiento de compromisos de Mi delegación

`GET /api/tubo/cumplimiento/` usa la misma sesión autenticada y requiere
`movil.tubo` y correo verificado. No requiere un permiso adicional de
desempeño ni de visión global. Consultar la ruta sin parámetros e
independientemente de la carga del tablero. El servidor ignora los
parámetros de alcance, delegación, estado y propiedad que se envíen a esta
ruta. La respuesta corresponde siempre a la delegación principal activa del
perfil, incluso si en el tablero está seleccionado **Todas las delegaciones**.

El servidor toma los compromisos de esa delegación con las mismas reglas de
visibilidad de la consulta del Tubo y calcula
`realizados / total × 100`, redondeado a dos decimales. Un compromiso cuenta
como realizado por su estado del Tubo, incluso si su revisión está pendiente.
No se requiere un período de medición vigente.

### Respuestas HTTP 200

```json
{
  "ok": true,
  "estado": "disponible",
  "delegacion": {"id": 101, "nombre": "Delegación de ejemplo"},
  "total": 20,
  "realizados": 12,
  "porcentaje": 60.0
}
```

```json
{
  "ok": true,
  "estado": "sin_compromisos",
  "delegacion": {"id": 101, "nombre": "Delegación de ejemplo"},
  "total": 0,
  "realizados": 0,
  "porcentaje": null
}
```

```json
{
  "ok": true,
  "estado": "sin_delegacion",
  "delegacion": null,
  "total": 0,
  "realizados": 0,
  "porcentaje": null
}
```

Mostrar el porcentaje y los conteos en `disponible`, incluso si el porcentaje
es `0.0`. Mostrar **Sin compromisos** o **Sin delegación** en los otros casos.
Los conteos son enteros. `porcentaje` es un número JSON o `null`.
La autorización usa los mismos códigos `401 authentication_required`,
`403 email_not_verified` y `403 permission_denied`. Un servidor anterior
sin esta ruta puede responder `404`. En ese caso se puede ocultar el
indicador y seguir usando el Tubo sin cambios.


## Rutas nuevas de gestión

Todas las rutas de esta tabla empiezan con `/api/tubo/` y requieren
`movil.tubo`, sesión y correo verificado. La palabra en la columna de
acción es el sufijo del permiso `movil.tubo_<acción>`. Las acciones
autorizadas se aplican a compromisos visibles. La visión global y el
permiso de creación o edición permiten seleccionar cualquier delegación
activa. Cambiar el responsable requiere, además, `movil.tubo_reasignar`. La edición
de datos tiene alcance territorial o global sobre los registros visibles,
incluso los aceptados y rechazados que todavía no son históricos.

| Método y ruta | Acción y respuesta |
| --- | --- |
| `GET compromisos/<id>/` | Devuelve `{ok, compromiso}` con los campos de tarjeta, IDs del formulario, `version`, `acciones`, `estados_disponibles`, `vencido`, `total_evidencias` y `bloqueos`. |
| `POST compromisos/` | `crear`. Devuelve el compromiso con HTTP 201. |
| `PATCH compromisos/<id>/` | `editar`. Campos omitidos conservan su valor. Envía `version` y recibe el compromiso actualizado. |
| `DELETE compromisos/<id>/` | `retirar`. Envía a papelera y responde `{ok: true}`. |
| `POST compromisos/<id>/estado/` | `mover`, con `estado`, `observacion` opcional y `version`. Realizado exige ítem vigente y evidencia y deja el registro disponible en la bandeja web. |
| `POST compromisos/<id>/reasignacion/` | `reasignar`, con `responsable_id` y `version`. Quita el ítem anterior. |
| `POST compromisos/<id>/reenvio/` | `reenviar`, con `version`. Mantiene Realizado y vuelve a revisión Pendiente. |
| `GET formulario/` y `GET compromisos/<id>/formulario/` | `crear` o `editar`. Admiten `territorio_id` y `responsable_id`. Devuelven `{ok, valores, campos_editables, catalogos}`, con `territorios`, `responsables`, `items`, `areas_apoyo` y `unidades` en listas de `{id, nombre}`. |
| `GET vecinos/` | `buscar_vecinos`, con `q` y `territorio_id`. Devuelve `{ok, resultados}`. |
| `POST vecinos/` | `crear_vecino`, con `nombre`, `rut`, `direccion`, `telefono` y `territorio_id`. Devuelve `{ok, vecino}`. |
| `GET origenes/casos/` y `GET origenes/casos/<id>/gestiones/` | `movil.social`. Casos acepta `q` y `territorio_id`. Devuelven `{ok, resultados: [{id, nombre}]}`. |
| `GET origenes/actividades/` | `vincular_actividad`, con `q`, `territorio_id` y `responsable_id`. Buscar actividades de otra cuenta requiere también `reasignar`. |
| `GET/POST compromisos/<id>/comentarios/` | GET devuelve `{ok, comentarios}`; POST envía `{texto}` y devuelve `{ok, comentario}`. Cada elemento incluye autor, fecha, texto y `puede_retirar`. |
| `DELETE compromisos/<id>/comentarios/<comentario_id>/` | Permiso efectivo de comentarios y autoría o moderación. Devuelve `{ok: true}`. |
| `GET/POST compromisos/<id>/evidencias/` | GET devuelve `{ok, version, evidencias}`. POST requiere `adjuntar` y usa multipart con `version` y `imagen` repetido. |
| `DELETE compromisos/<id>/evidencias/<evidencia_id>/` | `retirar_adjuntos`. Solo adjuntos directos. Devuelve `{ok, version}`. |

Enviar en creación o edición `vecino_id`, `vecino`, `telefono`,
`territorio_id`, `descripcion`, `fecha_compromiso`, `responsable_id`,
`item_id`, `area_apoyo_id`, `unidad_id`, `caso_social_id`,
`gestion_social_id` y `actividad_origen_id` según proceda. Los IDs
opcionales admiten `null`; las fechas usan `YYYY-MM-DD`. Un caso con
gestión opcional y una actividad de origen son excluyentes.

Los valores de `acciones` son `editar`, `mover`, `retirar`,
`reasignar`, `reenviar`, `comentar` y `adjuntar`. Los estados del tablero
son Ingresado, Pendiente, En Proceso y Realizado. La decisión de revisión se
mantiene en la web. `comentar_propios` permite publicar en compromisos de la
propia responsabilidad y retirar solo comentarios propios en ellos.
`gestionar_comentarios` permite publicar y retirar en todos los visibles.
Los históricos son de solo lectura.

Cada lote admite hasta diez fotos de hasta 10 MiB. HTTP 200 indica que la
tanda se procesó. Consultar `resultados: [{indice, estado, id, error}]`, con
índice desde cero y estado `guardado` o `rechazado`. Recargar GET sin cerrar
el modal y reintentar solo las fotos rechazadas. Cada evidencia listada
incluye `origen`, `titulo`, `url`, `tipo_mime` y `puede_retirar`. Los adjuntos
de actividades son de solo lectura en esta ruta.

### Indicadores de la delegación seleccionada

- `GET /api/tubo/delegaciones/<id>/cumplimiento/` tiene exactamente la misma
  respuesta que el cumplimiento local, para la delegación autorizada solicitada.
- `GET /api/tubo/periodo-vigente/` y
  `GET /api/tubo/delegaciones/<id>/periodo-vigente/` devuelven
  `{ok, estado, delegacion, periodo}`. `estado` es `disponible`,
  `sin_periodo` o `sin_delegacion`. `periodo` contiene
  `{id,nombre,fecha_inicio,fecha_fin,dias_restantes}` o `null`.
- Android oculta período y cumplimiento en **Todas las delegaciones**.

### Escritura y errores

Enviar la sesión habitual y `X-CSRFToken` de `GET /api/csrf/`.
Usar `If-Match: "<versión>"` para DELETE de compromiso y evidencia;
las demás mutaciones versionadas envían `version` en el cuerpo. Comentarios
son registros independientes y no requieren versión del compromiso.

- `400 validation_error` incluye `campos: {campo: [mensaje]}`.
- `403 csrf_failed` permite solicitar un token nuevo.
- `409 version_conflict` incluye `version_actual`. Recargar antes de editar.
- `409 historical_record`, `invalid_transition`, `item_required` o
  `evidence_required` indican un bloqueo de negocio.

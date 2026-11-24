---
title: atencion_social
tags:
  - modulo
  - social
type: modulo
---

# atencion_social

Casos sociales y sus atenciones secuenciales.

## Modelos
- `CasoSocial`: RUT, nombre, dirección, teléfono.
- `AtencionCaso`: etapa, fecha, servicio, observación, resultado.

## Relaciones
- `CasoSocial` ↔ `AtencionCaso` (máx. 3 etapas, `unique_together` caso+etapa).

## API móvil
- `GET /api/social/casos/` lista los casos visibles según la delegación del usuario autenticado.
- `GET /api/social/casos/<id>/` devuelve el caso y sus atenciones secuenciales.
- Requiere sesión Django, correo verificado y permiso `social.view` (o `social.manage`).
- La creación, edición y eliminación vía API quedan para una fase posterior; las rutas web
  existentes continúan siendo las únicas que modifican casos y atenciones.

## Notas
- Máximo 3 gestiones por beneficiario.
- Campos sensibles cifrados (RUT, dirección, teléfono, observación).

---
title: catalogosApp
tags:
  - modulo
  - catalogos
type: modulo
---

# catalogosApp

Catálogos de tipos de atención y sub atenciones.

## Modelos
- `TipoAtencion`: nombre, descripción.
- `SubAtencion`: nombre, tipo de atención.

## Relaciones
- `TipoAtencion` ↔ `SubAtencion` (sub atenciones anidadas en su tipo).

## Notas
- Sub atenciones se gestionan dentro del tipo de atención.

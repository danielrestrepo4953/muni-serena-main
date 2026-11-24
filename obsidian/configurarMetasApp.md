---
title: configurarMetasApp
tags:
  - modulo
  - metas
type: modulo
---

# configurarMetasApp

Períodos e ítems de metas (ponderaciones).

## Modelos
- `Periodo`: nombre.
- `ItemMeta`: nombre, meta, ponderación.

## Relaciones
- `Periodo` ↔ `ItemMeta`.
- `ItemMeta` asignado a perfiles vía [[usuariosCRUDApp]] (`UsuarioItem`).

## Notas
- Ponderaciones se rebalancean automáticamente al 100%.

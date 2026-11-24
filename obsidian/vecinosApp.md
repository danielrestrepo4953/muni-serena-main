---
title: vecinosApp
tags:
  - modulo
  - vecinos
type: modulo
---

# vecinosApp

Registro de vecinos y su gestión por territorio.

## Modelos
- `Vecino`: nombre, RUT, dirección, teléfono, territorio, tipo de gestión, estado.

## Relaciones
- `Vecino` → [[gestion_institucional]] (`Delegacion`/territorio).

## Notas
- RUT con validación de dígito verificador (módulo 11).
- Datos sensibles cifrados.

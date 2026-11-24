---
title: auditoriaApp
tags:
  - modulo
  - auditoria
type: modulo
---

# auditoriaApp

Trazabilidad y auditoría de eventos.

## Modelos
- `RegistroAuditoria`: fecha, hora, usuario, evento, identificador, IP, valores antiguo/nuevo.

## Notas
- Registra acciones (login, CRUD, cambios de estado, OTP, etc.).
- Se evita duplicar metadatos de auditoría en las tablas de la UI.

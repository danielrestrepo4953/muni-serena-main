---
title: usuariosCRUDApp
tags:
  - modulo
  - usuarios
type: modulo
---

# usuariosCRUDApp

Perfiles municipales (`usuario`) y cuentas de acceso (`User`).

## Modelos
- `usuario`: nombres, apellidos, correo, teléfono, cargo (rol), delegación, estado, contraseña.
- `UsuarioItem`: asignación de ítems de meta al perfil.
- Cuenta de acceso (`User` + `SecurityProfile`): login, rol delegado y delegación territorial.

## Relaciones
- `usuario` → [[rolCRUDApp]] (`rol`/Cargo).
- `usuario` → [[gestion_institucional]] (`Delegacion`).
- `usuario` ↔ [[configurarMetasApp]] (`ItemMeta`).
- Cuenta de login (`User`) → roles vía [[rolCRUDApp]].

## Notas
- Username auto-generado: nombre + apellido paterno, incremental y único.
- Teléfono y cargo (rol) son obligatorios.
- **Delegación obligatoria** para toda la escala de trabajadores: solo el **Alcalde** (según su cargo/`rol`) puede quedar sin delegación. Se valida en `usuario.clean()`; el campo es `null=True, blank=True` en BD (migración `0010`). `UsuarioForm.delegacion` es `required=False` y la regla la aplica el modelo. Ver [[ficha_desempeno]].

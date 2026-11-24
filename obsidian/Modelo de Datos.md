---
title: Modelo de Datos
tags:
  - sgr
  - modelo
type: documento
---

# Modelo de Datos y Relaciones

## Relaciones principales
- `usuario` → `rol` (Cargo) y `usuario` → `Delegacion`. Ver [[usuariosCRUDApp]] y [[rolCRUDApp]].
- `usuario` ↔ `ItemMeta` vía `UsuarioItem`.
- `Funcionario` → `Delegacion`; `Funcionario` ↔ `ItemDesempeno`. Ver [[ficha_desempeno]].
- `Compromiso` → `Delegacion` (territorio), → `User` (responsable), → `ItemMeta` (área de apoyo), → `CasoSocial`/`Actividad` (orígenes) y → `Trimestre`. Ver [[agenda_colectiva]] y [[calendarioApp]].
- `CasoSocial` ↔ `AtencionCaso`. Ver [[atencion_social]].
- `Vecino` → `Delegacion`. Ver [[vecinosApp]].
- `User` → `UserRole` → `rol`. Ver [[loginApp]] y [[rolCRUDApp]].
- `Evidencia` → `Delegacion`, → `User` (subida/validada) y → `Compromiso` (vinculado). Ver [[evidenciasApp]].
- `Carta` → `Delegacion` y → `Funcionario` (responsable). Ver [[correspondenciaApp]].

## Campos cifrados
RUT, correo, teléfono, dirección y observaciones se cifran (Fernet) con índice ciego HMAC para unicidad/búsqueda.

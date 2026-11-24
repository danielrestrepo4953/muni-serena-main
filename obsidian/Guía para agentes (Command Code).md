---
title: Guía para agentes (Command Code)
tags:
  - sgr
  - agentes
  - contexto
type: documento
---

# Guía para agentes (Command Code)

Contexto para que **cualquier agente (u otro modelo de Command Code)** entienda el repo sin re-descubrir todo.

## Repo y ramas

- Repo: `https://github.com/100100110100111001101100001/muni-serena`.
- **La única rama viva del remoto es `main`.** (`develop`, `feature/agenda-colectiva`, `feature/estudiante2-analisis`, `feature/gestion-territorial` y `sumativa2` fueron eliminadas.)
- Trabajar y commitear sobre `main`.
- En Windows, un clon viejo en `sumativa2` tenía trabajo sin commitear (app `mantenedores/`, docs) que se respaldó en la rama local `wip-local-sumativa2`. **Ese código no está en `main`** — si se necesita, revisar esa rama.

## Cómo correr en Windows

```bat
cd C:\Users\Remii\muni-serena
venv\Scripts\python.exe manage.py migrate
venv\Scripts\python.exe manage.py runserver
```
- `.env`: `DEV_MODE=True`, `DJANGO_DEBUG=True`, `DB_ENGINE=sqlite`.
- Dependencias Windows: `Django`, `python-dotenv`, `cryptography`, `argon2-cffi`, `openpyxl` (NO `mysqlclient`/`gunicorn`).
- Datos base: `manage.py crear_roles_base` y `manage.py cargar_datos_legacy`.

## Convenciones del proyecto (respetar)

- **Autorización por permisos y capacidades**, no por nombre de rol:
  - `@role_permission_required('modulo.accion')` (`rolCRUDApp/decorators.py`).
  - `@capability_required('valida_evidencias' | 'abrir_periodos' | 'consultar_auditoria')`.
  - `role.manage` implica cualquier acción del módulo; `is_superuser` pasa siempre.
- **Delegación del usuario:** `getattr(user, 'security_profile', None).delegacion` (helper `delegacion_de(user)` en `loginApp/security.py`).
- **Visión global:** `es_vision_global(user)` = superusuario o rol `tipo_rol='admin'` (Alcalde/Administrador). Es **supervisión**, no acceso a datos sensibles.
- **Cifrado:** campos sensibles con `EncryptedCharField`/`EncryptedTextField` + índices ciegos HMAC (`sgr_project/fields.py`, `crypto.py`). Requiere `FIELD_ENCRYPTION_KEY` (en dev se deriva de `SECRET_KEY`).
- **Auditoría:** `registrar_evento(...)` de `auditoriaApp.services`.
- **Login:** backend `VerifiedModelBackend` exige correo verificado; OTP con cooldown/bloqueos (`loginApp/security.py`). No debilitar estos controles.

## Mapa rápido

- Apps: `gestion_institucional` (Delegacion), `ficha_desempeno` (Funcionario), `agenda_colectiva` (Compromiso), `atencion_social`, `evidenciasApp` (Evidencia), `configurarMetasApp`, `catalogosApp`, `vecinosApp`, `reportesApp`, `resumenAlcaldeApp`, `auditoriaApp`, `loginApp` (SecurityProfile), `usuariosCRUDApp`, `rolCRUDApp` (rol/permiso/UserRole).
- Templates globales: `templates/` (Bootstrap local en `static/`).
- Context processor: `rolCRUDApp.context_processors.navigation_modules` → `nav_modules`, `nav_actions`, `nav_caps`.

## Trampas conocidas

- Probar `user.security_profile` en un script tras `get_or_create(user=...)` da un valor **cacheado en memoria**: releer el usuario desde la BD (las requests reales sí lo hacen).
- El menú lateral y los botones dependen de `nav_actions`/`nav_caps`; si un botón no aparece suele ser permisos, no la vista.
- `db.sqlite3` local puede quedar inconsistente si se cambia de rama con migraciones distintas: respaldar y recrear.

## Verificación típica

```bat
venv\Scripts\python.exe manage.py check
venv\Scripts\python.exe manage.py migrate
```

## Memoria

Mantener actualizado este Obsidian (`obsidian/`) y **registrar cada cambio en [[Bitácora de Cambios]]**.

**Regla:** al Obsidian va **solo lo que llega a producción**. Lo que se hace únicamente en la venv/local (cuentas de prueba, `db.sqlite3`, dependencias instaladas, pruebas sueltas) **no se documenta** aquí. Ver también [[Entornos de trabajo]] y [[INICIO]].

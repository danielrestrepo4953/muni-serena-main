---
title: Arquitectura
tags:
  - sgr
  - arquitectura
type: documento
---

# Arquitectura

Monolito Django 5.2 con apps por módulo. Templates centralizados en `templates/`
y estáticos locales en `static/` (Bootstrap 5, Bootstrap Icons, SweetAlert2, JS propio).

## Formularios (modal)
- Los formularios de crear/editar se abren en un **modal único** (`templates/partials/modal_form.html`, incluido en `base.html` para cuentas autenticadas).
- `static/js/sgr-modal-form.js` los pide por `fetch` (`X-Requested-With: XMLHttpRequest`); las vistas responden con el partial (**200** al abrir, **400** con errores por campo) o con **JSON `{redirect}`** al guardar (`sgr_project/modal.py`).
- Los scripts por-formulario (permisos, password, dropzone, ítems de metas) se reinicializan con el evento `sgr:modal-cargado`.

## Apps
- [[gestion_institucional]] — delegaciones
- [[ficha_desempeno]] — funcionarios y desempeño
- [[agenda_colectiva]] — compromisos (kanban)
- [[atencion_social]] — casos sociales
- [[vecinosApp]] — vecinos
- [[evidenciasApp]] — evidencias
- [[configurarMetasApp]] — metas
- [[catalogosApp]] — catálogos
- [[reportesApp]] — reportes
- [[resumenAlcaldeApp]] — resumen alcalde
- [[usuariosCRUDApp]] — perfiles y cuentas
- [[rolCRUDApp]] — roles y permisos
- [[loginApp]] — auth/seguridad
- [[auditoriaApp]] — auditoría
- [[correspondenciaApp]] — tubo de cartas
- [[calendarioApp]] — calendario trimestral
- [[apiApp]] — API JSON móvil

## Despliegue
Ver [[Despliegue]].

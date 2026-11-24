# Matriz de trazabilidad — SGR La Serena

> **Auditoría 2026-11-06 (`d20b63e`):** esta matriz es un resumen de rúbrica y está incompleta
> para los 38 RF y 18 RNF. La auditoría completa está en `docs/Auditoria-RF-RNF.md`; la
> auditoría de la primera entrega (rúbrica/diseño) en `docs/Auditoria-Inicial.md`; la de
> seguridad web en `docs/Auditoria-Seguridad.md`. Hallazgos principales: `/admin/` sigue
> existiendo, RF-013/014 no se cumplen completos, RF-027 usa umbrales absolutos y
> RNF-006/RNF-010 son brechas.

Cada requisito apunta al archivo que lo implementa y a la prueba que lo respalda
(`python manage.py test --settings=sgr_project.test_settings`). No se considera
terminada una historia sin prueba y evidencia.

## Eva Sumativa N°3 (Programación Back End, TI3041)

| Punto (rúbrica) | Implementación | Prueba / evidencia |
|---|---|---|
| Inicio / cierre de sesión | `loginApp/views.py` (`login_view`, `logout_view`) | `loginApp/tests.py` (SecurityFlowTests) |
| Protección de vistas | `loginApp` + `LoginRequiredMiddleware` (`settings.py`) | `loginApp/tests.py` |
| Perfiles diferenciados (Admin/Supervisor/Administrativo) | `gestion_institucional/inicio.py`, `rolCRUDApp` | `vecinosApp/tests.py` (SmokeModalesTests), `loginApp/tests.py` |
| Permisos por rol (servidor) | `rolCRUDApp/decorators.py` (`role_permission_required`, `capability_required`) | `rolCRUDApp/tests.py` |
| Recuperación por correo (token/enlace) | `loginApp/views.py`, `loginApp/tokens.py`, `loginApp/security.py` | `loginApp/tests.py` (recovery) |
| Dashboard por perfil | `gestion_institucional/inicio.py` (`perfil_de`, `PANELES`) | `vecinosApp/tests.py` (SmokeModalesTests) |
| Mantenedores CRUD | `gestion_institucional`, `vecinosApp`, `configurarMetasApp`, `calificacionesApp`, … | *tests por app* |
| Transacción 2+ entidades | `atencionCiudadanaApp`, `atencion_social` | `atencion_social/tests.py` |
| Django Admin fuera del flujo | `sgr_project/urls.py` mantiene `/admin/` técnico; las operaciones van por interfaces propias | `loginApp/tests.py` (admin login) |
| Variables de entorno | `.env`, `.env.example`, `sgr_project/settings.py` | `sgr_project/test_settings.py` |

## Guía SGR (RF / RN) y Matriz SGR

| Requisito | Implementación | Prueba / evidencia |
|---|---|---|
| RF-005/RF-028 Períodos con inicio/término/días | `configurarMetasApp/models.py` (`Periodo`) | `configurarMetasApp/tests.py` |
| RF-007 Umbral mínimo / máximo computable (150 %) | `configurarMetasApp/models.py` (`maximo_computable`) | `ficha_desempeno/tests.py` |
| RF-011 Código único e inmutable de actividad | `ficha_desempeno/models.py` (`Actividad.codigo`) | `ficha_desempeno/tests.py` |
| RF-013/RF-014 Validación de evidencias | `evidenciasApp/views.py` (`validar_evidencia`) | **Parcial/Brecha:** no cubre `ActividadesApp` y el avance no espera la aprobación (ver auditoría) |
| RF-018 Estados del tubo (con historial) | `agenda_colectiva/views.py` (`vista_cambiar_estado`) | `agenda_colectiva/tests.py` |
| RF-019 Control de plazos (próximos a vencer) | `agenda_colectiva/views.py` (`_contexto_tubo`) | `agenda_colectiva/tests.py` |
| RF-023/RF-024 Cumplimiento y ponderado (tope 150 %) | `ficha_desempeno/views.py` (`_cumplimiento_ponderado`) | `ficha_desempeno/tests.py` |
| RF-026 Meta esperada al día | `ficha_desempeno/views.py` (`_calcular_desempeno_comun`) | `ficha_desempeno/tests.py` |
| RF-027 Semáforo contra meta esperada | `ficha_desempeno/views.py` | `ficha_desempeno/tests.py` |
| RN-013 Períodos cerrados bloquean operación | `configurarMetasApp/models.py` (`periodo_cerrado_en`) | `agenda_colectiva/tests.py`, `ficha_desempeno/tests.py` |
| RNF-008 Auditoría con valor antiguo/nuevo | `auditoriaApp/services.py` | `loginApp/tests.py` |

## HDU — Mantenedor de Calificaciones Tributarias

| Escenario HDU | Implementación | Prueba / evidencia |
|---|---|---|
| 1 Filtros mercado/origen/período | `calificacionesApp/views.py`, `templates/calificacionesApp/lista.html` | `calificacionesApp/tests.py` |
| 2/3/4 Ingreso manual montos y factores | `calificacionesApp/forms.py` (`CalificacionForm`), `models.py` (`calcular_factores`) | `calificacionesApp/tests.py` |
| 8/9/10 Carga masiva CSV con previsualización | `calificacionesApp/services.py` (`parse_csv`), `views.py` (`carga_masiva`) | `calificacionesApp/tests.py` |
| Validación suma factores 8–16 ≤ 1 | `calificacionesApp/models.py` (`validar_factores`) | `calificacionesApp/tests.py` |
| 5 Modificación / eliminación | `calificacionesApp/views.py` | `calificacionesApp/tests.py` |
| 16 Fuente de ingreso | `calificacionesApp/models.py` (`fuente`) | `calificacionesApp/tests.py` |
| Datos locales del corredor | `calificacionesApp/models.py` (`es_local`, `origen`) | `calificacionesApp/tests.py` |
| Logs de altas/modificaciones/borrados | `registrar_evento` en `calificacionesApp/views.py` | auditoría (`RegistroAuditoria`) |

## Base municipal y roles

| Elemento | Implementación | Prueba / evidencia |
|---|---|---|
| Base de juntas vecinales (2.709) | `vecinosApp/management/commands/cargar_juntas_vecinales.py`, `vecinosApp/models.py` | `python manage.py cargar_juntas_vecinales --dry-run` |
| Campos base de la junta | `vecinosApp/migrations/0006_juntavecinal_campos_base.py` | `vecinosApp/tests.py` |
| Coherencia módulo × rol | `rolCRUDApp/management/commands/matriz_roles.py` | `rolCRUDApp/tests.py` (`CoherenciaModulosRolesTests`) |
| Restricciones de roles | `rolCRUDApp/management/commands/crear_roles_base.py` | `rolCRUDApp/tests.py` |

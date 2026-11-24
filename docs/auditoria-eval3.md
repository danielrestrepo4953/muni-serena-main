# Auditoría de Cumplimiento — Evaluación Sumativa 3

Pauta: `Eva Sumativa 3.pdf` (Programación Back End, TI3041). Verificación contra el
código del repositorio `muni-serena` (rama `main`).

## Matriz de cumplimiento

| # | Requisito de la pauta | Estado | Evidencia / implementación |
|---|---|---|---|
| 1.1 | Inicio de sesión (usuario + contraseña) | ✅ | `loginApp/views.py:login_view`, `/login/` |
| 1.2 | Cierre de sesión | ✅ | `loginApp/views.py:logout_view`, `/login/logout/` (POST) |
| 1.3 | Protección de vistas | ✅ | `LoginRequiredMiddleware` + `@login_required` |
| 1.4 | Restricción por perfil | ✅ | `@role_permission_required` / `@capability_required` |
| 1.5 | 3 perfiles (Administrador/Supervisor/Administrativo) | ✅ | `gestion_institucional/inicio.py` + roles base |
| 2.1 | Solicitar recuperación por correo | ✅ | `/login/recuperar/` |
| 2.2 | Token seguro de recuperación | ✅ | `loginApp/tokens.py` (firmado, 30 min) |
| 2.3 | Enviar código OTP y enlace al correo | ✅ | `loginApp/security.py:emitir_codigo` (6 dígitos) |
| 2.4 | Validar código y token | ✅ | `/login/recuperar/codigo/` + `/login/recuperar/<uidb64>/<token>/` |
| 2.5 | Nueva contraseña | ✅ | vista `restablecer_contrasena` |
| 2.6 | Confirmar cambio exitoso | ✅ | redirección + mensaje |
| 3 | Sin Django Admin (interfaces propias) | ✅ | Todo el CRUD vía Django Templates |
| 4.1 | Dashboard Administrador | ✅ | `/` (panel por rol, tipo admin) |
| 4.2 | Dashboard Supervisor | ✅ | `/` (Coordinador/Verificador) |
| 4.3 | Dashboard Administrativo | ✅ | `/` (Delegado/Funcionario) |
| 5 | Mantenedores CRUD (crear/buscar/listar/modificar/eliminar) | ✅ | Delegaciones, Vecinos, Juntas, Desempeño, Actividades, Metas, Catálogos, Roles, Usuarios, Cartas, Calendario |
| 6 | Transacciones (2+ entidades, formularios, persistencia, validaciones) | ✅ | Ingreso de atención, Registro de actividades, Tubo de trabajo, Tubo de cartas |
| 7 | Base de datos (modelos, relaciones, migraciones) | ✅ | 15+ apps con migraciones y FK PROTECT/CASCADE |
| 8 | GitHub actualizado + historial | ✅ | `main`, commits incrementales |
| 9 | AWS EC2 operativa | ✅ | `<usuario_ssh>@<host_produccion>`, `sgr.service` active |
| 10 | Documento técnico | ✅ | `docs/Documento-Tecnico-Sumativa3.md` + `.docx` |

## Detalle de mantenedores (CRUD completo)

| Mantenedor | Rutas | Búsqueda | Validaciones |
|---|---|---|---|
| Delegaciones | `/delegaciones/` | nombre/comuna | `validar_nombre`, `validar_direccion` |
| Vecinos | `/vecinos/` | nombre/territorio/junta | RUT con DV, teléfono, `validar_nombre` |
| Juntas vecinales | `/vecinos/juntas/` | nombre/territorio/presidente | `validar_texto_coherente` |
| Fichas desempeño | `/desempeno/personal/` | nombre/cargo/delegación | delegación obligatoria salvo Alcalde |
| Registro actividades | `/desempeno/actividades/` | descripción/estado/funcionario | ítem pertenece al funcionario |
| Metas/períodos | `/metas/` | nombre/ítem | ponderación suma 100, fechas |
| Catálogos | `/catalogos/` | nombre | `validar_texto_coherente` |
| Roles | `/roles/` | nombre | permisos + capacidades |
| Usuarios/cuentas | `/usuarios/` | nombre/correo | correo único, delegación |
| Cartas | `/cartas/` | código/remitente/asunto | plazo 15 días |
| Calendario | `/calendario/` | nombre | fechas inicio/fin |

## Detalle de transacciones

| Transacción | Entidades relacionadas | Validaciones |
|---|---|---|
| Ingreso de atención | `AtencionCiudadana` → Tipo, SubAtención, Delegación, Usuario | sub atención pertenece al tipo |
| Registro de actividad | `Actividad` → Funcionario, ItemDesempeno, Delegación | ítem pertenece al funcionario |
| Tubo de trabajo | `Compromiso` → Delegación, Usuario, ItemMeta, CasoSocial, Actividad, Trimestre | cambio de etapa con historial, fecha +3 días |
| Tubo de cartas | `Carta` → Delegación, Funcionario | plazo 15 días, fecha respuesta ≥ recepción |
| Evidencias | `Evidencia` → Delegación, Usuario, Compromiso | formato según origen, Pillow |
| Atención social | `CasoSocial` → `AtencionCaso` (máx 3 etapas) | etapa única por caso |

## Datos masivos cargados (concordancia con la pauta)

| Entidad | Cantidad |
|---|---|
| Juntas vecinales | 500 (desde CSV base JJVV) |
| Vecinos | 704 (300 vinculados a junta) |
| Cartas | 200 |
| Trimestres | 4 |
| Actividades | 200 |
| Reconocimientos | 50 |
| Funcionarios | 54 (11 vinculados a cuenta) |
| Compromisos (con trimestre) | 152 |
| Evidencias | 33 |
| Atenciones ciudadanas | 400 |
| Casos sociales | 150 |
| Usuarios (perfiles) con ítems | 60 (120 asignaciones) |
| Roles con ítems | 6 (18 asignaciones) |

## Gaps / observaciones

- El dashboard por perfil está en la página de **inicio** (`/`), no en `/dashboard/`.
  La pauta solo exige "dashboard por perfil", así que se cumple.
- La cuenta `supervisor` usa el rol `Coordinador`; `Verificador` también cae en el nivel
  Supervisor. Documentado en la sección 2.1 del documento técnico.

## Conclusión

**Cumplimiento: 100% de los requisitos funcionales de la pauta.** Todos los mantenedores y
transacciones operan desde Django Templates (sin Django Admin), con autenticación,
recuperación de contraseña, perfiles diferenciados, base de datos relacional con migraciones,
GitHub actualizado, despliegue EC2 y documento técnico con evidencias.

# Permisos Web y App móvil

En instalaciones nuevas, `python manage.py migrate` carga el catálogo. Se puede
crear la primera cuenta con `python manage.py createsuperuser` y configurar los
roles en el mantenedor, o usar `python manage.py crear_roles_base` para cargar
las plantillas. Los permisos móviles se asignan desde Roles.

| Operación | Control |
| --- | --- |
| Consultas, altas, ediciones y eliminaciones web | Códigos por módulo, más el ámbito y las reglas del recurso |
| Gestión del Tubo | Alcances propio, delegación y global. Reasignación como capacidad web separada |
| Validación web de evidencias, apertura y cierre de períodos, consulta de auditoría | Capacidades web y permisos de módulo requeridos por cada flujo |
| Ajustes de desempeño y verificación de actividades de período cerrado | Permisos especiales de cada módulo |
| Edición de gestiones ajenas | Permiso explícito, además de edición de Atención social |
| Visión global y selección de territorio en vecinos | Alcances administrados desde Roles. Solo el superadministrador puede concederlos |
| Designación y retiro de delegados | Roles elegidos mediante la función institucional y controles de asignación de Delegaciones y Usuarios |
| Consultar el Tubo en Android | `movil.tubo` |
| Consultar casos o su detalle desde la API | `movil.social` |
| Cargar evidencias desde la API | `movil.subir_evidencias`, con comprobación de compromiso editable y territorio |
| Adjuntar a compromisos de otros responsables desde la API | `movil.adjuntar_global`, adicional al permiso de carga y dentro del alcance territorial |
| Validar evidencias desde la API | `movil.validar_evidencias`, con los controles del recurso |
| Inicio de sesión, recuperación y perfil | Política de autenticación y verificación. El perfil devuelve `mobile_permissions` al cliente |
| Descargar adjuntos | Sesión y controles del recurso en la vista de archivos protegidos |

## Migración

Las migraciones convierten los accesos anteriores al catálogo móvil y traducen
los alcances web implícitos. La validación móvil se migra cuando el mismo rol
tenía edición y capacidad de validación. Si una cuenta histórica combina estas
facultades en varios roles, hay que revisar su rol definitivo antes de actualizar.
Conviene revisar también duplicados de los nombres históricos Delegado y
Funcionario. La asignación inicial prefiere un rol activo y, si hay empate, el
de menor identificador.

Antes de desplegar, comparar en una copia los accesos de las cuentas que usan
Android, los roles de alcance global y los titulares de cada delegación. La API
y el cliente Android se pueden publicar por separado. El menú Android conserva
compatibilidad con servidores anteriores al nuevo campo del perfil.

El tipo de rol sigue siendo un dato de clasificación. La vista global efectiva
se concede con `acceso.vision_global`. La variante visual de la portada aún
se elige con los nombres históricos; las métricas, tareas y accesos que
presenta respetan los permisos de consulta de sus módulos.

## Códigos del catálogo de una instalación nueva

La primera columna es el prefijo del código. Por ejemplo, `agenda.view` combina
el prefijo `agenda` con la acción `view`. Los grupos históricos se conservan
en la base de datos y están ocultos en el editor de Roles.

| Prefijo | Acciones |
| --- | --- |
| `acceso` | `elegir_delegacion_vecinos`, `vision_global` |
| `actividades` | `create`, `delete`, `edit`, `manage`, `verify_closed_period`, `view` |
| `agenda` | `create`, `delete`, `edit`, `manage`, `manage_all`, `manage_delegation`, `manage_own`, `view` |
| `atenciones` (histórico) | `create`, `delete`, `edit`, `manage`, `view` |
| `auditoria` | `create`, `delete`, `edit`, `manage`, `view` |
| `calendario` (histórico) | `create`, `delete`, `edit`, `manage`, `view` |
| `calificaciones` | `create`, `delete`, `edit`, `manage`, `view` |
| `cartas` | `create`, `delete`, `edit`, `manage`, `view` |
| `catalogos` | `create`, `delete`, `edit`, `manage`, `view` |
| `delegaciones` | `create`, `delete`, `edit`, `manage`, `view` |
| `desempeno` | `adjust`, `create`, `delete`, `edit`, `manage`, `view` |
| `evidencias` | `create`, `delete`, `edit`, `manage`, `view` |
| `juntas` | `create`, `delete`, `edit`, `manage`, `view` |
| `metas` | `create`, `delete`, `edit`, `manage`, `view` |
| `movil` | `adjuntar_global`, `social`, `subir_evidencias`, `tubo`, `validar_evidencias` |
| `reportes` | `view` |
| `resumen` | `create`, `delete`, `edit`, `manage`, `view` |
| `roles` | `create`, `delete`, `edit`, `manage`, `view` |
| `social` | `create`, `delete`, `edit`, `editar_etapas_ajenas`, `manage`, `view` |
| `usuarios` | `create`, `delete`, `edit`, `manage`, `view` |
| `vecinos` | `create`, `delete`, `edit`, `manage`, `view` |

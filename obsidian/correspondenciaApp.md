---
title: correspondenciaApp
tags:
  - modulo
  - cartas
  - correspondencia
type: modulo
---

# correspondenciaApp

Tubo de cartas: cartas que llegan a la oficina de partes y van dirigidas a la Alcaldesa.

## Modelos
- `Carta`: el N° visible es el ID autoincremental; contiene `codigo`, `fecha_recepcion`, `remitente`, `asunto`, `dirigida_a`, `territorio`, `estado`, `fecha_respuesta`, `responsable`, `archivo`, `dias_plazo` y un `compromiso` obligatorio, único por carta.

## Reglas
- Acceso *delegado para arriba* (permiso `cartas.*`): Alcalde, Administrador, Coordinador, Delegado. Funcionario y Verificador no lo ven.
- Plazo de respuesta: **15 días** (`dias_plazo`). `dias_restantes = dias_plazo − (hoy − fecha_recepcion)`; `vencida` si no está respondida y quedó en negativo.
- Estados: `Recibida → En trámite → Respondida`.
- Cada carta tiene un compromiso exclusivo del tubo Cartas. Si no se selecciona uno libre del mismo territorio, se crea automáticamente con los datos de la carta.
- La fecha de recepción inicia en hoy en el formulario de alta y conserva su valor al editar. El responsable es obligatorio; el territorio se deriva de su delegación y no es editable en el formulario.
- `fecha_respuesta` es la fecha objetivo. Cambiarla recalcula `dias_plazo`; cambiar el plazo recalcula la fecha objetivo. Al cambiar la fecha de recepción se conserva la fecha objetivo y se recalcula el plazo. Marcar Respondida no altera esa fecha.
- Cambios de territorio/responsable sincronizan el compromiso automático solo si no tiene actividades o evidencias asociadas. La fecha límite automática conserva prioridad para `fecha_actividad`; de lo contrario usa la fecha objetivo.
- Al reemplazar un compromiso automático, SweetAlert2 solicita confirmación. Actividades o evidencias vinculadas impiden eliminarlo; los compromisos manuales no se borran al eliminar una carta.
- Tubo separado del tubo de trabajo ([[agenda_colectiva]]).

## Migración de cartas históricas
- La migración `correspondenciaApp.0004` requiere que no queden cartas antiguas porque no puede inferir asociaciones únicas sin ambigüedad.
- `python manage.py limpiar_cartas_legacy` solo muestra una vista previa. Tras verificar y respaldar la base de datos, la operación autorizada `python manage.py limpiar_cartas_legacy --apply` elimina las filas Carta, pero conserva los compromisos de Agenda y los archivos adjuntos almacenados.
- No se debe ejecutar `--apply` sin revisar primero la vista previa y el respaldo. Después de la limpieza se ejecuta `python manage.py migrate`.
- La migración `correspondenciaApp.0005` vuelve a exigir que la tabla esté vacía antes de eliminar el N° de texto libre y exigir responsable/territorio.

## URLs
- `/cartas/` (lista), `crear/`, `<id>/editar/`, `<id>/eliminar/`.

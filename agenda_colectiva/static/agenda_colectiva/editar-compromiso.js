(function () {
    'use strict';

    function inicializar(form) {
        if (!form || form.dataset.compromisoEditInicializado) return;
        form.dataset.compromisoEditInicializado = 'true';

        var vecinoSelect = form.querySelector('[name="vecino_registrado"]');
        var rutInput = form.querySelector('[data-vecino-rut]');
        var hiddenVecino = form.querySelector('[name="vecino"]');
        var telefonoInput = form.querySelector('[name="telefono"]');
        var casoSelect = form.querySelector('[name="caso_social"]');
        var actividadSelect = form.querySelector('[name="actividad_origen"]');
        var actividadField = form.querySelector('#actividad-origen-field');
        var territorioSelect = form.querySelector('[name="territorio"]');
        var responsableSelect = form.querySelector('[name="responsable"]');
        var itemSelect = form.querySelector('[name="item"]');
        var areaSelect = form.querySelector('[name="area_apoyo"]');
        if (itemSelect && territorioSelect && responsableSelect) {
            var filtrarItems = function () {
                Array.from(itemSelect.options).forEach(function (opcion) {
                    if (!opcion.value) return;
                    opcion.hidden = opcion.dataset.itemDelegacion !== territorioSelect.value
                        || opcion.dataset.itemResponsable !== responsableSelect.value;
                    opcion.disabled = opcion.hidden;
                    if (opcion.hidden && opcion.selected) itemSelect.value = '';
                });
            };
            territorioSelect.addEventListener('change', filtrarItems);
            responsableSelect.addEventListener('change', filtrarItems);
            filtrarItems();
        }
        if (!form.hasAttribute('data-compromiso-edit-form')) return;
        if (!vecinoSelect || !hiddenVecino || !telefonoInput || !casoSelect || !actividadSelect) return;

        function sincronizarSelectorVecino() {
            var buscador = vecinoSelect.closest('[data-vecino-sugerencias]').querySelector('[data-vecino-consulta]');
            var vecino = vecinoSelect.selectedOptions[0];
            buscador.value = vecino && vecino.value ? vecino.dataset.nombre : '';
        }

        function completarContacto(opcion) {
            if (!opcion || !opcion.value) return;
            var nombre = opcion.getAttribute('data-source-name') || opcion.getAttribute('data-nombre');
            var telefono = opcion.getAttribute('data-source-phone') || opcion.getAttribute('data-telefono');
            if (nombre) hiddenVecino.value = nombre;
            if (telefono) telefonoInput.value = telefono;
            if (rutInput) rutInput.value = opcion.dataset.rut || opcion.dataset.sourceRut || '';
        }

        function filtrarOpciones(selector, territorio, responsable) {
            Array.prototype.forEach.call(selector.options, function (opcion) {
                if (!opcion.value) return;
                var coincideTerritorio = !territorio || opcion.getAttribute('data-source-territory') === territorio;
                var coincideResponsable = selector !== actividadSelect
                    || (responsable && opcion.getAttribute('data-source-responsable') === responsable);
                opcion.hidden = !(coincideTerritorio && coincideResponsable);
                opcion.disabled = opcion.hidden;
                if (opcion.hidden && opcion.selected) selector.value = '';
            });
        }

        function sincronizarOrigen(origen) {
            var casoSeleccionado = casoSelect.value !== '';
            var actividadSeleccionada = actividadSelect.value !== '';
            if (origen === 'caso' && casoSeleccionado) {
                actividadSelect.value = '';
                actividadSelect.disabled = true;
                actividadField.classList.add('d-none');
                var casoOpcion = casoSelect.selectedOptions[0];
                vecinoSelect.value = casoOpcion.dataset.sourceVecino || '';
                completarContacto(vecinoSelect.value ? vecinoSelect.selectedOptions[0] : casoOpcion);
                sincronizarSelectorVecino();
            } else if (origen === 'actividad' && actividadSeleccionada) {
                casoSelect.value = '';
                casoSelect.disabled = true;
                casoSelect.closest('.mb-3').classList.add('d-none');
                var actividadOpcion = actividadSelect.selectedOptions[0];
                vecinoSelect.value = actividadOpcion.dataset.sourceVecino || '';
                completarContacto(vecinoSelect.selectedOptions[0]?.value ? vecinoSelect.selectedOptions[0] : actividadOpcion);
                sincronizarSelectorVecino();
            } else if (!casoSeleccionado && !actividadSeleccionada) {
                casoSelect.disabled = false;
                actividadSelect.disabled = false;
                casoSelect.closest('.mb-3').classList.remove('d-none');
                actividadField.classList.remove('d-none');
            }
        }

        function actualizarFuentes() {
            var territorio = territorioSelect.value;
            var responsable = responsableSelect.value;
            filtrarOpciones(casoSelect, territorio, responsable);
            filtrarOpciones(actividadSelect, territorio, responsable);
            if (areaSelect) {
                Array.prototype.forEach.call(areaSelect.options, function (opcion) {
                    if (!opcion.value) return;
                    var delegaciones = (opcion.getAttribute('data-delegaciones') || '').split(',');
                    opcion.hidden = !territorio || delegaciones.indexOf(territorio) === -1;
                    opcion.disabled = opcion.hidden;
                    if (opcion.hidden && opcion.selected) areaSelect.value = '';
                });
            }
            if (casoSelect.value) sincronizarOrigen('caso');
            else if (actividadSelect.value) sincronizarOrigen('actividad');
            else sincronizarOrigen('');
        }

        territorioSelect.addEventListener('change', actualizarFuentes);
        responsableSelect.addEventListener('change', actualizarFuentes);
        vecinoSelect.addEventListener('change', function () {
            if (!vecinoSelect.value) return;
            casoSelect.value = '';
            actividadSelect.value = '';
            casoSelect.disabled = false;
            actividadSelect.disabled = false;
            casoSelect.closest('.mb-3').classList.remove('d-none');
            actividadField.classList.remove('d-none');
            completarContacto(vecinoSelect.options[vecinoSelect.selectedIndex]);
        });
        casoSelect.addEventListener('change', function () { sincronizarOrigen('caso'); });
        actividadSelect.addEventListener('change', function () { sincronizarOrigen('actividad'); });
        actualizarFuentes();
        if (casoSelect.value) sincronizarOrigen('caso');
        else if (actividadSelect.value) sincronizarOrigen('actividad');
        else if (vecinoSelect.value && rutInput) rutInput.value = vecinoSelect.selectedOptions[0].dataset.rut || '';
    }

    document.querySelectorAll('form[data-compromiso-edit-form], #modalCrear form').forEach(inicializar);
    document.addEventListener('sgr:modal-cargado', function (event) {
        inicializar(event.detail.container.querySelector('form[data-compromiso-edit-form]'));
    });
})();
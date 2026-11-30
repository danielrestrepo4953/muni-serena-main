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
        if (territorioSelect && responsableSelect) {
            function filtrarResponsables() {
                Array.from(responsableSelect.options).forEach(function (opcion) {
                    if (!opcion.value || !('global' in opcion.dataset)) return;
                    opcion.hidden = opcion.dataset.global !== '1' || !territorioSelect.value;
                    if (territorioSelect.value && opcion.dataset.delegacion === territorioSelect.value) opcion.hidden = false;
                    opcion.disabled = opcion.hidden;
                    if (opcion.selected && opcion.hidden) responsableSelect.value = '';
                });
            }
            territorioSelect.addEventListener('change', filtrarResponsables);
            filtrarResponsables();
        }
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
        var buscarCaso = form.querySelector('[data-caso-agenda-url]');
        var etapaSelect = form.querySelector('[name="etapa_social"]');
        if (buscarCaso && casoSelect && territorioSelect && etapaSelect) {
            var etapaWrapper = etapaSelect.closest('[data-compromiso-field]');
            var casoAnterior = casoSelect.value;
            var opcionesPorCaso = new Map();
            var actualizarEtapas = function () {
                if (casoAnterior !== casoSelect.value) {
                    etapaSelect.replaceChildren(new Option('---------', ''));
                    (opcionesPorCaso.get(casoSelect.value) || []).forEach(function (gestion) {
                        etapaSelect.add(new Option(gestion.texto, gestion.id));
                    });
                    casoAnterior = casoSelect.value;
                }
                etapaWrapper.classList.toggle('d-none', !casoSelect.value);
            };
            casoSelect.addEventListener('change', actualizarEtapas);
            actualizarEtapas();
            var resultados = form.querySelector('[data-caso-agenda-resultados]');
            var espera;
            var solicitud;
            var mostrarCaso = function () {
                buscarCaso.value = casoSelect.value ? casoSelect.selectedOptions[0].textContent.trim() : '';
                resultados.replaceChildren();
                actualizarEtapas();
            };
            casoSelect.addEventListener('change', mostrarCaso);
            [vecinoSelect, actividadSelect, territorioSelect].forEach(function (campo) {
                if (campo) campo.addEventListener('change', function () { queueMicrotask(mostrarCaso); });
            });
            mostrarCaso();
            territorioSelect.addEventListener('change', function () {
                if (solicitud) solicitud.abort();
                clearTimeout(espera);
                mostrarCaso();
            });
            buscarCaso.addEventListener('input', function () {
                if (solicitud) solicitud.abort();
                clearTimeout(espera);
                resultados.replaceChildren();
                var consulta = buscarCaso.value.trim();
                var territorio = territorioSelect.value;
                casoSelect.value = '';
                actualizarEtapas();
                if (!consulta) return;
                if (!territorio) {
                    resultados.textContent = 'Selecciona una delegación para buscar casos.';
                    return;
                }
                espera = setTimeout(async function () {
                    solicitud = new AbortController();
                    var control = solicitud;
                    var url = new URL(buscarCaso.dataset.casoAgendaUrl, location.origin);
                    url.searchParams.set('q', consulta);
                    url.searchParams.set('territorio', territorio);
                    try {
                        var respuesta = await fetch(url, {signal: control.signal});
                        if (!respuesta.ok) throw new Error();
                        var datos = await respuesta.json();
                        if (control.signal.aborted) return;
                        resultados.textContent = datos.resultados.length ? '' : 'No se encontraron casos.';
                        datos.resultados.forEach(function (caso) {
                            var opcion = document.createElement('button');
                            opcion.type = 'button';
                            opcion.className = 'list-group-item list-group-item-action';
                            opcion.textContent = caso.etiqueta;
                            opcion.addEventListener('click', function () {
                                var seleccion = new Option(caso.etiqueta, caso.id, true, true);
                                Object.assign(seleccion.dataset, {
                                    sourceVecino: caso.vecino || '', sourceName: caso.nombre,
                                    sourcePhone: caso.telefono, sourceTerritory: caso.territorio
                                });
                                opcionesPorCaso.set(String(caso.id), caso.gestiones);
                                casoSelect.options.length = 1;
                                casoSelect.add(seleccion);
                                casoSelect.dispatchEvent(new Event('change', {bubbles: true}));
                            });
                            resultados.append(opcion);
                        });
                    } catch (error) {
                        if (!control.signal.aborted) resultados.textContent = 'No se pudo buscar el caso.';
                    }
                }, 250);
            });
        }
        var alta = form.querySelector('[data-alta-agenda-panel]');
        if (alta && territorioSelect) {
            var abrir = form.querySelector('[data-alta-agenda-abrir]');
            var guardar = alta.querySelector('[data-alta-agenda-guardar]');
            var aviso = alta.querySelector('[data-alta-agenda-error]');
            var campos = Array.from(alta.querySelectorAll('[data-alta-campo]'));
            var cerrar = function () {
                alta.hidden = true;
                campos.forEach(function (campo) { campo.value = ''; });
                aviso.textContent = '';
                abrir.focus();
            };
            abrir.addEventListener('click', function () { alta.hidden = false; campos[0].focus(); });
            alta.querySelector('[data-alta-agenda-cancelar]').addEventListener('click', cerrar);
            guardar.addEventListener('click', async function () {
                if (!territorioSelect.value) {
                    aviso.textContent = 'Selecciona primero la delegación del compromiso.';
                    territorioSelect.focus();
                    return;
                }
                var datos = new FormData();
                campos.forEach(function (campo) { datos.append(campo.dataset.altaCampo, campo.value); });
                datos.append('territorio', territorioSelect.value);
                datos.append('estado', 'True');
                datos.append('csrfmiddlewaretoken', form.querySelector('[name=csrfmiddlewaretoken]').value);
                guardar.disabled = true;
                try {
                    var respuesta = await fetch(alta.dataset.url, {method: 'POST', body: datos, headers: {'X-Requested-With': 'XMLHttpRequest'}});
                    var resultado = await respuesta.json();
                    if (!respuesta.ok || !resultado.ok) throw new Error(resultado.mensaje || 'No se pudo registrar al vecino.');
                    var vecino = resultado.vecino;
                    if (String(vecino.territorio) !== territorioSelect.value) {
                        throw new Error('El vecino quedó registrado en la delegación original.');
                    }
                    var opcion = new Option(vecino.label, vecino.value, true, true);
                    Object.assign(opcion.dataset, {
                        nombre: vecino.nombre, telefono: vecino.telefono, rut: datos.get('rut'),
                        territorio: vecino.territorio
                    });
                    vecinoSelect.add(opcion);
                    vecinoSelect.value = String(vecino.value);
                    vecinoSelect.dispatchEvent(new Event('change', {bubbles: true}));
                    if (buscarCaso) mostrarCaso();
                    cerrar();
                } catch (error) {
                    aviso.textContent = error.message || 'No se pudo registrar al vecino.';
                } finally {
                    guardar.disabled = false;
                }
            });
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
        sincronizarSelectorVecino();
    }

    function inicializarFormularios() {
        document.querySelectorAll('form[data-compromiso-edit-form], #modalCrear form').forEach(inicializar);
    }
    inicializarFormularios();
    document.addEventListener('sgr:contenido-cargado', inicializarFormularios);
    document.addEventListener('sgr:modal-cargado', function (event) {
        inicializar(event.detail.container.querySelector('form[data-compromiso-edit-form]'));
    });
})();

(function () {
    'use strict';

    function inicializarFormulario(root) {
        var input = root.querySelector('[data-beneficiario-rut]');
        var form = input && input.closest('form');
        var sugerencias = root.querySelector('#sugerencias-vecino');
        var vecinoId = form && form.querySelector('[name="vecino"]');
        var nombre = form && form.querySelector('[name="nombre_vecino"]');
        var direccion = form && form.querySelector('[name="direccion"]');
        var telefono = form && form.querySelector('[name="telefono"]');
        var cambiar = form && form.querySelector('[data-beneficiario-cambiar]');
        var tipoSolicitante = form && form.querySelector('[name="tipo_solicitante"]');
        var organizacion = form && form.querySelector('[name="organizacion"]');
        if (!input || !form || !sugerencias || !vecinoId || !nombre || !direccion || !telefono) return;

        var temporizador;
        var solicitud;
        var prefijoBase = input.dataset.detalleUrl;
        var casoId = input.dataset.casoId;
        var solicitudOrganizaciones;
        var mensajeOrganizaciones;
        var forzarCambioVecino = false;
        var opcionPresidente = tipoSolicitante && Array.prototype.find.call(
            tipoSolicitante.options,
            function (opcion) { return opcion.value === 'Presidente de organización'; }
        );

        if (organizacion) {
            mensajeOrganizaciones = document.createElement('div');
            mensajeOrganizaciones.className = 'form-text';
            mensajeOrganizaciones.setAttribute('role', 'status');
            mensajeOrganizaciones.hidden = true;
            organizacion.parentNode.appendChild(mensajeOrganizaciones);
        }

        function mostrarMensajeOrganizaciones(texto, error) {
            if (!mensajeOrganizaciones) return;
            mensajeOrganizaciones.textContent = texto;
            mensajeOrganizaciones.classList.toggle('text-danger', Boolean(error));
            mensajeOrganizaciones.hidden = !texto;
        }

        function limpiarOrganizaciones() {
            if (!organizacion) return;
            organizacion.replaceChildren(new Option('Seleccione una organización', ''));
            organizacion.value = '';
            organizacion.disabled = true;
        }

        function actualizarOrganizaciones() {
            if (!tipoSolicitante || !organizacion) return;
            var esPresidente = tipoSolicitante.value === 'Presidente de organización';
            var grupo = organizacion.closest('.mb-3');
            if (!esPresidente) {
                if (solicitudOrganizaciones) solicitudOrganizaciones.abort();
                limpiarOrganizaciones();
                if (grupo) grupo.hidden = true;
                if (opcionPresidente) opcionPresidente.disabled = false;
                mostrarMensajeOrganizaciones('', false);
                return;
            }
            if (grupo) grupo.hidden = false;
            var valorActual = organizacion.value;
            if (solicitudOrganizaciones) solicitudOrganizaciones.abort();
            if (!vecinoId.value) {
                if (casoId && valorActual && !forzarCambioVecino) {
                    organizacion.disabled = false;
                    if (opcionPresidente) opcionPresidente.disabled = false;
                    mostrarMensajeOrganizaciones(
                        'Se conserva la organización histórica mientras no se vincule otro vecino.',
                        false
                    );
                    return;
                }
                limpiarOrganizaciones();
                if (opcionPresidente) {
                    opcionPresidente.disabled = tipoSolicitante.value !== 'Presidente de organización';
                }
                mostrarMensajeOrganizaciones('Selecciona primero un vecino para consultar sus organizaciones presididas.', false);
                return;
            }

            var url = new URL(
                organizacion.dataset.organizacionesUrl.replace('__id__', encodeURIComponent(vecinoId.value)),
                window.location.href
            );
            if (casoId) url.searchParams.set('caso_id', casoId);
            solicitudOrganizaciones = new AbortController();
            if (opcionPresidente) {
                opcionPresidente.disabled = !valorActual
                    && tipoSolicitante.value !== 'Presidente de organización';
            }
            mostrarMensajeOrganizaciones('Cargando organizaciones presididas…', false);
            fetch(url, {
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
                credentials: 'same-origin',
                signal: solicitudOrganizaciones.signal
            }).then(function (response) {
                if (!response.ok) throw new Error('No se pudieron cargar las organizaciones presididas.');
                return response.json();
            }).then(function (data) {
                organizacion.replaceChildren(new Option('Seleccione una organización', ''));
                data.results.forEach(function (item) {
                    var opcion = new Option(item.nombre, String(item.id));
                    if (item.preservada) {
                        opcion.dataset.preservada = 'true';
                        opcion.textContent += ' (registro histórico; no elegible para cambios)';
                    }
                    organizacion.add(opcion);
                });
                if (Array.prototype.some.call(organizacion.options, function (opcion) {
                    return opcion.value === valorActual;
                })) {
                    organizacion.value = valorActual;
                }
                organizacion.disabled = data.results.length === 0;
                if (opcionPresidente) {
                    opcionPresidente.disabled = data.results.length === 0
                        && tipoSolicitante.value !== 'Presidente de organización';
                }
                var preservada = data.results.some(function (item) { return item.preservada; });
                if (data.results.length === 0) {
                    mostrarMensajeOrganizaciones(
                        'Este vecino no tiene organizaciones activas registradas a su nombre como presidente/a.',
                        false
                    );
                } else if (preservada) {
                    mostrarMensajeOrganizaciones(
                        'La organización histórica se conserva; elige una organización vigente para cambiar la relación.',
                        false
                    );
                } else {
                    mostrarMensajeOrganizaciones('', false);
                }
            }).catch(function (error) {
                if (error.name === 'AbortError') return;
                limpiarOrganizaciones();
                if (opcionPresidente) opcionPresidente.disabled = false;
                mostrarMensajeOrganizaciones(error.message, true);
            });
        }

        function vaciarSugerencias() {
            sugerencias.replaceChildren();
            sugerencias.hidden = true;
            input.setAttribute('aria-expanded', 'false');
        }

        function normalizar(valor) {
            return valor.toUpperCase().replace(/[^0-9K]/g, '');
        }

        function agregarSugerencia(item) {
            var opcion = document.createElement('button');
            opcion.type = 'button';
            opcion.className = 'list-group-item list-group-item-action';
            opcion.setAttribute('role', 'option');
            opcion.textContent = item.nombre + ' · RUT ' + item.rut;
            opcion.addEventListener('click', function () { seleccionar(item.id); });
            sugerencias.appendChild(opcion);
        }

        function buscar() {
            var prefijo = normalizar(input.value);
            if (prefijo.length < 3 || input.readOnly) {
                vaciarSugerencias();
                return;
            }
            if (solicitud) solicitud.abort();
            solicitud = new AbortController();
            var url = new URL(input.dataset.sugerenciasUrl, window.location.href);
            url.searchParams.set('q', prefijo);
            if (casoId) url.searchParams.set('caso_id', casoId);
            fetch(url, {
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
                credentials: 'same-origin',
                signal: solicitud.signal
            }).then(function (response) {
                if (!response.ok) throw new Error('No se pudieron cargar las sugerencias');
                return response.json();
            }).then(function (data) {
                sugerencias.replaceChildren();
                data.results.forEach(agregarSugerencia);
                if (data.results.length === 0) {
                    var vacio = document.createElement('div');
                    vacio.className = 'list-group-item text-muted small';
                    vacio.textContent = 'No se encontraron vecinos activos en esta delegación.';
                    sugerencias.appendChild(vacio);
                }
                sugerencias.hidden = false;
                input.setAttribute('aria-expanded', 'true');
            }).catch(function (error) {
                if (error.name !== 'AbortError') vaciarSugerencias();
            });
        }

        function seleccionar(id) {
            var url = new URL(prefijoBase.replace('__id__', id), window.location.href);
            if (casoId) url.searchParams.set('caso_id', casoId);
            fetch(url, {
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
                credentials: 'same-origin'
            }).then(function (response) {
                if (!response.ok) throw new Error('El vecino ya no está disponible');
                return response.json();
            }).then(function (data) {
                vecinoId.value = data.id;
                input.value = data.rut;
                nombre.value = data.nombre;
                direccion.value = data.direccion;
                telefono.value = data.telefono;
                forzarCambioVecino = false;
                input.readOnly = true;
                if (cambiar) cambiar.hidden = false;
                vaciarSugerencias();
                actualizarOrganizaciones();
                nombre.focus();
            }).catch(function () {
                vaciarSugerencias();
            });
        }

        if (vecinoId.value) {
            input.readOnly = true;
            if (cambiar) cambiar.hidden = false;
        }

        input.addEventListener('input', function () {
            window.clearTimeout(temporizador);
            temporizador = window.setTimeout(buscar, 250);
        });
        input.addEventListener('keydown', function (event) {
            if (event.key === 'Escape') vaciarSugerencias();
        });
        document.addEventListener('click', function (event) {
            if (!event.target.closest('[data-beneficiario-autocomplete]')) vaciarSugerencias();
        });
        if (cambiar) {
            cambiar.addEventListener('click', function () {
                forzarCambioVecino = true;
                vecinoId.value = '';
                input.value = '';
                input.readOnly = false;
                nombre.value = '';
                direccion.value = '';
                telefono.value = '';
                if (organizacion) organizacion.value = '';
                cambiar.hidden = true;
                actualizarOrganizaciones();
                input.focus();
            });
        }

        if (tipoSolicitante && organizacion) {
            tipoSolicitante.addEventListener('change', actualizarOrganizaciones);
            vecinoId.addEventListener('change', actualizarOrganizaciones);
            actualizarOrganizaciones();
        }
    }

    function inicializarContenedor(root) {
        root.querySelectorAll('[data-beneficiario-rut]').forEach(function (input) {
            if (input.dataset.beneficiarioInicializado) return;
            input.dataset.beneficiarioInicializado = 'true';
            inicializarFormulario(input.closest('form'));
        });
    }

    inicializarContenedor(document);
    document.addEventListener('sgr:modal-cargado', function (event) {
        inicializarContenedor(event.detail.container);
    });
})();
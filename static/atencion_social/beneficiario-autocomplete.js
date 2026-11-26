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
        var solicitudDetalle;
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

        function aplicarBeneficiario(data) {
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
        }

        function seleccionar(id) {
            var url = new URL(prefijoBase.replace('__id__', id), window.location.href);
            if (casoId) url.searchParams.set('caso_id', casoId);
            if (solicitudDetalle) solicitudDetalle.abort();
            solicitudDetalle = new AbortController();
            fetch(url, {
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
                credentials: 'same-origin',
                signal: solicitudDetalle.signal
            }).then(function (response) {
                if (!response.ok) throw new Error('El vecino ya no está disponible');
                return response.json();
            }).then(aplicarBeneficiario).catch(function (error) {
                if (error.name !== 'AbortError') vaciarSugerencias();
            });
        }

        var alta = form.querySelector('[data-alta-vecino-url]');
        if (alta) {
            inicializarAltaVecino(alta, form, function (vecino) {
                var eraPresidente = tipoSolicitante && tipoSolicitante.value === 'Presidente de organización';
                if (eraPresidente) tipoSolicitante.value = 'Persona natural';
                aplicarBeneficiario(vecino);
                return eraPresidente
                    ? 'Vecino seleccionado como persona natural. Guarda la atención para aplicar el cambio.'
                    : 'Vecino seleccionado. Guarda la atención para aplicar el cambio.';
            }, function () {
                window.clearTimeout(temporizador);
                if (solicitud) solicitud.abort();
                if (solicitudDetalle) solicitudDetalle.abort();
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

    function inicializarAltaVecino(alta, form, seleccionar, alAbrir) {
        var abrir = alta.querySelector('[data-alta-vecino-abrir]');
        var panel = alta.querySelector('[data-alta-vecino-panel]');
        var guardar = alta.querySelector('[data-alta-vecino-guardar]');
        var cancelar = alta.querySelector('[data-alta-vecino-cancelar]');
        var mensaje = alta.querySelector('[data-alta-vecino-mensaje]');
        var estado = alta.querySelector('[data-alta-vecino-estado]');
        var campos = Array.from(panel.querySelectorAll('[data-alta-vecino-campo]'));

        function errorCampo(campo, texto) {
            var aviso = alta.querySelector('[data-alta-vecino-error="' + campo.dataset.altaVecinoCampo + '"]');
            aviso.textContent = texto;
            campo.classList.toggle('is-invalid', Boolean(texto));
            if (texto) {
                campo.setAttribute('aria-invalid', 'true');
                campo.setAttribute('aria-describedby', aviso.id);
            } else {
                campo.removeAttribute('aria-invalid');
                campo.removeAttribute('aria-describedby');
            }
        }

        function cerrar() {
            panel.hidden = true;
            panel.disabled = true;
            abrir.disabled = false;
            abrir.setAttribute('aria-expanded', 'false');
            mensaje.textContent = '';
            campos.forEach(function (campo) {
                campo.value = '';
                errorCampo(campo, '');
            });
        }

        abrir.addEventListener('click', function () {
            alAbrir();
            estado.textContent = '';
            panel.hidden = false;
            panel.disabled = false;
            abrir.disabled = true;
            abrir.setAttribute('aria-expanded', 'true');
            campos[0].focus();
        });
        cancelar.addEventListener('click', function () {
            cerrar();
            abrir.focus();
        });
        campos.forEach(function (campo) {
            campo.addEventListener('input', function () { errorCampo(campo, ''); });
        });
        panel.addEventListener('keydown', function (event) {
            if (event.key === 'Enter' && campos.includes(event.target)) {
                event.preventDefault();
                guardar.click();
            }
        });
        form.addEventListener('submit', function (event) {
            if (!panel.hidden) {
                event.preventDefault();
                event.stopPropagation();
                mensaje.textContent = 'Guarda o cancela el registro del vecino antes de guardar la atención.';
            }
        });
        guardar.addEventListener('click', async function () {
            var datos = new FormData();
            datos.append('csrfmiddlewaretoken', form.querySelector('[name="csrfmiddlewaretoken"]').value);
            campos.forEach(function (campo) {
                errorCampo(campo, '');
                datos.append(campo.dataset.altaVecinoCampo, campo.value.trim());
            });
            mensaje.textContent = '';
            guardar.disabled = cancelar.disabled = true;
            try {
                var respuesta = await fetch(alta.dataset.altaVecinoUrl, {
                    method: 'POST', body: datos, credentials: 'same-origin',
                    headers: { 'X-Requested-With': 'XMLHttpRequest' }
                });
                if (respuesta.status === 403) {
                    throw new Error('No tienes permiso para registrar un vecino en esta atención.');
                }
                var resultado = await respuesta.json();
                if (respuesta.ok) {
                    cerrar();
                    estado.textContent = seleccionar(resultado.vecino);
                    return;
                }
                var errores = resultado.errores || {};
                var primerCampo = campos.find(function (campo) { return errores[campo.dataset.altaVecinoCampo]; });
                campos.forEach(function (campo) {
                    var detalle = errores[campo.dataset.altaVecinoCampo];
                    if (detalle) errorCampo(campo, detalle.join(' '));
                });
                if (primerCampo) primerCampo.focus();
                else mensaje.textContent = resultado.mensaje || Object.values(errores).flat().join(' ')
                    || 'No se pudo registrar al vecino.';
            } catch (error) {
                mensaje.textContent = error instanceof SyntaxError || error instanceof TypeError
                    ? 'No se pudo registrar al vecino. Intenta nuevamente.' : error.message;
            } finally {
                guardar.disabled = cancelar.disabled = false;
            }
        });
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

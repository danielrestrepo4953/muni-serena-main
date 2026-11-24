/*
 * Buscador y alta rápida de vecinos reutilizable.
 * - Cualquier <input data-vecino-buscar> filtra las opciones del <select data-vecino-select>
 *   más cercano por nombre o RUT (sin recargar la página).
 * - Los widgets con [data-vecino-widget] incluyen un formulario inline para crear un
 *   vecino y dejarlo seleccionado sin salir del formulario actual.
 */
(function () {
    'use strict';

    function normalizar(texto) {
        return (texto || '')
            .toLocaleLowerCase()
            .normalize('NFD')
            .replace(/[\u0300-\u036f]/g, '');
    }

    function selectDelWidget(widget) {
        return widget ? widget.querySelector('select[data-vecino-select]') : null;
    }

    function filtrar(input) {
        var contenedor = input.closest('[data-vecino-widget]') || input.parentElement;
        var select = selectDelWidget(contenedor);
        if (!select) {
            return;
        }
        var termino = normalizar(input.value.trim());
        Array.prototype.forEach.call(select.options, function (opcion) {
            if (!opcion.value) {
                return;
            }
            var texto = normalizar((opcion.textContent || '') + ' ' + (opcion.dataset.rut || ''));
            var coincide = !termino || texto.indexOf(termino) !== -1;
            if (opcion.selected) {
                coincide = true;
            }
            opcion.hidden = !coincide;
            opcion.disabled = !coincide;
        });
    }

    function datosVecino(widget) {
        var form = widget.querySelector('[data-vecino-form]');
        var datos = new FormData();
        ['nombre', 'rut', 'direccion', 'telefono'].forEach(function (campo) {
            var input = form.querySelector('[data-campo="' + campo + '"]');
            if (input) {
                datos.append(campo, input.value.trim());
            }
        });
        var territorio = document.querySelector('[data-junta-territorio]');
        if (territorio && territorio.value) {
            datos.append('territorio', territorio.value);
        } else if (widget.dataset.territorio) {
            datos.append('territorio', widget.dataset.territorio);
        }
        datos.append('estado', 'True');
        var csrf = document.querySelector('input[name="csrfmiddlewaretoken"]');
        if (csrf) {
            datos.append('csrfmiddlewaretoken', csrf.value);
        }
        return datos;
    }

    function limpiarFormulario(widget) {
        widget.querySelectorAll('[data-campo]').forEach(function (input) {
            input.value = '';
        });
        var caja = widget.querySelector('[data-vecino-form]');
        if (caja) {
            caja.classList.add('d-none');
        }
        var error = widget.querySelector('[data-vecino-error]');
        if (error) {
            error.textContent = '';
        }
    }

    function guardar(boton) {
        var widget = boton.closest('[data-vecino-widget]');
        var select = selectDelWidget(widget);
        var error = widget.querySelector('[data-vecino-error]');
        var url = widget.dataset.url || '/vecinos/crear-rapido/';
        if (!select || !widget) {
            return;
        }
        boton.disabled = true;
        fetch(url, {
            method: 'POST',
            body: datosVecino(widget),
            headers: { 'X-Requested-With': 'XMLHttpRequest' },
            credentials: 'same-origin'
        }).then(function (respuesta) {
            return respuesta.json().then(function (data) {
                return { ok: respuesta.ok, data: data };
            });
        }).then(function (resultado) {
            if (!resultado.ok || !resultado.data.ok) {
                throw new Error(resultado.data.mensaje || 'No se pudo crear el vecino.');
            }
            var info = resultado.data.vecino;
            var opcion = new Option(info.label, info.value, true, true);
            opcion.dataset.nombre = info.label || '';
            opcion.dataset.telefono = info.telefono || '';
            opcion.dataset.rut = info.rut || '';
            select.add(opcion);
            select.value = String(info.value);
            select.dispatchEvent(new Event('change', { bubbles: true }));
            limpiarFormulario(widget);
            if (window.sgrNotificar) {
                window.sgrNotificar('Vecino creado', resultado.data.mensaje, 'success');
            }
        }).catch(function (problema) {
            if (error) {
                error.textContent = problema.message;
            } else if (window.sgrNotificar) {
                window.sgrNotificar('Error', problema.message, 'error');
            }
        }).finally(function () {
            boton.disabled = false;
        });
    }

    document.addEventListener('input', function (event) {
        var input = event.target.closest('[data-vecino-buscar]');
        if (input) {
            filtrar(input);
        }
    });

    document.addEventListener('click', function (event) {
        var nuevo = event.target.closest('[data-vecino-nuevo]');
        if (nuevo) {
            var widget = nuevo.closest('[data-vecino-widget]');
            var caja = widget && widget.querySelector('[data-vecino-form]');
            if (caja) {
                caja.classList.toggle('d-none');
                var primero = caja.querySelector('[data-campo="nombre"]');
                if (primero && !caja.classList.contains('d-none')) {
                    primero.focus();
                }
            }
            return;
        }
        var cancelar = event.target.closest('[data-vecino-cancelar]');
        if (cancelar) {
            limpiarFormulario(cancelar.closest('[data-vecino-widget]'));
            return;
        }
        var guardarBoton = event.target.closest('[data-vecino-guardar]');
        if (guardarBoton) {
            event.preventDefault();
            guardar(guardarBoton);
        }
    });
})();

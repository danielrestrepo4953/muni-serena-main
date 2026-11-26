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
        var formulario = widget.closest('form');
        var territorio = formulario && formulario.querySelector('[data-junta-territorio]');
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

    function mostrarErrorCampo(widget, input, mensajes) {
        var campo = input.dataset.campo;
        widget.querySelector('[data-vecino-error-campo="' + campo + '"]').textContent = mensajes.join(' ');
        input.classList.toggle('is-invalid', mensajes.length > 0);
        if (mensajes.length) {
            input.setAttribute('aria-invalid', 'true');
        } else {
            input.removeAttribute('aria-invalid');
        }
    }

    function limpiarFormulario(widget) {
        widget.querySelectorAll('[data-campo]').forEach(function (input) {
            input.value = '';
            mostrarErrorCampo(widget, input, []);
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
        if (!select || boton.disabled) {
            return;
        }
        var error = widget.querySelector('[data-vecino-error]');
        var url = widget.dataset.url || '/vecinos/crear-rapido/';
        var formulario = widget.closest('form');
        var territorio = formulario && formulario.querySelector('[data-junta-territorio]');
        var campos = Array.from(widget.querySelectorAll('[data-campo]'));
        campos.forEach(function (input) { mostrarErrorCampo(widget, input, []); });
        error.textContent = '';
        if (territorio && !territorio.value) {
            error.textContent = 'Selecciona la delegación de la junta antes de guardar al vecino.';
            territorio.focus();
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
                if (resultado.data.errores) {
                    var errores = resultado.data.errores;
                    var primero = null;
                    campos.forEach(function (input) {
                        var nombre = input.dataset.campo;
                        if (!errores[nombre]) return;
                        mostrarErrorCampo(widget, input, errores[nombre]);
                        primero = primero || input;
                        delete errores[nombre];
                    });
                    error.textContent = Object.values(errores).flat().join(' ');
                    if (territorio && errores.territorio) {
                        territorio.focus();
                    } else if (primero) {
                        primero.focus();
                    }
                    return;
                }
                throw new Error(resultado.data.mensaje || 'No se pudo crear el vecino.');
            }
            var info = resultado.data.vecino;
            var etiqueta = widget.dataset.directivaBusqueda
                ? info.nombre + (info.rut ? ' · ' + info.rut : '') : info.label;
            var opcion = new Option(etiqueta, info.value, true, true);
            opcion.dataset.nombre = info.label || '';
            opcion.dataset.telefono = info.telefono || '';
            opcion.dataset.rut = info.rut || '';
            opcion.dataset.territorio = String(info.territorio || '');
            if (territorio && territorio.value !== opcion.dataset.territorio) {
                limpiarFormulario(widget);
                if (error) error.textContent = 'Vecino guardado en su delegación. Selecciónalo allí.';
                return;
            }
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

    function sugerencias(input) {
        var grupo = input.closest('[data-vecino-sugerencias]');
        var select = selectDelWidget(grupo);
        var resultados = grupo.querySelector('[data-vecino-resultados]');
        var territorio = input.closest('form').querySelector('[name="territorio"]');
        var consulta = normalizar(input.value.trim());
        var rut = /^[0-9. -]+k?$/i.test(consulta) ? consulta.replace(/[. -]/g, '') : '';
        resultados.replaceChildren();
        if (consulta.length >= 2) {
            Array.from(select.options).filter(function (opcion) {
                if (!opcion.value || (territorio && territorio.value && opcion.dataset.territorio
                        && opcion.dataset.territorio !== territorio.value)) return false;
                return rut ? (opcion.dataset.rut || '').toLowerCase().replace(/[. -]/g, '').startsWith(rut)
                    : normalizar(opcion.dataset.nombre || opcion.textContent).includes(consulta);
            }).slice(0, 10).forEach(function (opcion) {
                var boton = document.createElement('button');
                boton.type = 'button';
                boton.className = 'list-group-item list-group-item-action';
                boton.textContent = opcion.textContent;
                boton.addEventListener('click', function () {
                    select.value = opcion.value;
                    select.dispatchEvent(new Event('change', { bubbles: true }));
                    input.value = opcion.dataset.nombre || opcion.textContent;
                    resultados.hidden = true;
                    input.setAttribute('aria-expanded', 'false');
                    input.focus();
                });
                resultados.appendChild(boton);
            });
        }
        resultados.hidden = !resultados.childElementCount;
        input.setAttribute('aria-expanded', String(!resultados.hidden));
    }

    function mostrarSeleccion(select) {
        var grupo = select.closest('[data-vecino-sugerencias]');
        if (!grupo) return;
        var opcion = select.selectedOptions[0];
        grupo.querySelector('[data-vecino-consulta]').value = opcion && opcion.value
            ? opcion.dataset.nombre || opcion.textContent : '';
    }

    function iniciarSugerencias(contenedor) {
        contenedor.querySelectorAll('[data-vecino-sugerencias] select').forEach(mostrarSeleccion);
    }

    document.addEventListener('sgr:modal-cargado', function (evento) {
        iniciarSugerencias(evento.detail.container);
    });
    document.addEventListener('DOMContentLoaded', function () { iniciarSugerencias(document); });
    document.addEventListener('change', function (evento) {
        if (evento.target.matches('[data-vecino-sugerencias] select')) mostrarSeleccion(evento.target);
    });

    document.addEventListener('keydown', function (event) {
        var grupo = event.target.closest('[data-vecino-sugerencias]');
        if (!grupo || event.key !== 'Escape') return;
        var resultados = grupo.querySelector('[data-vecino-resultados]');
        if (resultados.hidden) return;
        event.stopPropagation();
        resultados.hidden = true;
        var input = grupo.querySelector('[data-vecino-consulta]');
        input.setAttribute('aria-expanded', 'false');
        input.focus();
    });

    document.addEventListener('input', function (event) {
        var campo = event.target.closest('[data-vecino-form] [data-campo]');
        if (campo && campo.hasAttribute('aria-invalid')) {
            mostrarErrorCampo(campo.closest('[data-vecino-widget]'), campo, []);
        }
        var consulta = event.target.closest('[data-vecino-consulta]');
        if (consulta) sugerencias(consulta);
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

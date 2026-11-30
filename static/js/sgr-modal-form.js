/*
 * Formularios de crear/editar dentro de un modal único.
 * - Cualquier elemento con [data-modal-url] abre el modal y carga el formulario por fetch.
 * - El formulario ([data-modal-form]) se envía por fetch:
 *     · respuesta JSON {redirect}  -> navega al destino (guardado correcto)
 *     · respuesta HTML             -> reemplaza el cuerpo mostrando los errores por campo
 * - Tras inyectar contenido emite el evento "sgr:modal-cargado" para reiniciar
 *   los scripts específicos de cada formulario (permisos, password, dropzone).
 */
(function () {
    'use strict';

    function cargando() {
        return '<div class="sgr-skeleton sgr-skeleton-line sgr-skeleton-w-42"></div>' +
            '<div class="sgr-skeleton sgr-skeleton-line mt-3 sgr-skeleton-w-100"></div>' +
            '<div class="sgr-skeleton sgr-skeleton-line sgr-skeleton-w-92"></div>' +
            '<div class="sgr-skeleton sgr-skeleton-line sgr-skeleton-w-78"></div>' +
            '<div class="row g-3 mt-3">' +
            '<div class="col-6"><div class="sgr-skeleton sgr-skeleton-card sgr-skeleton-card-sm"></div></div>' +
            '<div class="col-6"><div class="sgr-skeleton sgr-skeleton-card sgr-skeleton-card-sm"></div></div>' +
            '</div>' +
            '<div class="sgr-skeleton sgr-skeleton-line mt-3 sgr-skeleton-w-30"></div>';
    }

    function getModal() {
        var el = document.getElementById('sgrModalForm');
        if (!el || !window.bootstrap) {
            return null;
        }
        return el;
    }

    function inyectar(html) {
        var body = document.getElementById('sgrModalFormBody');
        if (!body) {
            return;
        }
        body.innerHTML = html;
        var modalEl = getModal();
        var modalDialog = modalEl && modalEl.querySelector('.modal-dialog');
        var esPeriodo = Boolean(body.querySelector('form[data-periodo-edit-form]'));
        var esCompromiso = Boolean(body.querySelector('form[data-compromiso-edit-form]'));
        if (modalEl) {
            modalEl.classList.toggle('modal-compromiso', esCompromiso);
        }
        if (modalDialog) {
            modalDialog.classList.toggle('modal-xl', esCompromiso || esPeriodo);
            modalDialog.classList.toggle('modal-lg', !esCompromiso && !esPeriodo);
        }
        document.dispatchEvent(new CustomEvent('sgr:modal-cargado', { detail: { container: body } }));
        var primero = body.querySelector('.text-danger, .is-invalid, input:not([type=hidden]), select, textarea');
        if (primero && primero.focus) {
            primero.focus();
        }
    }

    function cerrarModal() {
        var modalEl = getModal();
        if (modalEl && window.bootstrap) {
            window.bootstrap.Modal.getOrCreateInstance(modalEl).hide();
        }
    }

    function alerta(mensaje, titulo) {
        if (window.Swal) {
            window.Swal.fire({
                title: titulo || 'Acción no permitida',
                text: mensaje,
                icon: 'error',
                confirmButtonText: 'Aceptar',
                confirmButtonColor: '#990000',
            });
        } else {
            window.alert(mensaje);
        }
    }

    function aplicarFragmento(data) {
        if (data.html && data.target) {
            var contenedor = document.querySelector(data.target);
            if (contenedor) {
                contenedor.insertAdjacentHTML('afterbegin', data.html);
            }
        }
        if (data.html && data.selector) {
            var actual = document.querySelector(data.selector);
            if (actual) {
                actual.outerHTML = data.html;
            }
        }
        if (data.vecino) {
            document.querySelectorAll('select[data-vecino-select]').forEach(function (select) {
                if (select.querySelector('option[value="' + data.vecino.value + '"]')) {
                    return;
                }
                var territorio = select.getAttribute('data-territorio');
                if (territorio && String(data.vecino.territorio) !== territorio) {
                    return;
                }
                var opcion = new Option(data.vecino.label, data.vecino.value, true, true);
                opcion.dataset.nombre = data.vecino.label || '';
                opcion.dataset.telefono = data.vecino.telefono || '';
                opcion.dataset.rut = data.vecino.rut || '';
                select.add(opcion);
                select.dispatchEvent(new Event('change', { bubbles: true }));
            });
        }
    }

    function abrir(url, titulo) {
        var modalEl = getModal();
        if (!modalEl) {
            window.location = url;
            return;
        }
        var tituloEl = document.getElementById('sgrModalFormTitulo');
        if (tituloEl) {
            tituloEl.textContent = titulo || 'Formulario';
        }
        var body = document.getElementById('sgrModalFormBody');
        if (body) {
            body.innerHTML = cargando();
        }
        window.bootstrap.Modal.getOrCreateInstance(modalEl).show();

        fetch(url, { headers: { 'X-Requested-With': 'XMLHttpRequest' } })
            .then(function (resp) {
                if (resp.status === 403) {
                    return resp.json().catch(function () { return {}; }).then(function (data) {
                        cerrarModal();
                        alerta((data && data.error) || 'No tienes permisos para realizar esta acción.');
                        return null;
                    });
                }
                return resp.text();
            })
            .then(function (html) {
                if (html === null) {
                    return;
                }
                inyectar(html);
            })
            .catch(function () {
                if (body) {
                    body.innerHTML = '<div class="alert alert-danger">No se pudo cargar el formulario. Intente nuevamente.</div>';
                }
            });
    }

    document.addEventListener('click', function (ev) {
        var trigger = ev.target.closest('[data-modal-url]');
        if (!trigger) {
            return;
        }
        ev.preventDefault();
        abrir(trigger.getAttribute('data-modal-url'), trigger.getAttribute('data-modal-title'));
    });

    window.sgrAbrirModal = abrir;

    document.addEventListener('input', function (ev) {
        var search = ev.target.closest('[data-area-apoyo-user-search]');
        if (!search) {
            return;
        }

        var widget = search.closest('[data-area-apoyo-users]');
        if (!widget) {
            return;
        }

        var termino = search.value.trim().toLocaleLowerCase();
        var visibles = 0;
        widget.querySelectorAll('[data-area-apoyo-user-option]').forEach(function (opcion) {
            var coincide = (opcion.getAttribute('data-username') || '').toLocaleLowerCase().includes(termino);
            opcion.hidden = !coincide;
            visibles += coincide ? 1 : 0;
        });

        var sinResultados = widget.querySelector('[data-area-apoyo-user-empty]');
        if (sinResultados) {
            sinResultados.hidden = visibles > 0;
        }
    });

    document.addEventListener('sgr:modal-cargado', function (evento) {
        var adjuntos = evento.detail.container.querySelector('[data-adjuntos-compromiso]');
        if (!adjuntos) return;
        var directas = Number(adjuntos.dataset.directas);
        document.querySelectorAll('[data-total-adjuntos="' + adjuntos.dataset.adjuntosCompromiso + '"]').forEach(function (total) {
            total.textContent = total.hasAttribute('data-solo-directas')
                ? directas : directas + Number(adjuntos.dataset.actividades);
        });
    });
    document.addEventListener('change', function (evento) {
        var campo = evento.target.closest('#archivos-compromiso');
        if (campo && campo.files.length) campo.form.requestSubmit();
    });

    document.addEventListener('submit', function (ev) {
        var form = ev.target;
        if (!form.hasAttribute('data-modal-form') || !form.closest('#sgrModalFormBody')) {
            return;
        }
        ev.preventDefault();
        if (form.matches('[data-eliminar-adjunto]') && !window.confirm('¿Enviar esta evidencia a la papelera?')) return;
        var datos = new FormData(form, ev.submitter || undefined);
        var adjuntos = form.querySelector('#archivos-compromiso');
        if (adjuntos) {
            if (adjuntos.disabled) return;
            adjuntos.disabled = true;
            form.querySelector('[data-cargando-adjuntos]').hidden = false;
        }
        var submitBtn = ev.submitter || form.querySelector('[type=submit]');
        if (submitBtn) {
            submitBtn.disabled = true;
        }
        var action = form.getAttribute('action') || window.location.href;
        fetch(action, {
            method: 'POST',
            body: datos,
            headers: { 'X-Requested-With': 'XMLHttpRequest' },
        })
            .then(function (resp) {
                var tipo = resp.headers.get('Content-Type') || '';
                if (resp.status === 403) {
                    return resp.json().catch(function () { return {}; }).then(function (data) {
                        if (submitBtn) {
                            submitBtn.disabled = false;
                        }
                        cerrarModal();
                        alerta((data && data.error) || 'No tienes permisos para realizar esta acción.');
                        return null;
                    });
                }
                if (tipo.indexOf('application/json') !== -1) {
                    return resp.json().then(function (data) {
                        if (data && data.ok) {
                            if (data.recargar) {
                                cerrarModal();
                                if (window.sgrLiveRefrescar && document.querySelector('[data-live-url]')) {
                                    window.sgrLiveRefrescar();
                                    if (window.sgrNotificar) {
                                        window.sgrNotificar(
                                            'Guardado',
                                            data.mensaje || 'Los cambios se actualizaron en la página.',
                                            'success',
                                        );
                                    }
                                } else {
                                    window.location.reload();
                                }
                                return null;
                            }
                            aplicarFragmento(data);
                            cerrarModal();
                            if (window.sgrNotificar) {
                                window.sgrNotificar(
                                    'Guardado',
                                    data.mensaje || 'Los cambios se guardaron correctamente.',
                                    'success',
                                );
                            }
                            return null;
                        }
                        if (data && data.redirect) {
                            var mismaPagina = false;
                            try {
                                mismaPagina = new URL(data.redirect, window.location.origin).pathname
                                    === window.location.pathname;
                            } catch (error) {
                                mismaPagina = false;
                            }
                            if (mismaPagina && window.sgrLiveRefrescar
                                    && document.querySelector('[data-live-url]')) {
                                cerrarModal();
                                window.sgrLiveRefrescar();
                                if (window.sgrNotificar) {
                                    window.sgrNotificar(
                                        'Guardado',
                                        'Los cambios se actualizaron en la página.',
                                        'success',
                                    );
                                }
                                return null;
                            }
                            window.location = data.redirect;
                            return null;
                        }
                        if (data && (data.error || data.mensaje)) {
                            alerta(data.error || data.mensaje, 'No se pudo guardar');
                            if (submitBtn) {
                                submitBtn.disabled = false;
                            }
                            return null;
                        }
                        return '';
                    });
                }
                return resp.text();
            })
            .then(function (html) {
                if (html !== null && html !== undefined) {
                    inyectar(html);
                }
            })
            .catch(function () {
                if (adjuntos) {
                    adjuntos.disabled = false;
                    form.querySelector('[data-cargando-adjuntos]').hidden = true;
                }
                if (submitBtn) {
                    submitBtn.disabled = false;
                }
                if (window.Swal) {
                    window.Swal.fire({
                        title: 'Error',
                        text: 'No se pudo enviar el formulario. Intente nuevamente.',
                        icon: 'error',
                        confirmButtonText: 'Aceptar',
                        confirmButtonColor: '#990000',
                    });
                } else {
                    window.alert('No se pudo enviar el formulario. Intente nuevamente.');
                }
            });
    });
})();

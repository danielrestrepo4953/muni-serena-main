/*
 * Búsqueda, paginación y filtros sin recargar la página.
 *
 * - form[data-smart-search]: envía el formulario solo (debounce 300 ms) al escribir.
 * - form[data-ajax-search]: reemplaza únicamente el fragmento indicado en data-search-target.
 * - select[name="per_page"] y los enlaces del paginador dentro de #sgr-contenido.
 *
 * Cuando la respuesta no trae el contenedor esperado (por ejemplo, si la sesión
 * expiró y el servidor responde con el login) se navega normalmente.
 */
(function () {
    'use strict';

    var CONTENEDOR = 'sgr-contenido';
    var DEBOUNCE_MS = 300;

    function contenedor() {
        return document.getElementById(CONTENEDOR);
    }

    function esFormularioDeFiltro(form) {
        if (!form || !form.matches) return false;
        if ((form.getAttribute('method') || 'get').toLowerCase() !== 'get') return false;
        return Boolean(form.querySelector('input[name="q"], select[name="per_page"]'));
    }

    function urlDeFormulario(form) {
        var url = new URL(form.getAttribute('action') || window.location.href, window.location.origin);
        var parametros = new URLSearchParams();
        new FormData(form).forEach(function (valor, clave) {
            if (valor !== '' && valor !== null) parametros.append(clave, valor);
        });
        parametros.delete('page');
        Array.from(parametros.keys()).forEach(function (clave) {
            if (clave.indexOf('page_') === 0) parametros.delete(clave);
        });
        url.search = parametros.toString();
        return url.toString();
    }

    function devolverFoco(identificador) {
        if (!identificador) return;
        var input = document.getElementById(identificador);
        if (!input) return;
        input.focus();
        if (typeof input.setSelectionRange === 'function') {
            var fin = input.value.length;
            try {
                input.setSelectionRange(fin, fin);
            } catch (error) {
                // Los tipos de input sin selección de texto (p. ej. email) lanzan aquí.
            }
        }
    }

    function formulariosLocales() {
        return document.querySelectorAll('form[data-local-search]');
    }

    function reemplazarContenido(html, url, foco, registrarHistorial) {
        var nuevo = new DOMParser().parseFromString(html, 'text/html').getElementById(CONTENEDOR);
        var actual = contenedor();
        if (!nuevo || !actual) {
            window.location.assign(url);
            return;
        }
        actual.innerHTML = nuevo.innerHTML;
        if (registrarHistorial) {
            history.pushState({ sgrContenido: true }, '', url);
        }
        document.dispatchEvent(new CustomEvent('sgr:contenido-cargado'));
        devolverFoco(foco);
    }

    function cargar(url, foco, registrarHistorial) {
        fetch(url, {
            headers: { 'X-Requested-With': 'XMLHttpRequest' },
            credentials: 'same-origin',
        })
            .then(function (respuesta) {
                return respuesta.ok ? respuesta.text() : null;
            })
            .then(function (html) {
                if (html === null) {
                    window.location.assign(url);
                    return;
                }
                reemplazarContenido(html, url, foco, registrarHistorial !== false);
            })
            .catch(function () {
                window.location.assign(url);
            });
    }

    function cargarFragmento(form, foco) {
        var destino = document.querySelector(form.dataset.searchTarget);
        var input = form.querySelector('input[name="q"]');
        if (!destino || !input) return;
        var url = new URL(form.getAttribute('action') || window.location.href, window.location.origin);
        url.searchParams.set('q', input.value.trim());
        fetch(url.toString(), {
            headers: { 'X-Requested-With': 'XMLHttpRequest' },
            credentials: 'same-origin',
        })
            .then(function (respuesta) {
                return respuesta.ok ? respuesta.text() : null;
            })
            .then(function (html) {
                if (html === null) {
                    window.location.assign(url.toString());
                    return;
                }
                destino.innerHTML = html;
                document.dispatchEvent(new CustomEvent('sgr:contenido-cargado'));
                devolverFoco(foco);
            })
            .catch(function () {
                window.location.assign(url.toString());
            });
    }

    /*
     * Reemplaza solo los resultados posteriores al buscador, no el formulario
     * completo. Así el input conserva el foco y el texto mientras llegan datos.
     */
    var solicitudes = new WeakMap();

    function formularioDeLaRespuesta(actual, nuevoContenedor) {
        var candidatos = nuevoContenedor.querySelectorAll('form[data-smart-search]');
        var accion = actual.getAttribute('action') || '';
        for (var i = 0; i < candidatos.length; i += 1) {
            if ((candidatos[i].getAttribute('action') || '') === accion) return candidatos[i];
        }
        var actuales = document.querySelectorAll('#sgr-contenido form[data-smart-search]');
        var indice = Array.prototype.indexOf.call(actuales, actual);
        if (indice >= 0 && candidatos[indice]) return candidatos[indice];
        return candidatos[0] || null;
    }

    function reemplazarResultados(form, nuevoContenedor) {
        var nuevoForm = formularioDeLaRespuesta(form, nuevoContenedor);
        var padre = form.parentNode;
        if (!nuevoForm || !padre) return false;
        while (form.nextSibling) padre.removeChild(form.nextSibling);
        var nodo = nuevoForm.nextSibling;
        while (nodo) {
            var siguiente = nodo.nextSibling;
            padre.appendChild(document.importNode(nodo, true));
            nodo = siguiente;
        }
        return true;
    }

    function estadoBusqueda(form, mensaje) {
        var visible = form.querySelector('[data-search-feedback]');
        if (visible) visible.textContent = mensaje || '';
        var oculto = form.querySelector('[data-search-status]');
        if (oculto) oculto.textContent = mensaje || '';
    }

    function cargarResultados(form, destinoURL, historial) {
        var input = form.querySelector('input[name="q"]');
        if (!input) return;
        var agenda = form.dataset.smartTarget === '#agenda-resultados';
        var social = form.dataset.smartTarget === '#social-resultados';
        var vecinos = form.dataset.smartTarget === '#vecinos-resultados';
        var parcial = agenda || social || vecinos;
        var url = destinoURL || urlDeFormulario(form);
        if (vecinos && !destinoURL) {
            var filas = new URL(location.href).searchParams.get('per_page');
            if (filas) {
                var consultaVecinos = new URL(url);
                consultaVecinos.searchParams.set('per_page', filas);
                url = consultaVecinos.href;
            }
        }
        if (agenda && !destinoURL) {
            var actualURL = new URL(location.href);
            ['estado', 'vence'].forEach(function (clave) {
                actualURL.searchParams.getAll(clave).forEach(function (valor) {
                    var nuevoURL = new URL(url);
                    nuevoURL.searchParams.append(clave, valor);
                    url = nuevoURL.href;
                });
            });
        }
        var peticionURL = new URL(url, location.origin);
        if (agenda) peticionURL.searchParams.set('agenda_fragmento', '1');
        if (social) peticionURL.searchParams.set('social_fragmento', '1');
        var anterior = solicitudes.get(form);
        if (anterior) anterior.abort();
        var controlador = new AbortController();
        solicitudes.set(form, controlador);
        form.setAttribute('aria-busy', 'true');
        estadoBusqueda(form, 'Buscando…');
        if (!parcial && window.sgrEsqueleto) window.sgrEsqueleto.mostrar();

        fetch(peticionURL, {
            headers: { 'X-Requested-With': 'XMLHttpRequest' },
            credentials: 'same-origin',
            signal: controlador.signal,
        })
            .then(function (respuesta) {
                if (!respuesta.ok) {
                    throw new Error('No se pudo buscar.');
                }
                return respuesta.text();
            })
            .then(function (html) {
                if (controlador.signal.aborted) return;
                var nuevo = new DOMParser().parseFromString(html, 'text/html');
                var nuevoContenedor = nuevo.getElementById(CONTENEDOR);
                var actual = contenedor();
                if (!parcial && (!nuevoContenedor || !actual)) {
                    window.location.assign(url);
                    return;
                }
                if (form.dataset.smartTarget) {
                    var destino = document.querySelector(form.dataset.smartTarget);
                    var origen = nuevo.querySelector(form.dataset.smartTarget);
                    if (!destino || !origen) throw new Error('No se pudieron actualizar los resultados.');
                    destino.innerHTML = origen.innerHTML;
                } else if (!reemplazarResultados(form, nuevoContenedor)) {
                    actual.innerHTML = nuevoContenedor.innerHTML;
                }
                if (historial === 'push') history.pushState({sgrContenido: true}, '', url);
                else if (historial !== 'none') history.replaceState({sgrContenido: true}, '', url);
                document.dispatchEvent(new CustomEvent('sgr:contenido-cargado'));
                if (!parcial) devolverFoco(input.id);
                if (vecinos) {
                    var resumen = destino.querySelector('[data-resumen-resultados]');
                    var alcance = document.querySelector('#alcance-listado-local');
                    if (alcance) alcance.form.elements.next.value = location.pathname + location.search + '#resumen-vecinos';
                    if (historial === 'push' && document.activeElement === document.body) {
                        estadoBusqueda(form, '');
                        resumen.focus();
                    } else {
                        estadoBusqueda(form, resumen.textContent);
                    }
                } else {
                    estadoBusqueda(form, '');
                }
            })
            .catch(function (error) {
                if (error && error.name === 'AbortError') return;
                estadoBusqueda(form, 'No se pudo completar la búsqueda. Intenta nuevamente.');
            })
            .finally(function () {
                if (solicitudes.get(form) !== controlador) return;
                form.removeAttribute('aria-busy');
                if (!parcial && window.sgrEsqueleto) window.sgrEsqueleto.ocultar();
            });
    }

    // Búsqueda en vivo sobre los buscadores de los listados.
    var temporizadores = new WeakMap();
    document.addEventListener('input', function (evento) {
        var objetivo = evento.target;
        if (!objetivo || !objetivo.closest || !objetivo.matches('input[name="q"]')) return;
        var form = objetivo.closest('form[data-smart-search], form[data-ajax-search]');
        if (!form) return;
        window.clearTimeout(temporizadores.get(form));
        temporizadores.set(form, window.setTimeout(function () {
            if (form.dataset.smartSearch !== undefined) {
                cargarResultados(form);
            } else {
                cargarFragmento(form, objetivo.id);
            }
        }, DEBOUNCE_MS));
    });

    document.addEventListener('submit', function (evento) {
        var form = evento.target;
        if (!esFormularioDeFiltro(form)) return;
        var input = form.querySelector('input[name="q"]');
        var foco = input ? input.id : null;
        if (form.dataset.smartSearch !== undefined) {
            evento.preventDefault();
            cargarResultados(form);
            return;
        }
        if (form.dataset.ajaxSearch !== undefined && form.dataset.searchTarget) {
            evento.preventDefault();
            cargarFragmento(form, foco);
            return;
        }
        if (!contenedor()) return;
        evento.preventDefault();
        cargar(urlDeFormulario(form), foco);
    });

    document.addEventListener('change', function (evento) {
        var select = evento.target;
        var agenda = document.querySelector('form[data-smart-target="#agenda-resultados"]');
        if (agenda && select.matches('[data-agenda-vencimiento]')) {
            var destino = new URL(location.href);
            destino.searchParams.delete('compromiso');
            destino.searchParams.delete('vence');
            var consulta = agenda.querySelector('[name=q]').value.trim();
            if (consulta) destino.searchParams.set('q', consulta);
            else destino.searchParams.delete('q');
            Array.from(destino.searchParams.keys()).forEach(function (clave) {
                if (clave === 'page' || clave.indexOf('page_') === 0) destino.searchParams.delete(clave);
            });
            window.clearTimeout(temporizadores.get(agenda));
            if (select.value) destino.searchParams.set('vence', select.value);
            cargarResultados(agenda, destino.href, 'push');
            return;
        }
        if (!select || !select.matches || !select.matches('#sgr-contenido select[name="per_page"]')) return;
        if (!select.form) return;
        if (agenda && select.closest('#agenda-resultados')) {
            cargarResultados(agenda, urlDeFormulario(select.form), 'push');
            return;
        }
        var social = document.querySelector('form[data-smart-target="#social-resultados"], form[data-smart-target="#vecinos-resultados"]');
        if (social && select.closest('#social-resultados, #vecinos-resultados')) {
            var urlSocial = new URL(urlDeFormulario(select.form));
            var consultaSocial = social.querySelector('[name=q]').value.trim();
            if (consultaSocial) urlSocial.searchParams.set('q', consultaSocial);
            else urlSocial.searchParams.delete('q');
            window.clearTimeout(temporizadores.get(social));
            cargarResultados(social, urlSocial.href, 'push');
            return;
        }
        // El paginador envía con form.submit(), que no dispara el evento submit.
        cargar(urlDeFormulario(select.form), null);
    });

    document.addEventListener('click', function (evento) {
        var objetivo = evento.target;
        if (!objetivo || !objetivo.closest) return;
        var filtroAgenda = objetivo.closest('#agenda-resultados [data-agenda-filtro], #agenda-resultados nav[aria-label="Filtros rápidos de compromisos"] a, #agenda-resultados a.sgr-chip, #agenda-resultados nav.sgr-paginador a');
        var agenda = document.querySelector('form[data-smart-target="#agenda-resultados"]');
        if (agenda && filtroAgenda && !filtroAgenda.target && !evento.ctrlKey && !evento.metaKey) {
            var destino = new URL(filtroAgenda.href);
            var consulta = agenda.querySelector('[name=q]').value.trim();
            if (consulta) destino.searchParams.set('q', consulta);
            else destino.searchParams.delete('q');
            destino.searchParams.delete('fragmento');
            destino.searchParams.delete('agenda_fragmento');
            window.clearTimeout(temporizadores.get(agenda));
            evento.preventDefault();
            cargarResultados(agenda, destino.href, 'push');
            return;
        }
        var paginacionSocial = objetivo.closest('#social-resultados nav.sgr-paginador a, #vecinos-resultados nav.sgr-paginador a');
        var social = document.querySelector('form[data-smart-target="#social-resultados"], form[data-smart-target="#vecinos-resultados"]');
        if (social && paginacionSocial && !paginacionSocial.target && !evento.ctrlKey && !evento.metaKey) {
            evento.preventDefault();
            var destinoSocial = new URL(paginacionSocial.href);
            destinoSocial.searchParams.delete('social_fragmento');
            var consultaSocial = social.querySelector('[name=q]').value.trim();
            if (consultaSocial) destinoSocial.searchParams.set('q', consultaSocial);
            else destinoSocial.searchParams.delete('q');
            window.clearTimeout(temporizadores.get(social));
            cargarResultados(social, destinoSocial.href, 'push');
            return;
        }
        var enlace = objetivo.closest('#sgr-contenido a.sgr-chip, #sgr-contenido nav.sgr-paginador a');
        if (!enlace || enlace.target) return;
        var href = enlace.getAttribute('href');
        if (!href || href === '#') return;
        var url;
        try {
            url = new URL(href, window.location.href);
        } catch (error) {
            return;
        }
        if (url.origin !== window.location.origin) return;
        evento.preventDefault();
        cargar(url.toString(), null);
    });

    window.addEventListener('popstate', function () {
        var agenda = document.querySelector('form[data-smart-target="#agenda-resultados"]');
        if (agenda && window.location.pathname === '/agenda/kanban/') {
            agenda.querySelector('[name=q]').value = new URL(location.href).searchParams.get('q') || '';
            cargarResultados(agenda, location.href, 'none');
            return;
        }
        var social = document.querySelector('form[data-smart-target="#social-resultados"], form[data-smart-target="#vecinos-resultados"]');
        if (social && new URL(social.action).pathname === location.pathname) {
            social.querySelector('[name=q]').value = new URL(location.href).searchParams.get('q') || '';
            cargarResultados(social, location.href, 'none');
        } else if (contenedor()) cargar(window.location.href, null, false);
    });

    // Filtro local en el cliente, sin recargar la página.
    formulariosLocales().forEach(function (form) {
        var input = form.querySelector('input[type="search"]');
        var target = document.querySelector(form.dataset.searchTarget);
        var count = document.querySelector(form.dataset.searchCount);
        var empty = document.querySelector(form.dataset.searchEmpty);
        if (!input || !target) return;

        var rows = Array.from(target.querySelectorAll('[data-search-row]'));
        var filtrar = function () {
            var query = String(input.value).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase();
            var visibles = 0;
            rows.forEach(function (row) {
                var coincide = row.textContent.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase().indexOf(query) !== -1;
                row.classList.toggle('d-none', !coincide);
                if (coincide) visibles += 1;
            });
            if (empty) empty.classList.toggle('d-none', visibles !== 0);
            if (count) {
                count.textContent = query
                    ? 'Mostrando ' + visibles + ' de ' + rows.length + ' resultados'
                    : 'Mostrando ' + visibles + ' registros de ejemplo';
            }
        };

        form.addEventListener('submit', function (evento) { evento.preventDefault(); });
        input.addEventListener('input', filtrar);
        filtrar();
    });

    document.addEventListener('keydown', function (evento) {
        if (!(evento.ctrlKey || evento.metaKey) || evento.key.toLowerCase() !== 'k') return;
        var input = document.querySelector('input[type="search"]');
        if (!input) return;
        evento.preventDefault();
        input.focus();
        input.select();
    });
})();

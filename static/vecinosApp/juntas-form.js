(function () {
    'use strict';

    function inicializar(widget) {
        if (widget.dataset.directivaLista) return;
        widget.dataset.directivaLista = 'true';
        var territorio = widget.closest('form').querySelector('[data-junta-territorio]');
        var selector = widget.querySelector('[data-junta-vecino-select]');
        var entrada = widget.querySelector('[data-directiva-consulta]');
        var resultados = widget.querySelector('[data-directiva-resultados]');
        var estado = widget.querySelector('[data-directiva-estado]');
        var espera;
        var solicitud;

        function cerrar() {
            clearTimeout(espera);
            if (solicitud) solicitud.abort();
            resultados.replaceChildren();
            resultados.hidden = true;
            entrada.setAttribute('aria-expanded', 'false');
        }

        function mostrarSeleccion() {
            cerrar();
            entrada.value = selector.value ? selector.selectedOptions[0].text : '';
            estado.textContent = territorio.value ? '' : 'Selecciona una delegación para buscar vecinos.';
        }

        function elegir(vecino, delegacion) {
            var opcion = new Option(vecino.rut ? vecino.nombre + ' · ' + vecino.rut : vecino.nombre,
                vecino.id, true, true);
            opcion.dataset.territorio = delegacion;
            selector.options.length = 1;
            selector.add(opcion);
            selector.dispatchEvent(new Event('change', { bubbles: true }));
            entrada.focus();
        }

        entrada.addEventListener('input', function () {
            cerrar();
            selector.value = '';
            var consulta = entrada.value.trim();
            var delegacion = territorio.value;
            estado.textContent = !delegacion ? 'Selecciona una delegación para buscar vecinos.' : '';
            if (!delegacion || consulta.length < 2) return;

            espera = setTimeout(async function () {
                solicitud = new AbortController();
                var signal = solicitud.signal;
                var url = new URL(widget.dataset.directivaBusqueda, window.location.origin);
                url.searchParams.set('q', consulta);
                url.searchParams.set('territorio', delegacion);
                try {
                    var respuesta = await fetch(url, { signal: signal });
                    if (!respuesta.ok) throw new Error('Error al buscar.');
                    var datos = await respuesta.json();
                    if (signal.aborted || territorio.value !== delegacion) return;
                    datos.results.forEach(function (vecino) {
                        var boton = document.createElement('button');
                        boton.type = 'button';
                        boton.className = 'list-group-item list-group-item-action';
                        boton.textContent = vecino.rut ? vecino.nombre + ' · ' + vecino.rut : vecino.nombre;
                        boton.addEventListener('click', function () { elegir(vecino, delegacion); });
                        resultados.appendChild(boton);
                    });
                    resultados.hidden = !datos.results.length;
                    entrada.setAttribute('aria-expanded', String(!resultados.hidden));
                    estado.textContent = datos.results.length ? '' : 'No hay coincidencias en esta delegación.';
                } catch (error) {
                    if (!signal.aborted) estado.textContent = 'No se pudo buscar. Intenta nuevamente.';
                }
            }, 200);
        });

        widget.addEventListener('keydown', function (event) {
            if (event.key === 'Escape' && !resultados.hidden) {
                event.preventDefault();
                event.stopPropagation();
                cerrar();
                entrada.focus();
            } else if (event.key === 'ArrowDown' && !resultados.hidden && event.target === entrada) {
                event.preventDefault();
                resultados.querySelector('button').focus();
            } else if (event.key === 'Enter' && event.target === entrada) {
                event.preventDefault();
                var primero = resultados.querySelector('button');
                if (primero) primero.focus();
            }
        });
        selector.addEventListener('change', mostrarSeleccion);
        territorio.addEventListener('change', function () {
            var actual = selector.selectedOptions[0];
            if (actual && actual.dataset.territorio !== territorio.value) selector.value = '';
            mostrarSeleccion();
        });
        mostrarSeleccion();
    }

    function inicializarFormulario(root) {
        root.querySelectorAll('[data-directiva-busqueda]').forEach(inicializar);
    }

    inicializarFormulario(document);
    document.addEventListener('sgr:modal-cargado', function (event) {
        inicializarFormulario(event.detail.container);
    });
})();

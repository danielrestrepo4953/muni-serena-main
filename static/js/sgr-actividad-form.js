(function () {
    'use strict';

    function inicializar(root) {
        root.querySelectorAll('[data-form-actividad]').forEach(function (panel) {
            if (panel.dataset.inicializado) return;
            panel.dataset.inicializado = '1';
            const territorio = panel.querySelector('[name="delegacion"]');
            const funcionario = panel.querySelector('[name="funcionario"]');
            const item = panel.querySelector('[name="item"]');
            const compromiso = panel.querySelector('[name="compromiso"]');
            const vecino = panel.querySelector('[name="vecino"]');
            const contacto = panel.querySelector('[name="contacto"]');
            const telefono = panel.querySelector('[name="telefono"]');
            const buscar = panel.querySelector('[data-buscar-vecino-actividad]');
            const resultados = panel.querySelector('[data-resultados-vecino-actividad]');
            const alta = panel.querySelector('[data-alta-vecino-actividad]');
            if (vecino.value) buscar.value = vecino.selectedOptions[0].textContent.trim();

            function seleccionar(datos) {
                vecino.replaceChildren(new Option(datos.nombre, datos.value, true, true));
                buscar.value = datos.nombre;
                contacto.value = datos.nombre;
                telefono.value = datos.telefono || '';
                resultados.replaceChildren();
            }

            function urlOpciones() {
                const url = new URL(panel.dataset.opcionesUrl, location.origin);
                url.searchParams.set('delegacion', territorio.value);
                url.searchParams.set('funcionario', funcionario.value);
                return url;
            }

            let solicitud;
            let demora;
            buscar.addEventListener('input', function () {
                clearTimeout(demora);
                if (solicitud) solicitud.abort();
                vecino.value = '';
                contacto.value = '';
                telefono.value = '';
                resultados.replaceChildren();
                if (!territorio.value || buscar.value.trim().length < 2) return;
                demora = setTimeout(async function () {
                    solicitud = new AbortController();
                    const url = urlOpciones();
                    url.searchParams.set('q', buscar.value.trim());
                    try {
                        const respuesta = await fetch(url, {signal: solicitud.signal});
                        if (!respuesta.ok) throw new Error();
                        const datos = await respuesta.json();
                        resultados.replaceChildren();
                        for (const opcion of datos.vecinos || []) {
                            const boton = document.createElement('button');
                            boton.type = 'button';
                            boton.className = 'list-group-item list-group-item-action';
                            boton.textContent = opcion.label;
                            boton.addEventListener('click', function () { seleccionar(opcion); });
                            resultados.append(boton);
                        }
                        if (!resultados.children.length) resultados.textContent = 'Sin coincidencias.';
                    } catch (error) {
                        if (error.name !== 'AbortError') resultados.textContent = 'No se pudo buscar vecinos.';
                    }
                }, 230);
            });

            function reemplazar(select, opciones, texto) {
                const anterior = select.value;
                select.replaceChildren(new Option(texto, ''));
                for (const opcion of opciones) select.add(new Option(opcion.nombre, opcion.id));
                if (Array.from(select.options).some(opcion => opcion.value === anterior)) select.value = anterior;
            }

            let revision = 0;
            async function cargarOpciones(cambioTerritorio) {
                const actual = ++revision;
                if (cambioTerritorio) {
                    buscar.value = '';
                    buscar.dispatchEvent(new Event('input'));
                    reemplazar(funcionario, [], 'Selecciona funcionario');
                }
                reemplazar(item, [], 'Sin ítem asignado aún');
                reemplazar(compromiso, [], 'Sin compromiso asociado');
                if (!territorio.value) return;
                try {
                    const respuesta = await fetch(urlOpciones(), {cache: 'no-store'});
                    if (!respuesta.ok) throw new Error();
                    const datos = await respuesta.json();
                    if (actual !== revision) return;
                    if (cambioTerritorio) reemplazar(funcionario, datos.funcionarios, 'Selecciona funcionario');
                    reemplazar(item, datos.items, 'Sin ítem asignado aún');
                    reemplazar(compromiso, datos.compromisos, 'Sin compromiso asociado');
                } catch {
                    if (actual === revision) resultados.textContent = 'No se pudieron cargar las opciones de la actividad.';
                }
            }

            territorio.addEventListener('change', () => cargarOpciones(true));
            funcionario.addEventListener('change', () => cargarOpciones(false));
            if (!alta) return;
            panel.querySelector('[data-nuevo-vecino-actividad]').addEventListener('click', function () {
                alta.hidden = !alta.hidden;
            });
            panel.querySelector('[data-guardar-vecino-actividad]').addEventListener('click', async function (evento) {
                const boton = evento.currentTarget;
                const error = alta.querySelector('[data-error-alta-actividad]');
                error.textContent = '';
                if (!territorio.value) {
                    error.textContent = 'Selecciona primero una delegación.';
                    return;
                }
                const destino = territorio.value;
                const datos = new FormData();
                alta.querySelectorAll('[data-campo]').forEach(campo => datos.append(campo.dataset.campo, campo.value.trim()));
                datos.append('territorio', destino);
                datos.append('csrfmiddlewaretoken', panel.closest('form').querySelector('[name="csrfmiddlewaretoken"]').value);
                boton.disabled = true;
                try {
                    const respuesta = await fetch(panel.dataset.altaUrl, {method: 'POST', body: datos});
                    const registro = await respuesta.json();
                    if (!respuesta.ok || !registro.ok) throw new Error(registro.mensaje || 'No se pudo registrar al vecino.');
                    if (territorio.value === destino) seleccionar(registro.vecino);
                    alta.hidden = true;
                    alta.querySelectorAll('[data-campo]').forEach(campo => { campo.value = ''; });
                } catch (fallo) {
                    error.textContent = fallo.message;
                } finally {
                    boton.disabled = false;
                }
            });
        });
    }
    document.addEventListener('DOMContentLoaded', () => inicializar(document));
    document.addEventListener('sgr:modal-cargado', evento => inicializar(evento.detail.container));
})();

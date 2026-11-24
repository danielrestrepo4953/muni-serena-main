(function () {
    'use strict';

    var sortables = [];

    function iniciar() {
        var board = document.getElementById('cartas-kanban');
        var feedback = document.getElementById('cartas-kanban-feedback');
        if (!board || !feedback || board.dataset.cartasEditable !== 'true' || !window.Sortable) return;
        sortables.forEach(function (sortable) { sortable.destroy(); });
        sortables = [];

    function mostrarMensaje(texto, error) {
        feedback.textContent = texto;
        feedback.className = 'alert ' + (error ? 'alert-danger' : 'alert-success');
        feedback.classList.toggle('d-none', !texto);
    }

    function actualizarColumna(columna) {
        var cartas = columna.querySelectorAll('.carta-kanban-card');
        var contador = columna.parentElement.querySelector('[data-cartas-count]');
        var vacio = columna.querySelector('[data-cartas-empty]');
        if (contador) contador.textContent = cartas.length;
        if (vacio) {
            vacio.hidden = cartas.length > 0;
        } else if (cartas.length === 0) {
            vacio = document.createElement('p');
            vacio.className = 'text-muted small text-center my-3';
            vacio.setAttribute('data-cartas-empty', '');
            vacio.textContent = 'Sin cartas en este estado.';
            columna.appendChild(vacio);
        }
    }

    function restaurarTarjeta(tarjeta, origen, siguiente) {
        if (siguiente && siguiente.parentNode === origen) {
            origen.insertBefore(tarjeta, siguiente);
        } else {
            origen.appendChild(tarjeta);
        }
    }

    function guardarEstado(evento, origen, siguiente) {
        var tarjeta = evento.item;
        if (evento.from === evento.to) {
            restaurarTarjeta(tarjeta, origen, siguiente);
            return;
        }

        var form = tarjeta.querySelector('[data-carta-estado-form]');
        if (!form) {
            restaurarTarjeta(tarjeta, origen, siguiente);
            mostrarMensaje('No se pudo guardar el cambio de estado.', true);
            return;
        }

        var cuerpo = new FormData(form);
        cuerpo.set('estado', evento.to.dataset.cartaEstado);
        var url = new URL(form.action, window.location.href);
        url.search = window.location.search;
        mostrarMensaje('', false);
        sortables.forEach(function (sortable) { sortable.option('disabled', true); });

        fetch(url, {
            method: 'POST',
            body: cuerpo,
            headers: { 'X-Requested-With': 'XMLHttpRequest' },
            credentials: 'same-origin',
        })
            .then(function (respuesta) {
                return respuesta.json().then(function (datos) {
                    return { ok: respuesta.ok, datos: datos };
                });
            })
            .then(function (resultado) {
                if (!resultado.ok) {
                    restaurarTarjeta(tarjeta, origen, siguiente);
                    mostrarMensaje(resultado.datos.error || 'No se pudo cambiar el estado de la carta.', true);
                    if (window.sgrNotificar) {
                        window.sgrNotificar(
                            'No se pudo actualizar',
                            resultado.datos.error || 'Inténtalo nuevamente.',
                            'error',
                        );
                    }
                    actualizarColumna(origen);
                    actualizarColumna(evento.to);
                    sortables.forEach(function (sortable) { sortable.option('disabled', false); });
                    return;
                }

                if (resultado.datos.html) {
                    var contenedor = document.createElement('div');
                    contenedor.innerHTML = resultado.datos.html;
                    tarjeta.replaceWith(contenedor.firstElementChild);
                } else {
                    tarjeta.remove();
                }

                actualizarColumna(origen);
                actualizarColumna(evento.to);
                mostrarMensaje('Estado actualizado a ' + resultado.datos.estado + '.', false);
                if (window.sgrNotificar) {
                    window.sgrNotificar(
                        'Carta actualizada',
                        'Estado actualizado a ' + resultado.datos.estado + '.',
                        'success',
                    );
                }
                sortables.forEach(function (sortable) { sortable.option('disabled', false); });
            })
            .catch(function () {
                restaurarTarjeta(tarjeta, origen, siguiente);
                actualizarColumna(origen);
                actualizarColumna(evento.to);
                mostrarMensaje('No se pudo guardar el cambio. Verifique la conexión e inténtelo nuevamente.', true);
                if (window.sgrNotificar) {
                    window.sgrNotificar('Error', 'No se pudo guardar el cambio.', 'error');
                }
                sortables.forEach(function (sortable) { sortable.option('disabled', false); });
            });
    }

    board.querySelectorAll('.carta-kanban-dropzone').forEach(function (columna) {
        sortables.push(new Sortable(columna, {
            group: 'cartas-kanban',
            draggable: '.carta-kanban-card',
            handle: '.carta-drag-handle',
            sort: false,
            animation: 150,
            onStart: function (evento) {
                evento.item._cartaOrigen = evento.from;
                evento.item._cartaSiguiente = evento.item.nextElementSibling;
            },
            onEnd: function (evento) {
                var origen = evento.item._cartaOrigen;
                var siguiente = evento.item._cartaSiguiente;
                delete evento.item._cartaOrigen;
                delete evento.item._cartaSiguiente;
                guardarEstado(evento, origen, siguiente);
            },
        }));
    });
    }

    window.sgrCartasKanbanInit = iniciar;
    document.addEventListener('sgr:contenido-cargado', iniciar);
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', iniciar);
    } else {
        iniciar();
    }
})();

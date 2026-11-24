(function () {
    'use strict';

    var sortables = [];
    var changeBound = false;

    function elements() {
        var live = document.getElementById('kanban-live');
        return {
            live: live,
            columns: live ? live.querySelector('#kanban-columns') : null,
            feedback: document.getElementById('kanban-feedback')
        };
    }

    function showFeedback(message, isError) {
        var feedback = document.getElementById('kanban-feedback');
        if (!feedback) return;
        feedback.textContent = message || '';
        feedback.className = 'alert ' + (isError ? 'alert-danger' : 'alert-success');
        feedback.classList.toggle('d-none', !message);
    }

    function destroySortables() {
        sortables.forEach(function (sortable) { sortable.destroy(); });
        sortables = [];
    }

    function resetSortables(columns) {
        destroySortables();
        if (!window.Sortable || !columns) return;
        columns.querySelectorAll('.kanban-dropzone').forEach(function (dropzone) {
            sortables.push(new Sortable(dropzone, {
                group: 'compromisos-kanban',
                draggable: '[data-row]',
                handle: '.kanban-drag-handle',
                sort: false,
                animation: 150,
                onEnd: function (event) {
                    var destinationState = event.to.dataset.kanbanState;
                    if (event.from === event.to || !destinationState) return;
                    submitState(event.item, destinationState);
                }
            }));
        });
    }

    function submitState(card, state) {
        if (!card) {
            resetSortables(elements().columns);
            return;
        }
        var form = card.querySelector('form[action*="/estado/"]');
        if (!form) {
            resetSortables(elements().columns);
            return;
        }

        var formData = new FormData(form);
        formData.set('estado', state);
        var url = new URL(form.action, window.location.href);
        url.search = window.location.search;
        ['page_ingresado', 'page_pendiente', 'page_en_proceso', 'page_realizado'].forEach(function (key) {
            url.searchParams.delete(key);
        });
        showFeedback('', false);

        fetch(url, {
            method: 'POST',
            body: formData,
            headers: { 'X-Requested-With': 'XMLHttpRequest' },
            credentials: 'same-origin'
        }).then(function (response) {
            return response.json().then(function (data) {
                return { ok: response.ok, data: data };
            });
        }).then(function (result) {
            var current = elements();
            if (current.live && typeof result.data.html === 'string') {
                current.live.innerHTML = result.data.html;
                current = elements();
                document.dispatchEvent(new CustomEvent('sgr:contenido-cargado', {
                    detail: { container: current.live }
                }));
            }
            resetSortables(current.columns || elements().columns);

            var message = result.data.error || result.data.message || '';
            if (result.data.info && !result.data.activity_id) message += ' ' + result.data.info;
            showFeedback(message, !result.ok);
            if (window.sgrNotificar) {
                if (!result.ok) {
                    window.sgrNotificar(
                        'No se pudo actualizar',
                        message || 'Inténtalo nuevamente.',
                        'error',
                    );
                } else if (!result.data.activity_id) {
                    window.sgrNotificar(
                        'Compromiso actualizado',
                        message || 'Estado actualizado.',
                        'success',
                    );
                }
            }
            if (result.ok && window.sgrNotificarActividadCompromiso) {
                window.sgrNotificarActividadCompromiso(result.data);
            }
        }).catch(function () {
            if (window.sgrNotificar) {
                window.sgrNotificar('Error', 'No se pudo guardar el cambio.', 'error');
            }
            try {
                form.submit();
            } catch (error) {
                window.location.reload();
            }
        });
    }

    function onChange(event) {
        var select = event.target.closest('.kanban-dropzone select[name="estado"]');
        if (!select || !select.value) return;
        submitState(select.form.closest('[data-row]'), select.value);
    }

    function init() {
        var current = elements();
        if (!current.columns) return;
        resetSortables(current.columns);
        if (!changeBound) {
            document.addEventListener('change', onChange);
            changeBound = true;
        }
        var destacado = document.querySelector('.sgr-compromiso-destacado');
        var parametros = new URLSearchParams(window.location.search);
        if (destacado && parametros.get('compromiso')) {
            destacado.scrollIntoView({ block: 'center', behavior: 'smooth' });
        }
    }

    document.addEventListener('sgr:contenido-cargado', init);
    document.addEventListener('sgr:modal-cargado', init);
    document.addEventListener('DOMContentLoaded', init);
    init();
})();

(function () {
    var feedback = document.getElementById('tabla-feedback');
    if (!feedback) return;

    function mostrarMensaje(message, isError) {
        feedback.textContent = message || '';
        feedback.className = 'alert ' + (isError ? 'alert-danger' : 'alert-success');
        feedback.classList.toggle('d-none', !message);
    }

    document.addEventListener('change', function (event) {
        var select = event.target.closest('form[data-tabla-estado] select[name="estado"]');
        if (!select || !select.value) return;

        var form = select.form;
        var row = form.closest('tr');
        var estadoAnterior = row.dataset.currentState;
        var formData = new FormData(form);
        var url = new URL(form.action, window.location.href);
        var currentUrl = new URL(window.location.href);
        url.searchParams.set('vista', 'tabla');
        if (currentUrl.searchParams.has('q')) url.searchParams.set('q', currentUrl.searchParams.get('q'));
        select.disabled = true;
        mostrarMensaje('', false);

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
            if (!result.ok) {
                select.value = estadoAnterior;
                select.disabled = false;
                mostrarMensaje(result.data.error, true);
                if (window.sgrNotificar) {
                    window.sgrNotificar(
                        'No se pudo actualizar',
                        result.data.error || 'Inténtalo nuevamente.',
                        'error',
                    );
                }
                return;
            }

            var rowContainer = document.createElement('table');
            rowContainer.innerHTML = '<tbody>' + result.data.row_html + '</tbody>';
            var parsedRow = rowContainer.tBodies[0].rows[0];
            if (!parsedRow) throw new Error('Respuesta de fila inválida');
            row.replaceWith(parsedRow);
            mostrarMensaje(result.data.message, false);
            if (window.sgrNotificar && !result.data.activity_id) {
                window.sgrNotificar(
                    'Compromiso actualizado',
                    result.data.message || 'Estado actualizado.',
                    'success',
                );
            }
            if (window.sgrNotificarActividadCompromiso) {
                window.sgrNotificarActividadCompromiso(result.data);
            }
        }).catch(function () {
            if (select.isConnected) {
                select.value = estadoAnterior;
                select.disabled = false;
            }
            mostrarMensaje('No se pudo actualizar el compromiso. Inténtalo nuevamente.', true);
            if (window.sgrNotificar) {
                window.sgrNotificar('Error', 'No se pudo actualizar el compromiso.', 'error');
            }
        });
    });
})();
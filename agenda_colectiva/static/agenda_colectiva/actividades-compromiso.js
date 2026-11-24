(function () {
    'use strict';

    document.addEventListener('submit', function (event) {
        var form = event.target.closest('[data-cerrar-actividad]');
        if (!form) return;
        event.preventDefault();

        var boton = form.querySelector('button[type="submit"]');
        var contenidoOriginal = boton ? boton.innerHTML : '';
        if (boton) {
            boton.disabled = true;
            boton.innerHTML = 'Cerrando...';
        }

        fetch(form.action, {
            method: 'POST',
            body: new FormData(form),
            headers: { 'X-Requested-With': 'XMLHttpRequest' },
            credentials: 'same-origin'
        }).then(function (response) {
            return response.json().then(function (data) {
                return { ok: response.ok, data: data };
            });
        }).then(function (resultado) {
            if (!resultado.ok || !resultado.data.ok) {
                throw new Error(resultado.data.mensaje || 'No se pudo cerrar la actividad.');
            }
            var etiqueta = document.createElement('span');
            etiqueta.className = 'badge text-bg-secondary sgr-estado-actividad';
            etiqueta.textContent = 'Cerrada';
            form.replaceWith(etiqueta);
            if (window.sgrNotificar) {
                window.sgrNotificar('Actividad cerrada', resultado.data.mensaje, 'success');
            }
        }).catch(function (error) {
            if (window.sgrNotificar) {
                window.sgrNotificar('Error', error.message, 'error');
            }
            if (boton) {
                boton.disabled = false;
                boton.innerHTML = contenidoOriginal;
            }
        });
    });
})();

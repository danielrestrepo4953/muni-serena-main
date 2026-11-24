(function () {
    'use strict';

    // Envío automático de formularios sin onclick/onchange inline (CSP).
    document.addEventListener('change', function (evento) {
        var control = evento.target.closest('[data-auto-submit]');
        if (!control || !control.form) return;
        control.form.submit();
    });
})();

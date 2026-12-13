(function () {
    'use strict';

    // Envío automático de formularios sin onclick/onchange inline (CSP).
    document.addEventListener('change', function (evento) {
        var control = evento.target.closest('[data-auto-submit]');
        if (!control || !control.form) return;
        if (control.closest('#agenda-resultados') && document.querySelector('form[data-smart-target="#agenda-resultados"]')) return;
        if (control.closest('#social-resultados, #vecinos-resultados')) return;
        control.form.submit();
    });
})();

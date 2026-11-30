(function () {
    'use strict';

    document.addEventListener('submit', async function (event) {
        const formulario = event.target;
        const selector = formulario.querySelector('[data-selector-delegado]');
        if (!selector) return;
        const opcion = selector.selectedOptions[0];
        const confirmacion = formulario.querySelector('[name="confirmar_delegado"]');
        if (!opcion || !opcion.dataset.cambiarRol || confirmacion.value === opcion.value) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        if (formulario.dataset.confirmandoDelegado) return;
        formulario.dataset.confirmandoDelegado = '1';
        try {
            const respuesta = await Swal.fire({
                title: 'Cambiar rol a Delegado',
                text: 'La cuenta seleccionada pasará al rol Delegado al guardar.',
                icon: 'warning',
                target: formulario.closest('.modal') || document.body,
                showCancelButton: true,
                confirmButtonText: 'Continuar',
                cancelButtonText: 'Cancelar',
                focusCancel: true,
            });
            if (respuesta.isConfirmed && selector.value === opcion.value) {
                confirmacion.value = opcion.value;
                formulario.requestSubmit(event.submitter || undefined);
            }
        } finally {
            delete formulario.dataset.confirmandoDelegado;
        }
    }, true);

    document.addEventListener('change', function (event) {
        if (event.target.matches('[data-selector-delegado]')) {
            event.target.form.querySelector('[name="confirmar_delegado"]').value = '';
        }
    });
})();

(async function () {
    const BRAND = '#990000';
    let pendientes = Promise.resolve();
    window.sgrEncolarAlerta = function (opciones) {
        const resultado = pendientes.then(() => Swal.fire(opciones));
        pendientes = resultado.catch(() => {});
        return resultado;
    };

    if (document.body.dataset.inactividad === '1') {
        const minutos = document.body.dataset.inactividadMinutos || '10';
        await window.sgrEncolarAlerta({
            title: 'Sesión cerrada por inactividad',
            text: `Por seguridad, tu sesión se cerró tras ${minutos} minutos sin actividad. Vuelve a iniciar sesión.`,
            icon: 'warning',
            confirmButtonText: 'Entendido',
            confirmButtonColor: BRAND,
        });
    }

    const formularioPeriodo = document.querySelector('[data-alerta-periodo]');
    const erroresPeriodo = formularioPeriodo
        ? [...document.querySelectorAll('#sgr-messages [data-kind="error"], #sgr-messages [data-kind="danger"], [data-alerta-periodo] [data-kind]')]
        : [];
    erroresPeriodo.forEach((mensaje) => {
        formularioPeriodo.append(mensaje);
    });
    const messages = document.querySelectorAll(
        '#sgr-messages [data-kind], #sgr-form-errors:not([data-alerta-periodo]) [data-kind]'
    );
    const configurations = {
        success: { title: 'Operación Exitosa', icon: 'success' },
        error: { title: 'Error', icon: 'error' },
        danger: { title: 'Error', icon: 'error' },
        warning: { title: 'Advertencia', icon: 'warning' },
        info: { title: 'Información', icon: 'info' },
    };

    for (const message of messages) {
        const config = configurations[message.dataset.kind] || configurations.info;
        await window.sgrEncolarAlerta({
            ...config,
            text: message.textContent.trim(),
            confirmButtonText: 'Aceptar',
            confirmButtonColor: BRAND,
        });
    }

    async function alertaPermiso(resp) {
        let mensaje = 'No tienes permisos para realizar esta acción.';
        try {
            const data = await resp.json();
            if (data && data.error) mensaje = data.error;
        } catch (e) { /* respuesta sin JSON */ }
        await Swal.fire({
            title: 'Acción no permitida',
            text: mensaje,
            icon: 'error',
            confirmButtonText: 'Aceptar',
            confirmButtonColor: BRAND,
        });
    }

    window.sgrNotificar = function (titulo, texto, icono) {
        if (!window.Swal) return;
        window.Swal.fire({
            toast: true,
            position: 'top-end',
            icon: icono || 'success',
            title: titulo || 'Listo',
            text: texto || '',
            showConfirmButton: false,
            timer: 2600,
            timerProgressBar: true,
        });
    };

    document.addEventListener('sgr:notificar', function (event) {
        const detalle = event.detail || {};
        window.sgrNotificar(detalle.titulo, detalle.texto, detalle.icono);
    });

    function accionDestructiva(form, submitter) {
        const texto = [
            form.getAttribute('action') || '',
            submitter ? (submitter.textContent || submitter.value || '') : '',
            form.dataset.confirm || '',
        ].join(' ');
        return /eliminar|borrar|delete|desactivar|quitar/i.test(texto);
    }

    document.addEventListener('submit', async (event) => {
        const form = event.target.closest('form');
        if (!form || String(form.method).toLowerCase() !== 'post') return;
        if (form.dataset.confirmed === 'true') return;

        const submitter = event.submitter || form.querySelector('[type="submit"]');
        const destructiva = accionDestructiva(form, submitter);
        if (!form.hasAttribute('data-confirm') && !destructiva) return;

        event.preventDefault();
        const result = await Swal.fire({
            title: 'Confirmar acción',
            text: form.dataset.confirm || 'Esta acción eliminará o desactivará el registro. ¿Deseas continuar?',
            icon: 'warning',
            showCancelButton: true,
            confirmButtonText: 'Sí, continuar',
            cancelButtonText: 'Cancelar',
            confirmButtonColor: BRAND,
            cancelButtonColor: '#6c757d',
        });

        if (!result.isConfirmed) return;
        form.dataset.confirmed = 'true';

        // Eliminación dinámica: se envía por fetch; si el servidor confirma con JSON
        // se quita la fila del DOM sin recargar la página; si no, se navega al destino.
        if (form.hasAttribute('data-ajax-delete')) {
            try {
                const resp = await fetch(form.action, {
                    method: 'POST',
                    body: new FormData(form),
                    headers: { 'X-Requested-With': 'XMLHttpRequest' },
                });

                if (resp.status === 403) {
                    form.dataset.confirmed = 'false';
                    await alertaPermiso(resp);
                    return;
                }

                const data = await resp.json().catch(() => null);
                if (data && data.deleted) {
                    const fila = form.closest('[data-row]');
                    if (fila) {
                        const padre = fila.parentElement;
                        fila.remove();
                        await Swal.fire({
                            title: 'Eliminado',
                            text: data.mensaje || 'Registro eliminado correctamente.',
                            icon: 'success',
                            confirmButtonText: 'Aceptar',
                            confirmButtonColor: BRAND,
                        });
                        // Si ya no quedan filas, recargar para reflejar el estado vacío.
                        if (padre && !padre.querySelector('[data-row]')) {
                            window.location = data.redirect;
                        }
                    } else {
                        // Sin fila asociada (p. ej. activar/desactivar): recargar la lista.
                        await Swal.fire({
                            title: 'Listo',
                            text: data.mensaje || 'Acción completada.',
                            icon: 'success',
                            confirmButtonText: 'Aceptar',
                            confirmButtonColor: BRAND,
                        });
                        window.location = data.redirect;
                    }
                    return;
                }

                window.location = resp.url;
                return;
            } catch (e) {
                form.dataset.confirmed = 'false';
                await Swal.fire({ title: 'Error', text: 'No se pudo completar la acción.', icon: 'error' });
                return;
            }
        }

        // Formularios marcados con data-alert-403: se envían por fetch para poder
        // mostrar una alerta de permiso en vez de la página/panel 403.
        if (!form.hasAttribute('data-alert-403')) {
            if (submitter) {
                form.requestSubmit(submitter);
            } else {
                form.requestSubmit();
            }
            return;
        }

        try {
            const resp = await fetch(form.action, {
                method: 'POST',
                body: new FormData(form),
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
            });

            if (resp.status === 403) {
                form.dataset.confirmed = 'false';
                await alertaPermiso(resp);
                return;
            }

            window.location = resp.url;
        } catch (e) {
            form.dataset.confirmed = 'false';
            await Swal.fire({ title: 'Error', text: 'No se pudo completar la acción.', icon: 'error' });
        }
    });
})();

(function () {
    const indicador = document.querySelector('[data-periodo-actual-url]');
    const modal = document.getElementById('modal-periodo-actual');
    const estado = document.getElementById('estado-periodo-actual');
    if (!indicador || !modal || !estado) return;

    const dialogo = bootstrap.Modal.getOrCreateInstance(modal);
    const cuerpo = modal.querySelector('.modal-body');

    modal.addEventListener('hidden.bs.modal', () => {
        cuerpo.replaceChildren();
        indicador.focus();
    });

    indicador.addEventListener('click', async () => {
        if (indicador.getAttribute('aria-busy') === 'true' || modal.classList.contains('show')) return;
        indicador.setAttribute('aria-busy', 'true');
        estado.textContent = 'Cargando estadísticas…';

        try {
            const respuesta = await fetch(indicador.dataset.periodoActualUrl, { cache: 'no-store' });
            if (respuesta.status === 404) {
                indicador.classList.add('d-none');
                estado.textContent = 'Ya no hay un período de medición activo.';
                estado.focus();
                return;
            }
            if (!respuesta.ok || respuesta.redirected) throw new Error();

            const fragmento = new DOMParser().parseFromString(await respuesta.text(), 'text/html')
                .querySelector('[data-periodo-actual-contenido]');
            if (!fragmento) throw new Error();

            cuerpo.replaceChildren(fragmento);
            cuerpo.querySelectorAll('[data-bs-toggle="tab"]').forEach(
                (pestana) => bootstrap.Tab.getOrCreateInstance(pestana)
            );
            estado.textContent = '';
            dialogo.show(indicador);
        } catch {
            estado.textContent = 'No se pudieron cargar las estadísticas. Intenta nuevamente.';
        } finally {
            indicador.removeAttribute('aria-busy');
        }
    });
})();

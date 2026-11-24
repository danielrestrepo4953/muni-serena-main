(function () {
    function norm(texto) {
        return (texto || '')
            .normalize('NFD')
            .replace(/[\u0300-\u036f]/g, '')
            .toLowerCase();
    }

    function crearPaginador(pager, pagina, total, ir) {
        pager.replaceChildren();
        if (total <= 1) {
            return;
        }
        const item = (etiqueta, destino, deshabilitado, activo) => {
            const li = document.createElement('li');
            li.className = 'page-item' + (deshabilitado ? ' disabled' : '') + (activo ? ' active' : '');
            const control = document.createElement(deshabilitado || activo ? 'span' : 'button');
            control.className = 'page-link';
            control.textContent = etiqueta;
            if (!deshabilitado && !activo) {
                control.type = 'button';
                control.addEventListener('click', () => ir(destino));
            }
            if (activo) {
                li.setAttribute('aria-current', 'page');
            }
            li.appendChild(control);
            return li;
        };
        pager.appendChild(item('\u2039', pagina - 1, pagina === 1));
        for (let i = 1; i <= total; i += 1) {
            pager.appendChild(item(String(i), i, false, i === pagina));
        }
        pager.appendChild(item('\u203a', pagina + 1, pagina === total));
    }

    function inicializarPanel(panel) {
        const filas = Array.from(panel.querySelectorAll('[data-bj-item]'));
        const tamano = parseInt(panel.dataset.bjSize || '2', 10);
        const pager = panel.querySelector('[data-bj-pager]');
        const buscador = panel.querySelector('[data-bj-search]');
        const contador = panel.querySelector('[data-bj-count]');
        let pagina = 1;

        function render() {
            const consulta = buscador ? norm(buscador.value.trim()) : '';
            const visibles = filas.filter((fila) => norm(fila.dataset.bjSearch || fila.textContent).includes(consulta));
            const total = Math.max(1, Math.ceil(visibles.length / tamano));
            if (pagina > total) {
                pagina = 1;
            }
            filas.forEach((fila) => fila.classList.add('d-none'));
            visibles.slice((pagina - 1) * tamano, (pagina - 1) * tamano + tamano)
                .forEach((fila) => fila.classList.remove('d-none'));
            crearPaginador(pager, pagina, total, (destino) => { pagina = destino; render(); });
            if (contador) {
                contador.textContent = visibles.length
                    ? `${Math.min((pagina - 1) * tamano + 1, visibles.length)}\u2013${Math.min(pagina * tamano, visibles.length)} de ${visibles.length}`
                    : 'Sin coincidencias';
            }
        }

        if (buscador) {
            let temporizador;
            buscador.addEventListener('input', () => {
                window.clearTimeout(temporizador);
                temporizador = window.setTimeout(() => { pagina = 1; render(); }, 150);
            });
        }

        const destinoContador = panel.dataset.bjChecked;
        if (destinoContador) {
            const salida = document.querySelector(destinoContador);
            const actualizar = () => {
                if (salida) {
                    salida.textContent = panel.querySelectorAll('input[type=checkbox]:checked').length;
                }
            };
            panel.querySelectorAll('input[type=checkbox]').forEach((caja) => caja.addEventListener('change', actualizar));
            actualizar();
        }

        render();
    }

    function init() {
        document.querySelectorAll('[data-bj]').forEach((panel) => {
            if (panel.dataset.bjReady === '1') {
                return;
            }
            panel.dataset.bjReady = '1';
            inicializarPanel(panel);
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
    document.addEventListener('sgr:modal-cargado', init);
})();

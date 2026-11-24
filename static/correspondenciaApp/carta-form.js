(function () {
    const form = document.querySelector('[data-carta-form]');
    if (!form) return;

    const compromiso = form.querySelector('[data-compromiso-selector]');
    const territorio = form.querySelector('[data-territorio-carta]');
    const responsable = form.querySelector('[data-responsable-carta]');
    const fechaRecepcion = form.elements.namedItem('fecha_recepcion');
    const fechaRespuesta = form.elements.namedItem('fecha_respuesta');
    const diasPlazo = form.elements.namedItem('dias_plazo');
    const plazoFuente = form.querySelector('[data-plazo-fuente]');
    const confirmacion = form.elements.namedItem('confirmar_eliminacion_compromiso_auto');
    const territorioOriginal = form.dataset.originalTerritorioId || '';
    const compromisoOriginal = form.dataset.originalCompromisoId || '';
    const compromisoOriginalAutomatico =
        form.dataset.originalCompromisoAutomatico === 'true';

    function parseFecha(value) {
        if (!value) return null;
        const [year, month, day] = value.split('-').map(Number);
        return Date.UTC(year, month - 1, day);
    }

    function establecerFechaDesdePlazo() {
        if (!fechaRecepcion.value || diasPlazo.value === '') return;
        const fecha = new Date(parseFecha(fechaRecepcion.value));
        fecha.setUTCDate(fecha.getUTCDate() + Number(diasPlazo.value));
        fechaRespuesta.value = fecha.toISOString().slice(0, 10);
        plazoFuente.value = 'dias_plazo';
    }

    function establecerPlazoDesdeFecha() {
        const inicio = parseFecha(fechaRecepcion.value);
        const limite = parseFecha(fechaRespuesta.value);
        if (inicio === null || limite === null) return;
        diasPlazo.value = String((limite - inicio) / 86400000);
        plazoFuente.value = 'fecha_respuesta';
    }

    function filtrarCompromisos() {
        const territorioId = territorio.value;
        for (const opcion of compromiso.options) {
            if (!opcion.value) continue;
            const esCompromisoActualAutomatico = (
                compromisoOriginalAutomatico && opcion.value === compromisoOriginal
            );
            opcion.hidden = !esCompromisoActualAutomatico
                && (!territorioId || opcion.dataset.territorioId !== territorioId);
        }
        if (compromiso.selectedOptions.length && compromiso.selectedOptions[0].hidden) {
            compromiso.value = '';
        }
    }

    responsable.addEventListener('change', () => {
        territorio.value = responsable.selectedOptions[0]?.dataset.territorioId || '';
        filtrarCompromisos();
    });
    compromiso.addEventListener('change', filtrarCompromisos);
    diasPlazo.addEventListener('input', establecerFechaDesdePlazo);
    fechaRespuesta.addEventListener('input', establecerPlazoDesdeFecha);
    fechaRecepcion.addEventListener('change', () => {
        if (fechaRespuesta.value) {
            establecerPlazoDesdeFecha();
        } else {
            establecerFechaDesdePlazo();
        }
    });

    const responsableSeleccionado = responsable.selectedOptions[0];
    if (responsableSeleccionado?.dataset.territorioId) {
        territorio.value = responsableSeleccionado.dataset.territorioId;
    } else {
        territorio.value = territorioOriginal;
    }
    filtrarCompromisos();

    form.addEventListener('submit', async (event) => {
        const cambiaAsociacionAutomatica = (
            compromisoOriginalAutomatico && compromiso.value !== compromisoOriginal
        );
        if (!cambiaAsociacionAutomatica || confirmacion.value === '1') return;

        event.preventDefault();
        const resultado = await Swal.fire({
            title: 'Cambiar compromiso asociado',
            text: 'El compromiso creado automáticamente para esta carta será eliminado. Si tiene actividades o evidencias vinculadas, el cambio no podrá completarse hasta resolverlas.',
            icon: 'warning',
            showCancelButton: true,
            confirmButtonText: 'Eliminar y continuar',
            cancelButtonText: 'Cancelar',
            confirmButtonColor: '#990000',
            cancelButtonColor: '#6c757d',
        });

        if (!resultado.isConfirmed) {
            compromiso.value = idOriginal;
            territorio.value = territorioOriginal;
            filtrarCompromisos();
            return;
        }

        confirmacion.value = '1';
        if (event.submitter) {
            form.requestSubmit(event.submitter);
        } else {
            form.requestSubmit();
        }
    });
})();

(function () {
    'use strict';

    window.sgrNotificarActividadCompromiso = function (data) {
        if (!data || !data.activity_id) return;

        var reutilizada = Boolean(data.activity_reused);
        var responsable = data.responsable ? ' para ' + data.responsable : '';
        var mensaje = reutilizada
            ? 'Se reutilizó la actividad existente ACT-' + data.activity_id + responsable + '.'
            : 'Se creó la actividad ACT-' + data.activity_id + responsable + '.';

        if (!window.Swal) {
            window.alert(mensaje);
            return;
        }

        window.Swal.fire({
            title: reutilizada ? 'Actividad reutilizada' : 'Actividad creada',
            text: mensaje,
            icon: 'success',
            confirmButtonText: 'Aceptar',
            confirmButtonColor: '#990000',
        });
    };
})();
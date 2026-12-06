import re

from django import forms
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils import timezone

from sgr_project.validators import validar_nombre
from sgr_project.forms import SgrModelForm
from ActividadesApp.models import Actividad
from atencion_social.models import AtencionCaso, CasoSocial
from catalogosApp.models import AreaApoyo, Unidad
from gestion_institucional.models import Delegacion
from rolCRUDApp.decorators import user_has_capability, user_has_role_permission
from vecinosApp.models import Vecino
from .models import Compromiso
from .services import items_compromiso

User = get_user_model()


def etiqueta_gestion(gestion):
    return f'Gestión {gestion.etapa} · {gestion.servicio} · {gestion.fecha:%d/%m/%Y}'


def vecino_id_de_actividad(actividad):
    if actividad.vecino_id:
        return actividad.vecino_id
    compromiso = actividad.compromiso
    if compromiso:
        return compromiso.vecino_padron_id or (
            compromiso.caso_social.vecino_id if compromiso.caso_social_id else None
        )
    return None


class CompromisoForm(SgrModelForm):
    textos_coherentes = ('mes_com',)

    vecino_registrado = forms.ModelChoiceField(
        label='Vecino registrado',
        queryset=Vecino.objects.none(),
        required=False,
        empty_label='Seleccione un vecino registrado',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    class Meta:
        model = Compromiso
        fields = [
            'vecino_registrado', 'vecino', 'telefono', 'fecha_solicitud', 'tipo_tubo', 'ambito', 'mes_com',
            'unidad', 'codigo_verificacion_foto', 'territorio', 'descripcion',
            'fecha_compromiso', 'responsable', 'item', 'area_apoyo', 'caso_social', 'etapa_social', 'actividad_origen',
        ]
        labels = {
            'vecino': 'Nombre del Vecino Solicitante',
            'telefono': 'Teléfono de Contacto',
            'fecha_solicitud': 'Fecha de solicitud',
            'tipo_tubo': 'Tipo de tubo',
            'ambito': 'Ámbito (INT/EXT)',
            'mes_com': 'Mes de compromiso',
            'unidad': 'Unidad',
            'codigo_verificacion_foto': 'Código de verificación fotográfica',
            'territorio': 'Territorio / Delegación',
            'descripcion': 'Descripción del Requerimiento',
            'fecha_compromiso': 'Fecha Límite de Compromiso',
            'responsable': 'Usuario Responsable Asignado',
            'area_apoyo': 'Área de Apoyo',
            'caso_social': 'Caso Social de Origen (opcional)',
            'etapa_social': 'Gestión social de origen (opcional)',
            'actividad_origen': 'Actividad de origen (opcional)',
        }
        error_messages = {
            'descripcion': {
                'required': 'Escribe la descripción del compromiso.',
            },
            'fecha_compromiso': {
                'required': 'Selecciona la fecha límite del compromiso.',
            },
            'territorio': {
                'required': 'Selecciona el territorio o delegación.',
            },
        }
        widgets = {
            'vecino': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej. Juan Pérez',
                'readonly': 'readonly',
            }),
            'telefono': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej: +56 9 1234 5678',
                'readonly': 'readonly',
            }),
            'fecha_solicitud': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'tipo_tubo': forms.Select(attrs={'class': 'form-select'}),
            'ambito': forms.Select(attrs={'class': 'form-select'}),
            'mes_com': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej. Julio'}),
            'unidad': forms.Select(attrs={'class': 'form-select'}),
            'codigo_verificacion_foto': forms.TextInput(attrs={'class': 'form-control'}),
            'territorio': forms.Select(attrs={'class': 'form-select'}),
            'descripcion': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'maxlength': '500',
                'placeholder': 'Explique claramente el compromiso...',
            }),
            'fecha_compromiso': forms.DateInput(format='%Y-%m-%d', attrs={'class': 'form-control', 'type': 'date'}),
            'responsable': forms.Select(attrs={'class': 'form-select'}),
            'area_apoyo': forms.Select(attrs={'class': 'form-select'}),
            'caso_social': forms.Select(attrs={'class': 'form-select'}),
            'actividad_origen': forms.Select(attrs={'class': 'form-select'}),
        }

    version = forms.IntegerField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, delegacion_fija=None, restringir=False, user=None, origen_social=None, permiso_accion=None, conservar_responsable=False, **kwargs):
        """Si la cuenta no tiene visión global, su territorio queda limitado a su municipio."""
        super().__init__(*args, **kwargs)
        self.request_user = user
        self.fields['vecino'].required = False
        self.fields['telefono'].required = False
        self.fields['vecino_registrado'].queryset = Vecino.objects.filter(estado=True).order_by('nombre')
        puede_reasignar = (permiso_accion('reasignar') if permiso_accion else
                            user is not None and user_has_capability(user, 'reasigna_compromisos'))
        for nombre_campo in [
            'fecha_solicitud', 'tipo_tubo', 'ambito', 'mes_com', 'unidad', 'codigo_verificacion_foto',
        ]:
            self.fields[nombre_campo].widget = forms.HiddenInput()
            self.fields[nombre_campo].required = False
        if restringir:
            if delegacion_fija is not None:
                self.fields['territorio'].queryset = Delegacion.objects.filter(pk=delegacion_fija.pk)
                self.fields['territorio'].initial = delegacion_fija
                self.fields['territorio'].help_text = 'Tu delegación asignada.'
                responsables = User.objects.filter(
                    is_active=True,
                    security_profile__delegacion=delegacion_fija,
                ).order_by('first_name', 'last_name')
                self.fields['responsable'].queryset = (
                    responsables if puede_reasignar else User.objects.filter(pk=user.pk) if user else User.objects.none()
                )
                if user is not None:
                    self.fields['responsable'].initial = user
                self.fields['vecino_registrado'].queryset = Vecino.objects.filter(
                    territorio=delegacion_fija,
                    estado=True,
                ).order_by('nombre')
            else:
                self.fields['territorio'].queryset = Delegacion.objects.none()
                self.fields['territorio'].help_text = 'Tu cuenta no tiene una delegación asignada.'
                self.fields['responsable'].queryset = User.objects.none()
                self.fields['vecino_registrado'].queryset = Vecino.objects.none()
        else:
            responsables = User.objects.filter(is_active=True).order_by('first_name', 'last_name')
            self.fields['responsable'].queryset = (
                responsables if puede_reasignar else User.objects.filter(pk=user.pk) if user else responsables
            )
            if user is not None:
                self.fields['responsable'].initial = user
            if delegacion_fija is not None:
                self.fields['vecino_registrado'].queryset = Vecino.objects.filter(
                    territorio=delegacion_fija,
                    estado=True,
                ).order_by('nombre')

        if user is not None and not puede_reasignar:
            responsable_fijo = self.instance.responsable if self.instance.pk else user
            self.fields['responsable'].disabled = True
            self.initial['responsable'] = responsable_fijo.pk if responsable_fijo else None
            self.fields['responsable'].queryset = User.objects.filter(pk=self.initial['responsable'])
        self.fields['responsable'].required = True
        items = items_compromiso().filter(
            programacion__delegacion__in=self.fields['territorio'].queryset,
            funcionario__cuenta__in=self.fields['responsable'].queryset,
        )
        if puede_reasignar:
            from django.db.models import Exists, OuterRef
            from rolCRUDApp.permisos import asignaciones_vision_global

            globales = asignaciones_vision_global(OuterRef('pk'))
            self.responsables_candidatos = User.objects.filter(is_active=True).annotate(
                alcance_global=Exists(globales) | Q(is_superuser=True),
            ).select_related('security_profile').order_by('first_name', 'last_name', 'username')
            inicial_territorio = self.initial.get('territorio')
            recibido = str(self.data.get(self.add_prefix('territorio'), '') if self.is_bound else getattr(inicial_territorio, 'pk', inicial_territorio) or '')
            territorio_responsable = delegacion_fija.pk if delegacion_fija else None
            if not territorio_responsable and recibido.isascii() and recibido.isdigit() and len(recibido) <= 18:
                territorio_responsable = int(recibido)
            if not territorio_responsable and self.instance.pk:
                territorio_responsable = self.instance.territorio_id
            candidatos = self.responsables_candidatos
            if restringir:
                candidatos = candidatos.filter(Q(security_profile__delegacion_id=territorio_responsable) | Q(alcance_global=True))
                self.responsables_candidatos = candidatos
            self.fields['responsable'].queryset = candidatos.filter(
                Q(security_profile__delegacion_id=territorio_responsable) | Q(alcance_global=True),
            )

        self.responsables_asignables = self.fields['responsable'].queryset
        if conservar_responsable and self.instance.responsable_id and puede_reasignar:
            self.fields['responsable'].queryset = User.objects.filter(
                Q(pk__in=self.responsables_asignables.values('pk')) | Q(pk=self.instance.responsable_id),
            ).order_by('first_name', 'last_name', 'username')
            items = items_compromiso().filter(
                programacion__delegacion=delegacion_fija,
                funcionario__cuenta__in=self.fields['responsable'].queryset,
            )

        self.fields['item'].queryset = items
        self.fields['item'].help_text = 'Puedes asignarlo más adelante, antes de enviar a revisión.'

        areas_apoyo = AreaApoyo.objects.filter(estado=True).prefetch_related(
            'usuarios__security_profile',
        ).order_by('nombre')
        if self.is_bound:
            territorio_area_id = self.data.get(self.add_prefix('territorio'))
            if territorio_area_id and self.fields['territorio'].queryset.filter(pk=territorio_area_id).exists():
                areas_apoyo = areas_apoyo.filter(
                    usuarios__security_profile__delegacion_id=territorio_area_id,
                ).distinct()
            else:
                areas_apoyo = areas_apoyo.none()
        elif restringir:
            if delegacion_fija is not None:
                areas_apoyo = areas_apoyo.filter(
                    usuarios__security_profile__delegacion_id=delegacion_fija.pk,
                ).distinct()
            else:
                areas_apoyo = areas_apoyo.none()
        elif delegacion_fija is not None:
            areas_apoyo = areas_apoyo.filter(
                usuarios__security_profile__delegacion_id=delegacion_fija.pk,
            ).distinct()
        self.fields['area_apoyo'].queryset = areas_apoyo
        self.fields['unidad'].queryset = Unidad.objects.filter(estado=True).order_by('nombre')
        actividades = Actividad.objects.select_related(
            'funcionario', 'funcionario__delegacion', 'cuenta', 'compromiso', 'compromiso__caso_social',
        ).order_by('-fecha', '-id')
        territorio_id = delegacion_fija.pk if restringir and delegacion_fija is not None else None
        if self.is_bound:
            territorio_id = territorio_id or self.data.get(self.add_prefix('territorio'))
            responsable_id = self.data.get(self.add_prefix('responsable'))
            if (
                responsable_id
                and territorio_id
                and self.fields['responsable'].queryset.filter(pk=responsable_id).exists()
            ):
                actividades = actividades.filter(
                    cuenta_id=responsable_id,
                    delegacion_id=territorio_id,
                )
            else:
                actividades = actividades.none()
        else:
            if not puede_reasignar and user is not None:
                actividades = actividades.filter(cuenta=user)
            if territorio_id:
                actividades = actividades.filter(delegacion_id=territorio_id)
            elif restringir:
                actividades = actividades.none()
        self.fields['actividad_origen'].queryset = actividades
        casos_sociales = CasoSocial.objects.select_related('delegacion').all()
        if restringir and delegacion_fija is not None:
            casos_sociales = casos_sociales.filter(delegacion=delegacion_fija)
        elif restringir:
            casos_sociales = casos_sociales.none()
        elif self.is_bound:
            if territorio_id:
                casos_sociales = casos_sociales.filter(delegacion_id=territorio_id)
            else:
                casos_sociales = casos_sociales.none()
        self.fields['caso_social'].queryset = casos_sociales

        if self.instance.pk:
            origen = self.instance.caso_social
            vecino_id = origen.vecino_id if origen else self.instance.vecino_padron_id
            if not vecino_id and not origen:
                telefono = re.sub(r'\D', '', self.instance.telefono or '').removeprefix('56')
                candidatos = self.fields['vecino_registrado'].queryset.filter(
                    territorio_id=self.instance.territorio_id, nombre__iexact=self.instance.vecino,
                )
                ids = [v.pk for v in candidatos if telefono and
                       re.sub(r'\D', '', v.telefono or '').removeprefix('56') == telefono]
                if len(ids) == 1:
                    vecino_id = ids[0]
            self.initial['vecino_registrado'] = vecino_id
        else:
            caso_inicial = self.initial.get('caso_social')
            if isinstance(caso_inicial, CasoSocial):
                self.initial['vecino_registrado'] = caso_inicial.vecino_id
        if not self.is_bound and getattr(self.instance, 'pk', None):
            if self.instance.caso_social_id:
                self.fields['caso_social'].initial = self.instance.caso_social_id
            if self.instance.actividad_origen_id:
                self.fields['actividad_origen'].initial = self.instance.actividad_origen_id

        caso_id = (self.data.get(self.add_prefix('caso_social')) if self.is_bound else
                   getattr(self.initial.get('caso_social'), 'pk', self.initial.get('caso_social')))
        if origen_social:
            caso_id = origen_social.pk
        etapas = AtencionCaso.objects.none()
        puede_ver_gestiones = (permiso_accion('social') if permiso_accion else
                              user is not None and user_has_role_permission(user, 'social.view'))
        caso_id = str(caso_id or '')
        if puede_ver_gestiones and caso_id.isascii() and caso_id.isdigit() and len(caso_id) <= 18:
            etapas = AtencionCaso.objects.filter(caso_id=caso_id, caso__in=casos_sociales)
        elif not puede_ver_gestiones and self.instance.etapa_social_id:
            etapas = AtencionCaso.objects.filter(pk=self.instance.etapa_social_id)
            self.fields['etapa_social'].disabled = True
        self.fields['etapa_social'].queryset = etapas.order_by('etapa')
        self.fields['etapa_social'].label_from_instance = etiqueta_gestion
        if origen_social is not None:
            self.initial.update({'caso_social': origen_social, 'territorio': origen_social.delegacion})
            self.fields['caso_social'].queryset = CasoSocial.objects.filter(pk=origen_social.pk)
            self.fields['territorio'].queryset = Delegacion.objects.filter(pk=origen_social.delegacion_id)
            for campo in ('caso_social', 'territorio', 'actividad_origen'):
                self.fields[campo].disabled = True
            if self.initial.get('etapa_social'):
                self.fields['etapa_social'].disabled = True

    def clean_vecino(self):
        vecino = (self.cleaned_data.get('vecino') or '').strip()
        if not vecino:
            return vecino
        if len(vecino) < 3:
            raise forms.ValidationError('Ingrese el nombre completo del vecino (mínimo 3 caracteres).')
        validar_nombre(vecino)
        return vecino

    def clean_descripcion(self):
        descripcion = self.cleaned_data.get('descripcion', '')
        if not descripcion:
            return descripcion
        if len(descripcion.strip()) < 10:
            raise forms.ValidationError('Describa el requerimiento con al menos 10 caracteres.')
        if len(descripcion) > 500:
            raise forms.ValidationError('La descripción no puede superar los 500 caracteres.')
        return descripcion

    def clean_fecha_compromiso(self):
        fecha = self.cleaned_data.get('fecha_compromiso')
        if self.instance.pk and fecha == self.instance.fecha_compromiso:
            return fecha
        if fecha and (fecha - timezone.localdate()).days < 3:
            raise forms.ValidationError('La fecha de compromiso debe ser al menos 3 días posterior a hoy.')
        from configurarMetasApp.models import periodo_cerrado_en

        territorio = self.cleaned_data.get('territorio')
        if fecha and periodo_cerrado_en(fecha, delegacion=territorio):
            raise forms.ValidationError('El período está cerrado: no se pueden registrar compromisos en esa fecha.')
        return fecha

    def clean(self):
        datos = super().clean()
        item = datos.get('item')
        territorio = datos.get('territorio')
        responsable = datos.get('responsable')
        if item and (
            not territorio or not responsable or item.funcionario.cuenta_id != responsable.pk
            or item.funcionario.delegacion_id != territorio.pk or item.programacion.delegacion_id != territorio.pk
        ):
            self.add_error('item', 'Selecciona un ítem vigente del responsable y la delegación elegidos.')
        caso_social = datos.get('caso_social')
        actividad_origen = datos.get('actividad_origen')
        etapa = datos.get('etapa_social')
        if etapa and (not caso_social or etapa.caso_id != caso_social.pk):
            self.add_error('etapa_social', 'Selecciona una gestión del caso social elegido.')
        if caso_social and actividad_origen:
            self.add_error('caso_social', 'No se puede asociar un caso social y una actividad de origen al mismo tiempo.')
            self.add_error('actividad_origen', 'Selecciona solo una fuente de origen: caso social o actividad.')
        elif caso_social:
            self.instance.vecino_padron_id = caso_social.vecino_id
            datos['vecino'] = caso_social.nombre_vecino
            datos['telefono'] = caso_social.telefono
        elif actividad_origen:
            self.instance.vecino_padron_id = vecino_id_de_actividad(actividad_origen)
            datos['vecino'] = actividad_origen.contacto
            datos['telefono'] = actividad_origen.telefono
        else:
            registrado = datos.get('vecino_registrado')
            if registrado is not None and territorio and registrado.territorio_id != territorio.pk:
                self.add_error('vecino_registrado', 'El vecino debe pertenecer a la delegación del compromiso.')
            elif registrado is not None:
                self.instance.vecino_padron = registrado
                datos['vecino'] = registrado.nombre
                datos['telefono'] = registrado.telefono
        if not datos.get('vecino') and 'vecino' not in self.errors:
            self.add_error('vecino', 'Indica el nombre del vecino o selecciona uno registrado.')
        if not datos.get('telefono') and 'telefono' not in self.errors:
            self.add_error('telefono', 'Ingresa un teléfono válido para contacto.')
        if not datos.get('responsable'):
            self.add_error('responsable', 'Asigna un usuario responsable al compromiso.')
        if not datos.get('descripcion') and 'descripcion' not in self.errors:
            self.add_error('descripcion', 'Describe el requerimiento con al menos 10 caracteres.')
        from sgr_project.versioning import version_coincide

        if self.instance and self.instance.pk and not version_coincide(self.instance, datos.get('version')):
            raise forms.ValidationError(
                'Este compromiso fue modificado por otro usuario. Recarga la página e inténtalo de nuevo.'
            )
        return datos

from django import forms
from django.db.models import Q
from django.forms import HiddenInput
from django.urls import reverse

from catalogosApp.models import SubAtencion, TipoAtencion
from evidenciasApp.forms import validar_adjunto_compromiso
from sgr_project.crypto import indice_ciego, normalizar_rut
from sgr_project.forms import SgrModelForm
from sgr_project.validators import validar_nombre
from vecinosApp.forms import VecinoForm
from vecinosApp.models import JuntaVecinal, Vecino
from .models import AtencionCaso, CasoSocial


def organizaciones_presididas_por(vecino):
    if vecino is None:
        return JuntaVecinal.objects.none()
    return JuntaVecinal.objects.filter(
        activa=True,
        presidente_vecino=vecino,
    ).select_related('territorio').order_by('territorio__nombre', 'nombre')


class CasoSocialForm(SgrModelForm):
    telefonos = ('telefono',)
    direcciones = ('direccion',)

    vecino = forms.ModelChoiceField(
        label='', queryset=Vecino.objects.none(), required=False, widget=HiddenInput(),
    )

    class Meta:
        model = CasoSocial
        fields = [
            'vecino', 'rut_vecino', 'nombre_vecino', 'direccion', 'telefono',
            'tipo_solicitante', 'organizacion',
        ]
        labels = {
            'rut_vecino': 'RUT del Beneficiario',
            'nombre_vecino': 'Nombre Completo',
            'direccion': 'Dirección de Domicilio',
            'telefono': 'Teléfono de Contacto',
            'tipo_solicitante': 'Atender como',
            'organizacion': 'Organización comunitaria',
        }
        widgets = {
            'rut_vecino': forms.TextInput(attrs={
                'class': 'form-control', 'placeholder': 'Ej: 12.345.678-9',
                'autocomplete': 'off', 'data-beneficiario-rut': True,
                'aria-controls': 'sugerencias-vecino', 'aria-autocomplete': 'list',
            }),
            'nombre_vecino': forms.TextInput(attrs={'class': 'form-control', 'readonly': True}),
            'direccion': forms.TextInput(attrs={'class': 'form-control', 'readonly': True}),
            'telefono': forms.TextInput(attrs={'class': 'form-control', 'readonly': True}),
            'tipo_solicitante': forms.Select(attrs={'class': 'form-select'}),
            'organizacion': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, delegacion=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.delegacion = delegacion or getattr(self.instance, 'delegacion', None)
        vecino_url = reverse('detalle_vecino_sugerido', args=[0])
        self.fields['rut_vecino'].widget.attrs.update({
            'data-sugerencias-url': reverse('sugerencias_vecinos_beneficiario'),
            'data-detalle-url': vecino_url.replace('/0/', '/__id__/'),
            'data-caso-id': self.instance.pk or '',
        })
        self.alta_vecino_url = (
            reverse('crear_vecino_para_caso', args=[self.instance.pk])
            if self.instance.pk else reverse('crear_vecino_para_nuevo_caso')
        )
        self.alta_vecino = VecinoForm(prefix='alta-vecino', use_required_attribute=False)
        for campo in ('territorio', 'estado'):
            del self.alta_vecino.fields[campo]
        for campo, definicion in self.alta_vecino.fields.items():
            definicion.widget.attrs['data-alta-vecino-campo'] = campo
        organizaciones_url = reverse('organizaciones_presididas', args=[0])
        self.fields['organizacion'].widget.attrs.update({
            'data-organizaciones-url': organizaciones_url.replace(
                '/0/organizaciones/', '/__id__/organizaciones/',
            ),
            'data-caso-id': self.instance.pk or '',
        })
        self.fields['organizacion'].help_text = (
            'Solo se muestran organizaciones activas presididas por el vecino seleccionado.'
        )

        vecinos = Vecino.objects.filter(estado=True)
        if self.delegacion is not None:
            vecinos = vecinos.filter(territorio=self.delegacion)
        else:
            vecinos = vecinos.none()
        if self.instance.pk and self.instance.vecino_id:
            vecinos = Vecino.objects.filter(
                Q(estado=True, territorio=self.delegacion)
                | Q(pk=self.instance.vecino_id),
            )
        self.fields['vecino'].queryset = vecinos.order_by('nombre')
        if self.instance.pk and self.instance.vecino_id:
            self.fields['rut_vecino'].widget.attrs['readonly'] = True
        self.vecino_seleccionado = self._vecino_seleccionado()
        organizaciones = organizaciones_presididas_por(self.vecino_seleccionado)
        if self.instance.pk and self.instance.organizacion_id:
            organizaciones = JuntaVecinal.objects.filter(
                Q(pk__in=organizaciones.values('pk'))
                | Q(pk=self.instance.organizacion_id),
            ).select_related('territorio').order_by('territorio__nombre', 'nombre')
        self.fields['organizacion'].queryset = organizaciones
        self.organizacion_historica = bool(
            self.instance.pk
            and self.instance.tipo_solicitante == CasoSocial.TIPO_PRESIDENTE
            and self.instance.organizacion_id
            and not (
                self.vecino_seleccionado
                and self.instance.organizacion.activa
                and self.instance.organizacion.presidente_vecino_id == self.vecino_seleccionado.pk
            )
        )
        if self.organizacion_historica:
            self.fields['organizacion'].help_text += (
                ' La organización actual se conserva para este registro histórico; '
                'si cambias el vecino o la organización, deberás elegir una opción vigente.'
            )
        self.fields['tipo_solicitante'].required = False

    def _vecino_seleccionado(self):
        identificador = self.data.get('vecino') if self.is_bound else None
        if identificador:
            try:
                identificador = int(identificador)
            except (TypeError, ValueError):
                return None
            return self.fields['vecino'].queryset.filter(pk=identificador).first()
        if self.instance.vecino_id:
            return self.instance.vecino
        if self.instance.pk:
            return Vecino.objects.filter(
                rut_hash=indice_ciego(self.instance.rut_vecino),
            ).first()
        return None

    def clean_rut_vecino(self):
        from sgr_project.validators import validar_rut

        if self.instance.pk and not self.instance.vecino_id and not self.data.get('vecino'):
            return self.instance.rut_vecino
        rut = self.cleaned_data.get('rut_vecino', '').replace(' ', '').upper()
        validar_rut(rut)
        return rut

    def clean_nombre_vecino(self):
        nombre = self.cleaned_data.get('nombre_vecino', '').strip()
        if self.data.get('vecino'):
            return nombre
        if self.instance.pk and not self.instance.vecino_id:
            return self.instance.nombre_vecino
        if len(nombre) < 3:
            raise forms.ValidationError('Ingrese el nombre completo del beneficiario (mínimo 3 caracteres).')
        validar_nombre(nombre)
        return nombre

    def clean(self):
        cleaned_data = super().clean()
        vecino = cleaned_data.get('vecino')
        if vecino is None and self.instance.pk and self.instance.vecino_id:
            vecino = self.instance.vecino
            cleaned_data['vecino'] = vecino
        if vecino is None:
            if not self.instance.pk:
                self.add_error('vecino', 'Selecciona un vecino registrado para crear el caso.')
            else:
                for campo in ('rut_vecino', 'nombre_vecino', 'direccion', 'telefono'):
                    cleaned_data[campo] = getattr(self.instance, campo)
        else:
            if not vecino.estado and vecino.pk != self.instance.vecino_id:
                self.add_error('vecino', 'Solo se pueden asociar vecinos activos.')
                return cleaned_data
            if self.delegacion is None or vecino.territorio_id != self.delegacion.pk:
                self.add_error('vecino', 'El vecino debe pertenecer a la delegación activa.')
                return cleaned_data
            if normalizar_rut(cleaned_data.get('rut_vecino')) != normalizar_rut(vecino.rut):
                self.add_error('rut_vecino', 'Selecciona un vecino de las sugerencias para usar su RUT.')
                return cleaned_data
            cleaned_data.update({
                'rut_vecino': vecino.rut,
                'nombre_vecino': vecino.nombre,
                'direccion': vecino.direccion,
                'telefono': vecino.telefono,
            })

        tipo = cleaned_data.get('tipo_solicitante') or CasoSocial.TIPO_NATURAL
        organizacion = cleaned_data.get('organizacion')
        if tipo == CasoSocial.TIPO_PRESIDENTE:
            if organizacion is None:
                self.add_error('organizacion', 'Selecciona la organización que preside el solicitante.')
            else:
                if vecino is None:
                    vecino = Vecino.objects.filter(
                        rut_hash=indice_ciego(cleaned_data.get('rut_vecino', '')),
                    ).first()
                preside = bool(
                    vecino
                    and organizacion.activa
                    and organizacion.presidente_vecino_id == vecino.pk
                )
                conserva_historico = bool(
                    self.instance.pk
                    and organizacion.pk == self.instance.organizacion_id
                    and tipo == self.instance.tipo_solicitante
                    and normalizar_rut(cleaned_data.get('rut_vecino'))
                    == normalizar_rut(self.instance.rut_vecino)
                )
                if not preside and not conserva_historico:
                    self.add_error(
                        'tipo_solicitante',
                        'El RUT no corresponde al presidente/a de la organización seleccionada.',
                    )
        elif organizacion is not None:
            self.add_error(
                'organizacion',
                'Solo asocia una organización cuando la atención es como presidente/a.',
            )
        return cleaned_data


class SubtipoAtencionSelect(forms.Select):
    """Select de subtipos con el tipo de atención en cada opción."""

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        instancia = getattr(value, 'instance', None)
        if instancia is not None:
            option['attrs']['data-tipo'] = str(instancia.tipo_atencion_id)
        return option


class SubtipoAtencionField(forms.ModelChoiceField):
    """Subtipos etiquetados con su tipo de atención, para usar un select plano."""

    def label_from_instance(self, obj):
        return f'{obj.tipo_atencion.nombre} — {obj.nombre}'


class SelectorEvidencias(forms.ClearableFileInput):
    allow_multiple_selected = True


class EvidenciasGestionField(forms.FileField):
    def __init__(self):
        super().__init__(
            label='Adjuntar evidencias', required=False,
            widget=SelectorEvidencias(attrs={'class': 'form-control', 'accept': 'image/*,.pdf,.doc,.docx'}),
            help_text='Hasta 10 imágenes o archivos PDF, DOC o DOCX de 10 MB cada uno.',
        )

    def clean(self, data, initial=None):
        archivos = data if isinstance(data, list) else [data] if data else []
        if len(archivos) > 10:
            raise forms.ValidationError('Puedes adjuntar hasta 10 archivos por tanda.')
        limpiar_archivo = super().clean
        archivos = [limpiar_archivo(archivo, initial) for archivo in archivos]
        for archivo in archivos:
            validar_adjunto_compromiso(archivo)
        return archivos


class AtencionSecuencialForm(SgrModelForm):
    textos_coherentes = ('servicio',)
    crear_compromiso = forms.BooleanField(label='Crear otro compromiso', required=False,
                                          widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}))

    subtipo_atencion = SubtipoAtencionField(
        label='Subtipo de atención',
        queryset=SubAtencion.objects.none(),
        required=False,
        widget=SubtipoAtencionSelect(attrs={'class': 'form-select'}),
    )
    evidencia_archivo = EvidenciasGestionField()

    class Meta:
        model = AtencionCaso
        fields = [
            'servicio', 'tipo_atencion', 'subtipo_atencion',
            'requiere_visita', 'ingresa_tubo', 'observacion', 'resultado',
        ]
        labels = {
            'servicio': 'Servicio o Ayuda Solicitada',
            'tipo_atencion': 'Tipo de atención',
            'subtipo_atencion': 'Subtipo de atención',
            'requiere_visita': 'Requiere visita domiciliaria',
            'ingresa_tubo': 'Ingresa al tubo de trabajo',
            'observacion': 'Observación Técnica / Seguimiento',
            'resultado': 'Estatus del Logro',
        }
        widgets = {
            'servicio': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Ej. Canasta de alimentos...',
            }),
            'tipo_atencion': forms.Select(attrs={'class': 'form-select'}),
            'requiere_visita': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'ingresa_tubo': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'observacion': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'resultado': forms.Select(attrs={'class': 'form-select'}),
        }

    def __init__(self, *args, vinculada=False, **kwargs):
        super().__init__(*args, **kwargs)
        if vinculada:
            self.initial['ingresa_tubo'] = True
            self.fields['ingresa_tubo'].disabled = True
        else:
            self.fields.pop('crear_compromiso', None)
        self.fields['tipo_atencion'].queryset = TipoAtencion.objects.filter(
            Q(estado=True) | Q(pk=self.instance.tipo_atencion_id),
        ).order_by('nombre')
        self.fields['tipo_atencion'].required = True
        self.fields['subtipo_atencion'].queryset = (
            SubAtencion.objects.filter(Q(estado=True) | Q(pk=self.instance.subtipo_atencion_id))
            .select_related('tipo_atencion')
            .order_by('tipo_atencion__nombre', 'nombre')
        )

    def clean(self):
        datos = super().clean()
        tipo = datos.get('tipo_atencion')
        subtipo = datos.get('subtipo_atencion')
        if subtipo is not None and (
            tipo is None or subtipo.tipo_atencion_id != tipo.pk
        ):
            self.add_error(
                'subtipo_atencion',
                'Selecciona un tipo de atención correspondiente al subtipo elegido.',
            )
        return datos

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from sgr_project.validators import validar_texto_coherente


class rol(models.Model):
    class FuncionInstitucional(models.TextChoices):
        DELEGADO = 'delegado', 'Delegado de la delegación'
        SALIDA_DELEGADO = 'salida_delegado', 'Rol al dejar el cargo de delegado'

    funcion_institucional = models.CharField(
        max_length=20, choices=FuncionInstitucional.choices, blank=True, null=True, unique=True,
    )
    nombre = models.CharField(max_length=100, validators=[validar_texto_coherente])
    descripcion = models.TextField()
    tipo_rol = models.CharField(max_length=50, default='user')
    ambito_acceso = models.CharField(max_length=50, default='local')
    nivel_jerarquia = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1), MaxValueValidator(250)],
        verbose_name='Nivel de jerarquía',
    )
    permisos = models.ManyToManyField('permiso', through='RolPermiso', related_name='roles', blank=True)
    items = models.ManyToManyField(
        'configurarMetasApp.ItemMeta',
        blank=True,
        related_name='roles',
        verbose_name='Ítems de meta asignados',
    )
    valida_evidencias = models.BooleanField(default=False)
    abrir_periodos = models.BooleanField(default=False)
    consultar_auditoria = models.BooleanField(default=False)
    reasigna_compromisos = models.BooleanField(default=False)
    gestiona_trimestres = models.BooleanField(default=False)
    estado = models.BooleanField(default=True)

    def __str__(self):
        return self.nombre

    class Meta:
        db_table = 'roles'
        verbose_name = 'Rol'
        verbose_name_plural = 'Roles'
        ordering = ['nombre']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(nivel_jerarquia__isnull=True) | models.Q(nivel_jerarquia__range=(1, 250)),
                name='rol_nivel_jerarquia_rango',
            ),
        ]


class permiso(models.Model):
    nombre = models.CharField(max_length=100)
    codigo = models.CharField(max_length=50, unique=True)
    descripcion = models.TextField(blank=True, null=True)
    activo = models.BooleanField(default=True)

    @property
    def modulo(self):
        return self.codigo.split('.', 1)[0] if self.codigo else ''

    @property
    def accion(self):
        partes = self.codigo.split('.', 1)
        return partes[1] if len(partes) > 1 else ''

    @property
    def etiqueta(self):
        if self.modulo in ('movil', 'acceso') or self.codigo == 'social.editar_etapas_ajenas':
            return self.nombre
        return {
            'view': 'Ver',
            'create': 'Crear',
            'edit': 'Editar',
            'delete': 'Eliminar',
            'manage': 'Administrar',
            'adjust': 'Aplicar ajustes',
        }.get(self.accion, self.accion)

    def __str__(self):
        return self.nombre

    class Meta:
        db_table = 'permisos'
        verbose_name = 'Permiso'
        verbose_name_plural = 'Permisos'
        ordering = ['nombre']


class RolPermiso(models.Model):
    rol = models.ForeignKey(rol, on_delete=models.RESTRICT, related_name='asignaciones_permisos')
    permiso = models.ForeignKey(permiso, on_delete=models.RESTRICT, related_name='asignaciones_roles')
    fecha_asignacion = models.DateField(auto_now_add=True)
    activo = models.BooleanField(default=True)

    def __str__(self):
        return f'{self.rol} - {self.permiso}'

    class Meta:
        db_table = 'roles_permisos'
        constraints = [
            models.UniqueConstraint(fields=['rol', 'permiso'], name='rol_permiso_unico'),
        ]


class TipoRol(models.Model):
    codigo = models.SlugField('Código', max_length=50, unique=True)
    nombre = models.CharField('Nombre', max_length=100, unique=True, validators=[validar_texto_coherente])
    descripcion = models.TextField('Descripción', blank=True)
    activo = models.BooleanField('Activo', default=True)

    def __str__(self):
        return self.nombre

    class Meta:
        db_table = 'tipos_rol'
        verbose_name = 'Tipo de rol'
        verbose_name_plural = 'Tipos de rol'
        ordering = ['nombre']


class UserRole(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='asignaciones_roles',
    )
    rol = models.ForeignKey(rol, on_delete=models.CASCADE, related_name='asignaciones_usuarios')
    asignado_en = models.DateTimeField(auto_now_add=True)
    asignado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='roles_asignados',
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'rol'], name='usuario_rol_unico'),
        ]
        verbose_name = 'Asignación de rol'
        verbose_name_plural = 'Asignaciones de roles'

    def __str__(self):
        return f'{self.user} - {self.rol}'

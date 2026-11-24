from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import RequestFactory, TestCase
from django.utils import timezone
from io import StringIO

from auditoriaApp.context import current_request
from auditoriaApp.models import RegistroAuditoria
from auditoriaApp.signals import _valor_auditable
from gestion_institucional.models import Delegacion
from vecinosApp.models import Vecino

User = get_user_model()


class AuditMaskingTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='auditor', password='Clave@Segura2026')
        self.request = RequestFactory().post('/')
        self.request.user = self.user

    def test_direccion_se_enmascara_en_registro_de_auditoria(self):
        delegacion = Delegacion.objects.create(
            nombre='Delegación Auditoría',
            encargado='Encargado',
            direccion='Calle Secreta 123',
            tipo=Delegacion.TIPO_URBANA,
        )
        token = current_request.set(self.request)
        try:
            delegacion.direccion = 'Calle Nueva 456'
            delegacion.save()
        finally:
            current_request.reset(token)

        registro = RegistroAuditoria.objects.filter(
            evento__icontains='Modificación',
        ).latest('id')
        self.assertIn('direccion=***', registro.valor_nuevo)
        self.assertNotIn('Calle Nueva 456', registro.valor_nuevo)

    def test_campo_cifrado_se_enmascara(self):
        campo = Vecino._meta.get_field('rut')
        self.assertEqual(_valor_auditable(campo, '12.345.678-5'), '***')

    def test_campo_no_sensible_conserva_valor(self):
        campo = Delegacion._meta.get_field('nombre')
        self.assertEqual(_valor_auditable(campo, 'La Serena'), 'La Serena')

    def test_comando_sanea_pii_historica(self):
        ahora = timezone.localtime()
        RegistroAuditoria.objects.create(
            fecha=ahora.date(),
            hora=ahora.time().replace(tzinfo=None),
            usuario='auditor',
            evento='Modificación histórica',
            identificador='SEC-test-pii',
            valor_antiguo='rut=12.345.678-5; telefono=+56912345678',
            valor_nuevo='email=persona@example.org',
        )

        call_command('sanear_auditoria', '--dry-run', stdout=StringIO())
        registro = RegistroAuditoria.objects.get(identificador='SEC-test-pii')
        self.assertIn('12.345.678-5', registro.valor_antiguo)

        call_command('sanear_auditoria', stdout=StringIO())
        registro.refresh_from_db()
        self.assertIn('rut="***"', registro.valor_antiguo)
        self.assertIn('telefono="***"', registro.valor_antiguo)
        self.assertIn('email="***"', registro.valor_nuevo)
        self.assertNotIn('12.345.678-5', registro.valor_antiguo)
        self.assertNotIn('persona@example.org', registro.valor_nuevo)

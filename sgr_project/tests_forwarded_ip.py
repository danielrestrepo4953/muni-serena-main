from django.test import RequestFactory, SimpleTestCase, override_settings

from sgr_project.forwarded_ip import XForwardedForMiddleware


@override_settings(TRUSTED_PROXY_IPS=['127.0.0.1', '::1'])
class ForwardedIPTests(SimpleTestCase):
    def _procesar(self, remote_addr, forwarded=None):
        extra = {'REMOTE_ADDR': remote_addr}
        if forwarded is not None:
            extra['HTTP_X_FORWARDED_FOR'] = forwarded
        request = RequestFactory().get('/', **extra)
        middleware = XForwardedForMiddleware(lambda req: req)
        middleware(request)
        return request.META['REMOTE_ADDR']

    def test_ignora_cabecera_si_no_viene_de_proxy_confiable(self):
        self.assertEqual(
            self._procesar('198.51.100.10', '203.0.113.5'),
            '198.51.100.10',
        )

    def test_usa_el_ultimo_salto_agregado_por_apache(self):
        self.assertEqual(
            self._procesar('127.0.0.1', '1.2.3.4, 203.0.113.9'),
            '203.0.113.9',
        )

    def test_ignora_ultimo_salto_invalido(self):
        self.assertEqual(
            self._procesar('127.0.0.1', '203.0.113.9, no-es-ip'),
            '127.0.0.1',
        )

    def test_acepta_ip_unica_de_proxy(self):
        self.assertEqual(
            self._procesar('::1', '203.0.113.20'),
            '203.0.113.20',
        )

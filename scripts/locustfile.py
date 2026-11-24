"""Carga sintética para el SGR La Serena (evaluación de estrés).

Uso:
    locust -f scripts/locustfile.py --host http://127.0.0.1:8000
    locust -f scripts/locustfile.py --headless -u 30 -r 5 -t 1m --host http://127.0.0.1:8000

Credenciales (para las tareas autenticadas):
    SGR_USER=superadmin  SGR_PASSWORD=Superadmin@2026!   (valores por defecto)
"""

import os
import re

from locust import HttpUser, between, task


class SgrUser(HttpUser):
    """Simula funcionarios navegando el sistema (login + módulos principales)."""

    wait_time = between(1, 3)

    def on_start(self):
        self.username = os.getenv('SGR_USER', 'superadmin')
        self.password = os.getenv('SGR_PASSWORD', 'Superadmin@2026!')
        # SGR_LOGIN=0 evita el POST de login (p. ej. contra producción, para no
        # consumir intentos fallidos ni bloquear la IP).
        self.login_habilitado = os.getenv('SGR_LOGIN', '1') not in ('0', 'false', 'False')
        self.autenticado = self._login() if self.login_habilitado else False

    @staticmethod
    def _extraer_csrf(html):
        coincidencia = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', html)
        return coincidencia.group(1) if coincidencia else None

    def _login(self):
        respuesta = self.client.get('/login/', name='GET /login/')
        token = self._extraer_csrf(respuesta.text)
        if not token:
            return False
        respuesta = self.client.post(
            '/login/',
            {'username': self.username, 'password': self.password, 'csrfmiddlewaretoken': token},
            name='POST /login/',
        )
        return respuesta.status_code == 200 and '/login/' in respuesta.url

    @task(3)
    def login_page(self):
        self.client.get('/login/', name='GET /login/')

    @task(3)
    def inicio(self):
        self.client.get('/', name='GET /')

    @task(2)
    def kanban(self):
        if not self.autenticado:
            return
        self.client.get('/agenda/kanban/', name='GET /agenda/kanban/')

    @task(2)
    def desempeno(self):
        if not self.autenticado:
            return
        self.client.get('/desempeno/personal/', name='GET /desempeno/personal/')

    @task(2)
    def catalogos(self):
        if not self.autenticado:
            return
        self.client.get('/catalogos/tipos/', name='GET /catalogos/tipos/')

    @task(1)
    def resumen_colectivo(self):
        if not self.autenticado:
            return
        self.client.get('/agenda/resumen/', name='GET /agenda/resumen/')

    @task(1)
    def reportes(self):
        if not self.autenticado:
            return
        self.client.get('/reportes/', name='GET /reportes/')

    @task(1)
    def exportar_reporte(self):
        if not self.autenticado:
            return
        self.client.get('/reportes/exportar/', name='GET /reportes/exportar/')

    @task(1)
    def usuarios(self):
        if not self.autenticado:
            return
        self.client.get('/usuarios/cuentas/', name='GET /usuarios/cuentas/')

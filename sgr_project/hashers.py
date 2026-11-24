"""Argon2id con parámetros explícitos y alineados a OWASP/NIST.

Django usa por defecto 100 MiB de memoria y 8 hilos por hash. En una instancia
EC2 pequeña eso puede convertirse en un vector de agotamiento de recursos con
logins fallidos. Estos parámetros mantienen una resistencia alta (64 MiB,
3 iteraciones y 2 hilos) con un coste más predecible.
"""

from django.contrib.auth.hashers import Argon2PasswordHasher


class SgrArgon2PasswordHasher(Argon2PasswordHasher):
    time_cost = 3
    memory_cost = 65536  # KiB = 64 MiB
    parallelism = 2

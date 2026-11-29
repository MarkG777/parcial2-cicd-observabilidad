"""Configuracion tomada de variables de entorno. Ningun secreto vive en el codigo."""

import os
from zoneinfo import ZoneInfo

ZONA_MEXICO = ZoneInfo("America/Mexico_City")


def _obligatoria(nombre: str) -> str:
    valor = os.environ.get(nombre, "").strip()
    if not valor:
        raise RuntimeError(f"Falta la variable de entorno {nombre}")
    return valor


DATABASE_URL = _obligatoria("DATABASE_URL")
JWT_SECRET = _obligatoria("JWT_SECRET")
JWT_MINUTOS = int(os.environ.get("JWT_MINUTOS", "60"))

# Administrador inicial (se crea al arrancar si no existe)
ADMIN_EMAIL = _obligatoria("ADMIN_EMAIL").lower()
ADMIN_PASSWORD = _obligatoria("ADMIN_PASSWORD")
ADMIN_NOMBRE = os.environ.get("ADMIN_NOMBRE", "Administrador")

# Telemetria: si no hay endpoint, la aplicacion funciona igual y solo escribe logs en consola
OTLP_ENDPOINT = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()
NOMBRE_SERVICIO = os.environ.get("OTEL_SERVICE_NAME", "api-usuarios")
VERSION = os.environ.get("APP_VERSION", "local")

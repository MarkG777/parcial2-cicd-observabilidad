"""
Utilidades compartidas por las pruebas de backend y frontend.

Cada peticion a la API que hacen las pruebas queda registrada con: hora de Mexico, metodo,
endpoint, status code, tiempo de respuesta (T.R.), timeout configurado y si se agoto.
El registro se imprime en el log del pipeline y se guarda en resultados/peticiones_<suite>.jsonl.
"""

import json
import os
import re
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent
RESULTADOS = RAIZ / "resultados"
ZONA_MEXICO = ZoneInfo("America/Mexico_City")
BASE_URL = os.environ.get("BASE_URL", "http://localhost:8080").rstrip("/")
TIMEOUT_SEGUNDOS = float(os.environ.get("TIMEOUT_SEGUNDOS", "5"))


def cargar_env_local():
    """En la maquina local toma las credenciales de prueba del .env; en el pipeline ya vienen como variables."""
    archivo = RAIZ / ".env"
    if archivo.exists():
        for linea in archivo.read_text(encoding="utf-8").splitlines():
            if "=" in linea and not linea.startswith("#"):
                nombre, valor = linea.split("=", 1)
                os.environ.setdefault(nombre.strip(), valor.strip())


cargar_env_local()
ADMIN_EMAIL = os.environ["ADMIN_EMAIL"]
ADMIN_PASSWORD = os.environ["ADMIN_PASSWORD"]
PASSWORD_PRUEBA = "Prueba1234"  # contrasena ficticia de las cuentas que crean y borran las propias pruebas


def correo_unico(prefijo="qa") -> str:
    return f"{prefijo}.{uuid.uuid4().hex[:10]}@example.com"


def plantilla(url: str) -> str:
    """Convierte /api/users/15 en /api/users/{id} para agrupar los tiempos por endpoint."""
    return re.sub(r"/\d+(?=/|$)", "/{id}", urlsplit(url).path)


def registrar_peticion(suite, prueba, metodo, url, status_code, duracion_ms, timeout_s=TIMEOUT_SEGUNDOS, agotado=False):
    dato = {
        "timestamp_mx": datetime.now(ZONA_MEXICO).isoformat(timespec="milliseconds"),
        "suite": suite,
        "prueba": prueba,
        "metodo": metodo,
        "endpoint": plantilla(url),
        "status_code": status_code,
        "tiempo_respuesta_ms": None if duracion_ms is None else round(duracion_ms, 2),
        "timeout_s": timeout_s,
        "timeout_agotado": agotado,
    }
    RESULTADOS.mkdir(exist_ok=True)
    with open(RESULTADOS / f"peticiones_{suite}.jsonl", "a", encoding="utf-8") as archivo:
        archivo.write(json.dumps(dato, ensure_ascii=False) + "\n")
    print(f"[{dato['timestamp_mx']}] {metodo:<6} {dato['endpoint']:<22} status={status_code} "
          f"T.R.={dato['tiempo_respuesta_ms']} ms timeout={timeout_s}s agotado={'si' if agotado else 'no'}")
    return dato


def descripcion_de(item) -> str:
    """El docstring de la prueba, con los datos de cada caso en los lugares marcados con {parametro}."""
    texto = " ".join((item.function.__doc__ or "").strip().split())
    parametros = getattr(getattr(item, "callspec", None), "params", {})
    try:
        return texto.format(**parametros)
    except (KeyError, IndexError, ValueError):
        return texto

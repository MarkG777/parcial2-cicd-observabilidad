"""Cliente minimo de la API HTTP de OpenObserve (solo biblioteca estandar)."""

import base64
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def cargar_env():
    archivo = RAIZ / ".env"
    if archivo.exists():
        for linea in archivo.read_text(encoding="utf-8").splitlines():
            if "=" in linea and not linea.startswith("#"):
                nombre, valor = linea.split("=", 1)
                os.environ.setdefault(nombre.strip(), valor.strip())


class OpenObserve:
    def __init__(self, url_base: str, usuario: str, password: str, organizacion: str = "default"):
        self.base = url_base.rstrip("/")
        self.org = organizacion
        self.auth = "Basic " + base64.b64encode(f"{usuario}:{password}".encode()).decode()

    def pedir(self, metodo: str, ruta: str, cuerpo=None, tiempo=20):
        """Devuelve (status, respuesta). No lanza excepcion por errores HTTP: el llamador decide."""
        peticion = urllib.request.Request(
            self.base + ruta, method=metodo,
            data=None if cuerpo is None else json.dumps(cuerpo).encode(),
            headers={"Authorization": self.auth, "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(peticion, timeout=tiempo) as respuesta:
                return respuesta.status, _leer(respuesta.read())
        except urllib.error.HTTPError as error:
            return error.code, _leer(error.read())

    def ingerir(self, stream: str, registros: list):
        """API HTTP/JSON de ingesta: POST /api/{org}/{stream}/_json"""
        estado, respuesta = self.pedir("POST", f"/api/{self.org}/{stream}/_json", registros)
        if estado != 200:
            raise RuntimeError(f"OpenObserve respondio {estado} al ingerir en {stream}: {str(respuesta)[:300]}")
        return respuesta


def _leer(datos: bytes):
    try:
        return json.loads(datos or b"null")
    except ValueError:
        return datos.decode(errors="replace")

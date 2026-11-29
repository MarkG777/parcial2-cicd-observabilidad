"""Cliente HTTP de las pruebas de backend: mide y registra cada peticion."""

import time

import httpx
import pytest

from comun import ADMIN_EMAIL, ADMIN_PASSWORD, BASE_URL, PASSWORD_PRUEBA, TIMEOUT_SEGUNDOS, correo_unico, registrar_peticion


class ClienteAPI:
    def __init__(self):
        self.http = httpx.Client(base_url=BASE_URL, timeout=TIMEOUT_SEGUNDOS)
        self.prueba = ""

    def llamar(self, metodo, ruta, token=None, **opciones):
        cabeceras = opciones.pop("headers", {})
        if token:
            cabeceras["Authorization"] = f"Bearer {token}"
        inicio = time.perf_counter()
        try:
            respuesta = self.http.request(metodo, ruta, headers=cabeceras, **opciones)
        except httpx.TimeoutException:
            registrar_peticion("backend", self.prueba, metodo, ruta, None, (time.perf_counter() - inicio) * 1000, agotado=True)
            raise
        registrar_peticion("backend", self.prueba, metodo, ruta, respuesta.status_code, (time.perf_counter() - inicio) * 1000)
        return respuesta

    def token(self, email, password):
        respuesta = self.llamar("POST", "/api/auth/login", json={"email": email, "password": password})
        assert respuesta.status_code == 200, respuesta.text
        return respuesta.json()["access_token"]


@pytest.fixture(scope="session")
def cliente():
    api = ClienteAPI()
    yield api
    api.http.close()


@pytest.fixture
def api(cliente, request):
    cliente.prueba = request.node.name
    return cliente


@pytest.fixture(scope="session")
def token_admin(cliente):
    cliente.prueba = "preparacion"
    return cliente.token(ADMIN_EMAIL, ADMIN_PASSWORD)


@pytest.fixture
def crear_usuario(api, token_admin):
    """Crea usuarios de prueba y los borra al terminar."""
    creados = []

    def _crear(nombre="Usuario De Prueba", rol="usuario", email=None):
        datos = {"nombre": nombre, "email": email or correo_unico(), "password": PASSWORD_PRUEBA, "rol": rol}
        respuesta = api.llamar("POST", "/api/users", token=token_admin, json=datos)
        assert respuesta.status_code == 201, respuesta.text
        creados.append(respuesta.json()["id"])
        return respuesta.json()

    yield _crear
    for usuario_id in creados:
        api.llamar("DELETE", f"/api/users/{usuario_id}", token=token_admin)


@pytest.fixture(scope="session", autouse=True)
def limpiar_al_final(cliente):
    """Borra las cuentas 'qa.' que dejaron las pruebas de registro."""
    yield
    cliente.prueba = "limpieza"
    token = cliente.token(ADMIN_EMAIL, ADMIN_PASSWORD)
    intentadas = set()  # cada cuenta se intenta borrar una vez: si el borrado falla, la limpieza igual termina
    while True:
        usuarios = cliente.llamar("GET", "/api/users", token=token, params={"buscar": "qa.", "por_pagina": 100}).json()["usuarios"]
        pendientes = [u for u in usuarios if u["id"] not in intentadas]
        if not pendientes:
            break
        for usuario in pendientes:
            intentadas.add(usuario["id"])
            cliente.llamar("DELETE", f"/api/users/{usuario['id']}", token=token)

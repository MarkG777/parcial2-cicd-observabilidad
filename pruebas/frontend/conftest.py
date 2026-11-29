"""Pruebas de frontend con Playwright: navegador, datos de apoyo y registro de las peticiones de la pagina."""

import base64

import httpx
import pytest

from comun import ADMIN_EMAIL, ADMIN_PASSWORD, BASE_URL, PASSWORD_PRUEBA, TIMEOUT_SEGUNDOS, correo_unico, registrar_peticion


@pytest.fixture(scope="session")
def base_url():
    return BASE_URL


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    return {**browser_context_args, "viewport": {"width": 1280, "height": 900}, "locale": "es-MX",
            "timezone_id": "America/Mexico_City", "ignore_https_errors": False}


@pytest.fixture(autouse=True)
def vigilar_peticiones(page, request):
    """Registra cada llamada a la API que hace la pagina: status code, tiempo de respuesta y timeouts."""
    page.set_default_timeout(TIMEOUT_SEGUNDOS * 1000)
    nombre = request.node.name

    def terminada(peticion):
        if "/api/" not in peticion.url:
            return
        respuesta = peticion.response()
        tiempos = peticion.timing
        duracion = tiempos["responseEnd"] if tiempos.get("responseEnd", -1) >= 0 else None
        registrar_peticion("frontend", nombre, peticion.method, peticion.url, respuesta.status if respuesta else None, duracion)

    def fallida(peticion):
        if "/api/" in peticion.url:
            agotada = "TIMED_OUT" in (peticion.failure or "")
            registrar_peticion("frontend", nombre, peticion.method, peticion.url, None, None, agotado=agotada)

    page.on("requestfinished", terminada)
    page.on("requestfailed", fallida)
    yield


@pytest.fixture(scope="session")
def api_apoyo():
    """Cliente para preparar y limpiar datos (no es lo que se esta probando)."""
    cliente = httpx.Client(base_url=BASE_URL, timeout=TIMEOUT_SEGUNDOS)
    respuesta = cliente.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    respuesta.raise_for_status()
    cliente.headers["Authorization"] = f"Bearer {respuesta.json()['access_token']}"
    yield cliente
    intentadas = set()  # cada cuenta se intenta borrar una vez: si el borrado falla, la limpieza igual termina
    while True:
        usuarios = cliente.get("/api/users", params={"buscar": "ui.", "por_pagina": 100}).json()["usuarios"]
        pendientes = [u for u in usuarios if u["id"] not in intentadas]
        if not pendientes:
            break
        for usuario in pendientes:
            intentadas.add(usuario["id"])
            cliente.delete(f"/api/users/{usuario['id']}")
    cliente.close()


@pytest.fixture
def usuario_existente(api_apoyo):
    datos = {"nombre": "Carla Ruiz", "email": correo_unico("ui"), "password": PASSWORD_PRUEBA, "rol": "usuario"}
    respuesta = api_apoyo.post("/api/users", json=datos)
    respuesta.raise_for_status()
    return {**respuesta.json(), "password": PASSWORD_PRUEBA}


def iniciar_sesion(page, email, password):
    page.goto("/")
    page.get_by_test_id("login-email").fill(email)
    page.get_by_test_id("login-password").fill(password)
    page.get_by_test_id("login-enviar").click()


@pytest.fixture
def como_admin(page):
    iniciar_sesion(page, ADMIN_EMAIL, ADMIN_PASSWORD)
    page.get_by_test_id("vista-usuarios").wait_for()
    return page


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Captura de pantalla en el reporte HTML cuando una prueba de frontend falla."""
    resultado = yield
    reporte = resultado.get_result()
    if reporte.when == "call" and reporte.failed and "page" in item.funcargs:
        try:
            import pytest_html

            imagen = base64.b64encode(item.funcargs["page"].screenshot(full_page=True)).decode()
            reporte.extras = getattr(reporte, "extras", []) + [pytest_html.extras.png(imagen)]
        except Exception:
            pass

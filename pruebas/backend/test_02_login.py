"""Backend 02: inicio de sesion (POST /api/auth/login) y perfil (GET /api/auth/me)."""

import pytest

from comun import ADMIN_EMAIL, ADMIN_PASSWORD, PASSWORD_PRUEBA


def test_login_del_administrador(api):
    """POST /api/auth/login con el correo y la contraseña del administrador: responde 200 con token y rol 'admin'."""
    respuesta = api.llamar("POST", "/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["token_type"] == "bearer" and cuerpo["access_token"].count(".") == 2
    assert cuerpo["usuario"]["rol"] == "admin"


def test_login_no_distingue_mayusculas_en_el_correo(api):
    """POST /api/auth/login con el correo del administrador en MAYÚSCULAS y su contraseña: responde 200."""
    respuesta = api.llamar("POST", "/api/auth/login", json={"email": ADMIN_EMAIL.upper(), "password": ADMIN_PASSWORD})
    assert respuesta.status_code == 200


CREDENCIALES_MALAS = [
    (ADMIN_EMAIL, "ContrasenaMala1", "correo correcto y contraseña equivocada"),
    ("nadie@example.com", PASSWORD_PRUEBA, "correo que no existe"),
    (ADMIN_EMAIL, "' OR '1'='1", "contraseña con intento de inyección SQL"),
    (ADMIN_EMAIL, "x" * 150, "contraseña de 150 caracteres"),
]


@pytest.mark.parametrize("email, password, caso", CREDENCIALES_MALAS, ids=[c[2] for c in CREDENCIALES_MALAS])
def test_login_rechaza_credenciales_incorrectas(api, email, password, caso):
    """POST /api/auth/login con {caso}: responde 401 sin entregar token."""
    respuesta = api.llamar("POST", "/api/auth/login", json={"email": email, "password": password})
    assert respuesta.status_code == 401
    assert "access_token" not in respuesta.text


@pytest.mark.parametrize("cuerpo, caso", [
    ({}, "cuerpo vacío"), ({"email": "ana@example.com"}, "sin contraseña"),
    ({"password": "Prueba1234"}, "sin correo"), ({"email": "no-es-correo", "password": "Prueba1234"}, "correo mal escrito"),
], ids=["vacio", "sin-password", "sin-email", "email-invalido"])
def test_login_valida_la_entrada(api, cuerpo, caso):
    """POST /api/auth/login con {caso}: responde 422."""
    assert api.llamar("POST", "/api/auth/login", json=cuerpo).status_code == 422


def test_perfil_con_token_valido(api, token_admin):
    """GET /api/auth/me con el token del administrador: responde 200 con su correo."""
    respuesta = api.llamar("GET", "/api/auth/me", token=token_admin)
    assert respuesta.status_code == 200
    assert respuesta.json()["email"] == ADMIN_EMAIL.lower()


@pytest.mark.parametrize("cabecera, caso", [
    (None, "sin cabecera Authorization"), ("Bearer abc.def.ghi", "un token inventado"),
    ("Basic YWRtaW46YWRtaW4=", "autenticación Basic en lugar de Bearer"),
], ids=["sin-token", "token-falso", "basic"])
def test_perfil_sin_token_valido(api, cabecera, caso):
    """GET /api/auth/me con {caso}: responde 401."""
    cabeceras = {"Authorization": cabecera} if cabecera else {}
    assert api.llamar("GET", "/api/auth/me", headers=cabeceras).status_code == 401


def test_token_alterado_es_rechazado(api, token_admin):
    """GET /api/auth/me con el token del administrador al que se le cambió la firma: responde 401."""
    alterado = token_admin[:-4] + ("AAAA" if not token_admin.endswith("AAAA") else "BBBB")
    assert api.llamar("GET", "/api/auth/me", token=alterado).status_code == 401

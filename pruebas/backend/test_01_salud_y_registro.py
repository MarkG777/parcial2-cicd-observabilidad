"""Backend 01: salud del sistema y registro de usuarios (POST /api/auth/register)."""

import pytest

from comun import PASSWORD_PRUEBA, correo_unico


def test_salud_responde_ok_con_base_de_datos(api):
    """GET /api/health sin datos de entrada: responde 200 con status 'ok', base_de_datos 'ok' y la hora de México (UTC-06:00)."""
    respuesta = api.llamar("GET", "/api/health")
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["status"] == "ok" and cuerpo["base_de_datos"] == "ok"
    assert cuerpo["hora_mexico"].endswith("-06:00")


def test_ruta_inexistente_responde_404(api):
    """GET /api/no-existe: la API responde 404."""
    assert api.llamar("GET", "/api/no-existe").status_code == 404


def test_registro_con_datos_validos(api):
    """POST /api/auth/register con nombre 'Ana López', un correo nuevo y contraseña 'Prueba1234': responde 201 con rol 'usuario' y sin devolver la contraseña."""
    email = correo_unico()
    respuesta = api.llamar("POST", "/api/auth/register", json={"nombre": "Ana López", "email": email, "password": PASSWORD_PRUEBA})
    assert respuesta.status_code == 201, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["email"] == email and cuerpo["rol"] == "usuario"
    assert "password" not in cuerpo and "password_hash" not in cuerpo


def test_registro_guarda_el_correo_en_minusculas(api):
    """POST /api/auth/register con el correo en MAYÚSCULAS: se guarda en minúsculas."""
    email = correo_unico()
    respuesta = api.llamar("POST", "/api/auth/register", json={"nombre": "Ana López", "email": email.upper(), "password": PASSWORD_PRUEBA})
    assert respuesta.status_code == 201
    assert respuesta.json()["email"] == email


def test_registro_con_correo_repetido(api):
    """POST /api/auth/register dos veces con el mismo correo: la segunda responde 409."""
    datos = {"nombre": "Ana López", "email": correo_unico(), "password": PASSWORD_PRUEBA}
    assert api.llamar("POST", "/api/auth/register", json=datos).status_code == 201
    respuesta = api.llamar("POST", "/api/auth/register", json=datos)
    assert respuesta.status_code == 409
    assert "Ya existe" in respuesta.json()["detail"]


INVALIDOS = [
    ("nombre", "", "nombre vacío"),
    ("nombre", "A", "nombre de una letra"),
    ("nombre", "Ana123", "nombre con números"),
    ("nombre", "<b>Ana</b>", "nombre con etiquetas HTML"),
    ("nombre", "a" * 81, "nombre de 81 letras"),
    ("email", "ana.sin.arroba", "correo sin arroba"),
    ("email", "ana@", "correo sin dominio"),
    ("email", "", "correo vacío"),
    ("password", "Abc123", "contraseña de 6 caracteres"),
    ("password", "soloLetras", "contraseña sin números"),
    ("password", "1234567890", "contraseña sin letras"),
    ("password", "A1" + "x" * 80, "contraseña de más de 72 bytes"),
]


@pytest.mark.parametrize("campo, valor, caso", INVALIDOS, ids=[c[2] for c in INVALIDOS])
def test_registro_rechaza_datos_invalidos(api, campo, valor, caso):
    """POST /api/auth/register con {caso} (campo {campo}): responde 422 e indica el campo con error."""
    datos = {"nombre": "Ana López", "email": correo_unico(), "password": PASSWORD_PRUEBA}
    datos[campo] = valor
    respuesta = api.llamar("POST", "/api/auth/register", json=datos)
    assert respuesta.status_code == 422, respuesta.text
    assert campo in [e["campo"] for e in respuesta.json()["errores"]]


@pytest.mark.parametrize("falta", ["nombre", "email", "password"])
def test_registro_exige_cada_campo(api, falta):
    """POST /api/auth/register sin el campo '{falta}': responde 422."""
    datos = {"nombre": "Ana López", "email": correo_unico(), "password": PASSWORD_PRUEBA}
    del datos[falta]
    assert api.llamar("POST", "/api/auth/register", json=datos).status_code == 422


def test_registro_no_permite_elegir_rol_de_administrador(api):
    """POST /api/auth/register agregando rol 'admin': responde 422 (nadie puede registrarse como administrador)."""
    datos = {"nombre": "Ana López", "email": correo_unico(), "password": PASSWORD_PRUEBA, "rol": "admin"}
    assert api.llamar("POST", "/api/auth/register", json=datos).status_code == 422


def test_error_de_validacion_no_repite_la_contrasena(api):
    """POST /api/auth/register con contraseña inválida 'secretoSinNumero': el mensaje de error no devuelve la contraseña enviada."""
    datos = {"nombre": "Ana López", "email": correo_unico(), "password": "secretoSinNumero"}
    respuesta = api.llamar("POST", "/api/auth/register", json=datos)
    assert respuesta.status_code == 422
    assert "secretoSinNumero" not in respuesta.text

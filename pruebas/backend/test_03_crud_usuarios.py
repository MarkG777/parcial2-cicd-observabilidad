"""Backend 03: CRUD de usuarios (/api/users) y permisos por rol."""

import pytest

from comun import PASSWORD_PRUEBA, correo_unico


# ---------------------------------------------------------------- crear y consultar
@pytest.mark.parametrize("rol", ["usuario", "admin"])
def test_crear_usuario_con_rol(api, crear_usuario, rol):
    """POST /api/users como administrador con rol '{rol}': responde 201 y el usuario queda con ese rol."""
    assert crear_usuario(rol=rol)["rol"] == rol


def test_consultar_usuario_por_id(api, token_admin, crear_usuario):
    """GET /api/users/{{id}} de un usuario recién creado 'Luis Pérez': responde 200 con su nombre."""
    usuario = crear_usuario(nombre="Luis Pérez")
    respuesta = api.llamar("GET", f"/api/users/{usuario['id']}", token=token_admin)
    assert respuesta.status_code == 200 and respuesta.json()["nombre"] == "Luis Pérez"


def test_crear_con_correo_repetido(api, token_admin, crear_usuario):
    """POST /api/users con el correo de un usuario existente: responde 409."""
    usuario = crear_usuario()
    datos = {"nombre": "Otro Nombre", "email": usuario["email"], "password": PASSWORD_PRUEBA}
    assert api.llamar("POST", "/api/users", token=token_admin, json=datos).status_code == 409


def test_crear_con_rol_inexistente(api, token_admin):
    """POST /api/users con rol 'superusuario': responde 422."""
    datos = {"nombre": "Ana López", "email": correo_unico(), "password": PASSWORD_PRUEBA, "rol": "superusuario"}
    assert api.llamar("POST", "/api/users", token=token_admin, json=datos).status_code == 422


# ---------------------------------------------------------------- listar y buscar
def test_listar_incluye_al_usuario_creado(api, token_admin, crear_usuario):
    """GET /api/users?buscar=correo del usuario creado: la lista trae exactamente ese usuario, sin su contraseña."""
    usuario = crear_usuario()
    respuesta = api.llamar("GET", "/api/users", token=token_admin, params={"buscar": usuario["email"]})
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["total"] == 1 and cuerpo["usuarios"][0]["id"] == usuario["id"]
    assert "password" not in respuesta.text


def test_buscar_por_nombre(api, token_admin, crear_usuario):
    """GET /api/users?buscar=ximena zeta (en minúsculas): encuentra al usuario 'Ximena Zeta'."""
    usuario = crear_usuario(nombre="Ximena Zeta")
    cuerpo = api.llamar("GET", "/api/users", token=token_admin, params={"buscar": "ximena zeta"}).json()
    assert usuario["id"] in [u["id"] for u in cuerpo["usuarios"]]


def test_buscar_sin_coincidencias(api, token_admin):
    """GET /api/users?buscar=zzzz-no-existe: responde 200 con total 0 y lista vacía."""
    cuerpo = api.llamar("GET", "/api/users", token=token_admin, params={"buscar": "zzzz-no-existe"}).json()
    assert cuerpo["total"] == 0 and cuerpo["usuarios"] == []


def test_paginacion(api, token_admin, crear_usuario):
    """GET /api/users?por_pagina=2&pagina=2 con al menos 3 usuarios: la segunda página trae usuarios distintos a la primera."""
    for _ in range(3):
        crear_usuario()
    primera = api.llamar("GET", "/api/users", token=token_admin, params={"por_pagina": 2, "pagina": 1}).json()
    segunda = api.llamar("GET", "/api/users", token=token_admin, params={"por_pagina": 2, "pagina": 2}).json()
    assert len(primera["usuarios"]) == 2 and segunda["usuarios"]
    assert not {u["id"] for u in primera["usuarios"]} & {u["id"] for u in segunda["usuarios"]}


@pytest.mark.parametrize("parametro, valor", [("pagina", 0), ("por_pagina", 0), ("por_pagina", 101), ("pagina", "abc")])
def test_paginacion_invalida(api, token_admin, parametro, valor):
    """GET /api/users con {parametro}={valor}: responde 422."""
    assert api.llamar("GET", "/api/users", token=token_admin, params={parametro: valor}).status_code == 422


# ---------------------------------------------------------------- actualizar
@pytest.mark.parametrize("campo, valor", [("nombre", "Nombre Nuevo"), ("rol", "admin")])
def test_actualizar_un_campo(api, token_admin, crear_usuario, campo, valor):
    """PUT /api/users/{{id}} cambiando {campo} a '{valor}': responde 200 y el cambio queda guardado."""
    usuario = crear_usuario()
    respuesta = api.llamar("PUT", f"/api/users/{usuario['id']}", token=token_admin, json={campo: valor})
    assert respuesta.status_code == 200, respuesta.text
    assert api.llamar("GET", f"/api/users/{usuario['id']}", token=token_admin).json()[campo] == valor


def test_actualizar_correo(api, token_admin, crear_usuario):
    """PUT /api/users/{{id}} con un correo nuevo: responde 200 y devuelve el correo nuevo."""
    usuario, nuevo = crear_usuario(), correo_unico()
    respuesta = api.llamar("PUT", f"/api/users/{usuario['id']}", token=token_admin, json={"email": nuevo})
    assert respuesta.status_code == 200 and respuesta.json()["email"] == nuevo


def test_actualizar_contrasena_permite_entrar_con_la_nueva(api, token_admin, crear_usuario):
    """PUT /api/users/{{id}} con la contraseña 'Cambiada2026': se puede entrar con la nueva y ya no con la anterior."""
    usuario = crear_usuario()
    assert api.llamar("PUT", f"/api/users/{usuario['id']}", token=token_admin, json={"password": "Cambiada2026"}).status_code == 200
    assert api.llamar("POST", "/api/auth/login", json={"email": usuario["email"], "password": "Cambiada2026"}).status_code == 200
    assert api.llamar("POST", "/api/auth/login", json={"email": usuario["email"], "password": PASSWORD_PRUEBA}).status_code == 401


def test_actualizar_con_correo_de_otro_usuario(api, token_admin, crear_usuario):
    """PUT /api/users/{{id}} usando el correo de otro usuario: responde 409."""
    uno, dos = crear_usuario(), crear_usuario()
    assert api.llamar("PUT", f"/api/users/{dos['id']}", token=token_admin, json={"email": uno["email"]}).status_code == 409


def test_actualizar_con_nombre_invalido(api, token_admin, crear_usuario):
    """PUT /api/users/{{id}} con el nombre '12345': responde 422."""
    usuario = crear_usuario()
    assert api.llamar("PUT", f"/api/users/{usuario['id']}", token=token_admin, json={"nombre": "12345"}).status_code == 422


# ---------------------------------------------------------------- eliminar
def test_eliminar_usuario(api, token_admin, crear_usuario):
    """DELETE /api/users/{{id}}: responde 204 y después GET del mismo id responde 404."""
    usuario = crear_usuario()
    assert api.llamar("DELETE", f"/api/users/{usuario['id']}", token=token_admin).status_code == 204
    assert api.llamar("GET", f"/api/users/{usuario['id']}", token=token_admin).status_code == 404


@pytest.mark.parametrize("metodo", ["GET", "PUT", "DELETE"])
def test_operar_sobre_un_id_inexistente(api, token_admin, metodo):
    """{metodo} /api/users/999999 (no existe): responde 404."""
    cuerpo = {"json": {"nombre": "Nadie Aquí"}} if metodo == "PUT" else {}
    assert api.llamar(metodo, "/api/users/999999", token=token_admin, **cuerpo).status_code == 404


def test_el_administrador_no_puede_eliminarse(api, token_admin):
    """DELETE /api/users/{{id}} con el id del propio administrador: responde 400."""
    propio = api.llamar("GET", "/api/auth/me", token=token_admin).json()["id"]
    assert api.llamar("DELETE", f"/api/users/{propio}", token=token_admin).status_code == 400


def test_el_administrador_no_puede_quitarse_el_rol(api, token_admin):
    """PUT /api/users/{{id}} del propio administrador con rol 'usuario': responde 400."""
    propio = api.llamar("GET", "/api/auth/me", token=token_admin).json()["id"]
    assert api.llamar("PUT", f"/api/users/{propio}", token=token_admin, json={"rol": "usuario"}).status_code == 400


# ---------------------------------------------------------------- permisos
OPERACIONES = [("GET", "/api/users"), ("POST", "/api/users"), ("PUT", "/api/users/1"), ("DELETE", "/api/users/1")]


@pytest.mark.parametrize("metodo, ruta", OPERACIONES, ids=[f"{m} {r}" for m, r in OPERACIONES])
def test_sin_token_no_hay_acceso_al_crud(api, metodo, ruta):
    """{metodo} {ruta} sin token: responde 401."""
    assert api.llamar(metodo, ruta).status_code == 401


@pytest.mark.parametrize("metodo, ruta", OPERACIONES, ids=[f"{m} {r}" for m, r in OPERACIONES])
def test_un_usuario_normal_no_puede_usar_el_crud(api, crear_usuario, metodo, ruta):
    """{metodo} {ruta} con el token de un usuario sin rol de administrador: responde 403."""
    usuario = crear_usuario()
    token = api.token(usuario["email"], PASSWORD_PRUEBA)
    cuerpo = {"json": {"nombre": "Ana López", "email": correo_unico(), "password": PASSWORD_PRUEBA}} if metodo in ("POST", "PUT") else {}
    assert api.llamar(metodo, ruta, token=token, **cuerpo).status_code == 403


def test_un_usuario_solo_consulta_su_propio_registro(api, crear_usuario):
    """GET /api/users/{{id}} con token de usuario normal: su propio id responde 200 y el de otro usuario responde 403."""
    uno, dos = crear_usuario(), crear_usuario()
    token = api.token(uno["email"], PASSWORD_PRUEBA)
    assert api.llamar("GET", f"/api/users/{uno['id']}", token=token).status_code == 200
    assert api.llamar("GET", f"/api/users/{dos['id']}", token=token).status_code == 403


def test_el_token_de_un_usuario_eliminado_deja_de_servir(api, token_admin, crear_usuario):
    """GET /api/auth/me con el token de un usuario que fue eliminado: responde 401."""
    usuario = crear_usuario()
    token = api.token(usuario["email"], PASSWORD_PRUEBA)
    api.llamar("DELETE", f"/api/users/{usuario['id']}", token=token_admin)
    assert api.llamar("GET", "/api/auth/me", token=token).status_code == 401


# ---------------------------------------------------------------- manejo de excepciones
def test_una_excepcion_responde_500_sin_detalles_internos(api, token_admin):
    """GET /api/debug/error como administrador: responde 500 con un mensaje genérico, sin mostrar la excepción interna."""
    respuesta = api.llamar("GET", "/api/debug/error", token=token_admin)
    assert respuesta.status_code == 500
    assert respuesta.json() == {"detail": "Error interno del servidor"}

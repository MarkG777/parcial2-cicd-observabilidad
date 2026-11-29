"""Frontend 02: CRUD de usuarios desde la pantalla del administrador."""

import re

import pytest
from playwright.sync_api import expect

from comun import ADMIN_EMAIL, PASSWORD_PRUEBA, correo_unico


def _fila(page, email):
    return page.locator(f"tr[data-email='{email}']")


def _llenar(page, nombre, email, password, rol="usuario"):
    page.get_by_test_id("usuario-nombre").fill(nombre)
    page.get_by_test_id("usuario-email").fill(email)
    page.get_by_test_id("usuario-password").fill(password)
    page.get_by_test_id("usuario-rol").select_option(rol)
    page.get_by_test_id("usuario-guardar").click()


def _buscar(page, texto):
    page.get_by_test_id("buscar").fill(texto)
    page.get_by_test_id("boton-buscar").click()


def test_el_formulario_y_la_tabla_estan_visibles(como_admin):
    """La gestión de usuarios muestra el formulario 'Nuevo usuario', el buscador y la tabla con las columnas ID, Nombre, Correo, Rol y Acciones."""
    expect(como_admin.get_by_test_id("titulo-formulario")).to_have_text("Nuevo usuario")
    expect(como_admin.get_by_test_id("buscar")).to_be_visible()
    expect(como_admin.locator("thead th")).to_have_text(["ID", "Nombre", "Correo", "Rol", "Acciones"])


@pytest.mark.parametrize("rol", ["usuario", "admin"])
def test_crear_usuario_desde_la_pantalla(como_admin, api_apoyo, rol):
    """Llenando Nombre 'Pedro Gómez', un correo nuevo, 'Prueba1234' y rol '{rol}' y pulsando Crear usuario, aparece 'Usuario creado' y la fila con ese rol."""
    email = correo_unico("ui")
    _llenar(como_admin, "Pedro Gómez", email, PASSWORD_PRUEBA, rol)
    expect(como_admin.get_by_test_id("aviso")).to_have_text("Usuario creado")
    _buscar(como_admin, email)
    expect(_fila(como_admin, email).locator("td")).to_contain_text(["", "Pedro Gómez", email, rol, ""])


def test_crear_sin_datos_muestra_aviso(como_admin):
    """Pulsando Crear usuario con el formulario vacío, aparece 'Completa nombre, correo y contraseña'."""
    como_admin.get_by_test_id("usuario-guardar").click()
    expect(como_admin.get_by_test_id("aviso")).to_have_text("Completa nombre, correo y contraseña")


def test_crear_con_correo_repetido(como_admin, usuario_existente):
    """Creando un usuario con el correo de otro que ya existe, aparece 'Ya existe un usuario con ese correo'."""
    _llenar(como_admin, "Otra Persona", usuario_existente["email"], PASSWORD_PRUEBA)
    expect(como_admin.get_by_test_id("aviso")).to_have_text("Ya existe un usuario con ese correo")


def test_buscar_un_usuario(como_admin, usuario_existente):
    """Escribiendo el correo de 'Carla Ruiz' en el buscador, la tabla muestra solo su fila y el total (1)."""
    _buscar(como_admin, usuario_existente["email"])
    expect(como_admin.get_by_test_id("total-usuarios")).to_have_text("(1)")
    expect(como_admin.locator("tbody tr")).to_have_count(1)
    expect(_fila(como_admin, usuario_existente["email"])).to_be_visible()


def test_buscar_sin_resultados_y_limpiar(como_admin):
    """Buscando 'zzzz-no-existe' aparece 'No hay usuarios que coincidan'; pulsando Limpiar vuelven a verse usuarios."""
    _buscar(como_admin, "zzzz-no-existe")
    expect(como_admin.get_by_test_id("sin-resultados")).to_be_visible()
    como_admin.get_by_test_id("boton-limpiar").click()
    expect(_fila(como_admin, ADMIN_EMAIL)).to_be_visible()


def test_editar_usuario(como_admin, usuario_existente):
    """Pulsando Editar en 'Carla Ruiz', cambiando el nombre a 'Carla Ruiz Mora' y guardando, aparece 'Cambios guardados' y la tabla muestra el nombre nuevo."""
    _buscar(como_admin, usuario_existente["email"])
    _fila(como_admin, usuario_existente["email"]).get_by_test_id("editar").click()
    expect(como_admin.get_by_test_id("titulo-formulario")).to_contain_text("Editar usuario")
    expect(como_admin.get_by_test_id("usuario-nombre")).to_have_value("Carla Ruiz")
    como_admin.get_by_test_id("usuario-nombre").fill("Carla Ruiz Mora")
    como_admin.get_by_test_id("usuario-guardar").click()
    expect(como_admin.get_by_test_id("aviso")).to_have_text("Cambios guardados")
    expect(_fila(como_admin, usuario_existente["email"])).to_contain_text("Carla Ruiz Mora")


def test_cancelar_la_edicion(como_admin, usuario_existente):
    """Pulsando Editar y luego Cancelar, el formulario vuelve a 'Nuevo usuario' y queda vacío."""
    _buscar(como_admin, usuario_existente["email"])
    _fila(como_admin, usuario_existente["email"]).get_by_test_id("editar").click()
    como_admin.get_by_test_id("usuario-cancelar").click()
    expect(como_admin.get_by_test_id("titulo-formulario")).to_have_text("Nuevo usuario")
    expect(como_admin.get_by_test_id("usuario-nombre")).to_have_value("")


def test_eliminar_usuario_aceptando_la_confirmacion(como_admin, usuario_existente):
    """Pulsando Eliminar en 'Carla Ruiz' y aceptando la confirmación, aparece 'Usuario eliminado' y su fila desaparece."""
    _buscar(como_admin, usuario_existente["email"])
    como_admin.once("dialog", lambda d: d.accept())
    _fila(como_admin, usuario_existente["email"]).get_by_test_id("eliminar").click()
    expect(como_admin.get_by_test_id("aviso")).to_have_text("Usuario eliminado")
    expect(_fila(como_admin, usuario_existente["email"])).to_have_count(0)


def test_cancelar_la_eliminacion_conserva_al_usuario(como_admin, usuario_existente):
    """Pulsando Eliminar y cancelando la confirmación, la fila de 'Carla Ruiz' se conserva."""
    _buscar(como_admin, usuario_existente["email"])
    como_admin.once("dialog", lambda d: d.dismiss())
    _fila(como_admin, usuario_existente["email"]).get_by_test_id("eliminar").click()
    expect(_fila(como_admin, usuario_existente["email"])).to_be_visible()


def test_el_administrador_no_puede_eliminarse_desde_la_pantalla(como_admin):
    """En la fila del propio administrador, el botón Eliminar está deshabilitado."""
    _buscar(como_admin, ADMIN_EMAIL)
    expect(_fila(como_admin, ADMIN_EMAIL).get_by_test_id("eliminar")).to_be_disabled()


def test_paginacion_de_la_tabla(como_admin, api_apoyo):
    """Con más de 10 usuarios, 'Siguiente' muestra la página 2 y 'Anterior' regresa a la 1."""
    for _ in range(11):
        api_apoyo.post("/api/users", json={"nombre": "Fila De Prueba", "email": correo_unico("ui"), "password": PASSWORD_PRUEBA}).raise_for_status()
    como_admin.get_by_test_id("boton-limpiar").click()
    expect(como_admin.get_by_test_id("pagina")).to_contain_text("Página 1 de")
    expect(como_admin.locator("tbody tr")).to_have_count(10)
    como_admin.get_by_test_id("pagina-siguiente").click()
    expect(como_admin.get_by_test_id("pagina")).to_contain_text("Página 2 de")
    como_admin.get_by_test_id("pagina-anterior").click()
    expect(como_admin.get_by_test_id("pagina")).to_contain_text("Página 1 de")
    expect(como_admin.get_by_test_id("pagina-anterior")).to_be_disabled()

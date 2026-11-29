"""Frontend 01: pantallas de inicio de sesion y de registro."""

import re

import pytest
from playwright.sync_api import expect

from comun import ADMIN_EMAIL, ADMIN_PASSWORD, PASSWORD_PRUEBA, correo_unico
from conftest import iniciar_sesion


def _registrar(page, nombre, email, password, confirmar):
    page.goto("/#registro")
    page.get_by_test_id("registro-nombre").fill(nombre)
    page.get_by_test_id("registro-email").fill(email)
    page.get_by_test_id("registro-password").fill(password)
    page.get_by_test_id("registro-confirmar").fill(confirmar)
    page.get_by_test_id("registro-enviar").click()


def test_la_pagina_abre_en_el_inicio_de_sesion(page):
    """Al abrir la dirección principal se ve el título 'Sistema de usuarios' y el formulario 'Iniciar sesión' con Correo, Contraseña y el botón Entrar."""
    page.goto("/")
    expect(page).to_have_title("Sistema de usuarios")
    expect(page.get_by_role("heading", name="Iniciar sesión")).to_be_visible()
    vista = page.get_by_test_id("vista-login")
    expect(vista.get_by_label("Correo")).to_be_visible()
    expect(vista.get_by_label("Contraseña")).to_be_visible()
    expect(page.get_by_role("button", name="Entrar")).to_be_enabled()


def test_el_campo_de_contrasena_esta_oculto(page):
    """En el inicio de sesión, lo escrito en Contraseña ('Secreto123') no se muestra: el campo es de tipo password."""
    page.goto("/")
    page.get_by_test_id("login-password").fill("Secreto123")
    expect(page.get_by_test_id("login-password")).to_have_attribute("type", "password")


def test_enlace_a_registro_y_regreso(page):
    """Pulsando 'Regístrate' se muestra 'Crear cuenta'; pulsando 'Inicia sesión' se regresa al inicio de sesión."""
    page.goto("/")
    page.get_by_test_id("ir-registro").click()
    expect(page.get_by_role("heading", name="Crear cuenta")).to_be_visible()
    page.get_by_test_id("ir-login").click()
    expect(page.get_by_role("heading", name="Iniciar sesión")).to_be_visible()


def test_login_del_administrador_muestra_el_crud(page):
    """Escribiendo el correo y la contraseña del administrador y pulsando Entrar, se muestra la gestión de usuarios y el rol (admin)."""
    iniciar_sesion(page, ADMIN_EMAIL, ADMIN_PASSWORD)
    expect(page.get_by_test_id("vista-usuarios")).to_be_visible()
    expect(page.get_by_test_id("usuario-actual")).to_contain_text("(admin)")


def test_login_de_un_usuario_muestra_su_perfil(page, usuario_existente):
    """Entrando con un usuario normal 'Carla Ruiz', se muestra 'Mi perfil' con su correo y no aparece el CRUD."""
    iniciar_sesion(page, usuario_existente["email"], usuario_existente["password"])
    expect(page.get_by_test_id("perfil-nombre")).to_have_text("Carla Ruiz")
    expect(page.get_by_test_id("perfil-email")).to_have_text(usuario_existente["email"])
    expect(page.get_by_test_id("vista-usuarios")).to_be_hidden()


@pytest.mark.parametrize("email, password, caso", [
    (ADMIN_EMAIL, "ClaveIncorrecta1", "la contraseña equivocada 'ClaveIncorrecta1'"),
    ("nadie@example.com", "Prueba1234", "el correo inexistente 'nadie@example.com'"),
], ids=["password-mala", "correo-inexistente"])
def test_login_incorrecto_muestra_aviso(page, email, password, caso):
    """Intentando entrar con {caso}, aparece el aviso 'Correo o contrasena incorrectos' y se queda en el inicio de sesión."""
    iniciar_sesion(page, email, password)
    expect(page.get_by_test_id("aviso")).to_have_text("Correo o contrasena incorrectos")
    expect(page.get_by_test_id("vista-login")).to_be_visible()


@pytest.mark.parametrize("email, password", [("", ""), ("ana@example.com", ""), ("", "Prueba1234")], ids=["ambos-vacios", "sin-password", "sin-correo"])
def test_login_con_campos_vacios(page, email, password):
    """Pulsando Entrar con correo '{email}' y contraseña '{password}', aparece 'Escribe tu correo y tu contraseña'."""
    iniciar_sesion(page, email, password)
    expect(page.get_by_test_id("aviso")).to_have_text("Escribe tu correo y tu contraseña")


def test_registro_correcto_y_primer_acceso(page, api_apoyo):
    """Registrando 'María Fernanda Soto' con un correo nuevo y 'Prueba1234' (confirmada), aparece 'Cuenta creada' y esa cuenta puede iniciar sesión."""
    email = correo_unico("ui")
    _registrar(page, "María Fernanda Soto", email, PASSWORD_PRUEBA, PASSWORD_PRUEBA)
    expect(page.get_by_test_id("aviso")).to_contain_text("Cuenta creada")
    expect(page.get_by_test_id("login-email")).to_have_value(email)
    page.get_by_test_id("login-password").fill(PASSWORD_PRUEBA)
    page.get_by_test_id("login-enviar").click()
    expect(page.get_by_test_id("perfil-nombre")).to_have_text("María Fernanda Soto")


def test_registro_con_contrasenas_distintas(page):
    """Registrando con contraseña 'Prueba1234' y confirmación 'Prueba9999', aparece 'Las contraseñas no coinciden'."""
    _registrar(page, "Ana López", correo_unico("ui"), "Prueba1234", "Prueba9999")
    expect(page.get_by_test_id("aviso")).to_have_text("Las contraseñas no coinciden")


def test_registro_con_campos_vacios(page):
    """Pulsando Registrarme sin escribir nada, aparece 'Completa todos los campos'."""
    _registrar(page, "", "", "", "")
    expect(page.get_by_test_id("aviso")).to_have_text("Completa todos los campos")


@pytest.mark.parametrize("nombre, password, mensaje", [
    ("Ana123", "Prueba1234", "nombre:"),
    ("Ana López", "corta1", "al menos 8 caracteres"),
    ("Ana López", "sinNumeros", "una letra y un numero"),
], ids=["nombre-con-numeros", "password-corta", "password-sin-numero"])
def test_registro_muestra_las_reglas_incumplidas(page, nombre, password, mensaje):
    """Registrando el nombre '{nombre}' con la contraseña '{password}', el aviso de error menciona '{mensaje}'."""
    _registrar(page, nombre, correo_unico("ui"), password, password)
    expect(page.get_by_test_id("aviso")).to_contain_text(mensaje)
    expect(page.get_by_test_id("vista-registro")).to_be_visible()


def test_registro_con_correo_repetido(page, usuario_existente):
    """Registrando con el correo de una cuenta que ya existe, aparece 'Ya existe un usuario con ese correo'."""
    _registrar(page, "Otra Persona", usuario_existente["email"], PASSWORD_PRUEBA, PASSWORD_PRUEBA)
    expect(page.get_by_test_id("aviso")).to_have_text("Ya existe un usuario con ese correo")


def test_cerrar_sesion(como_admin):
    """Después de entrar como administrador, pulsando 'Cerrar sesión' se regresa al inicio de sesión y al recargar no se entra solo."""
    como_admin.get_by_test_id("boton-salir").click()
    expect(como_admin.get_by_test_id("vista-login")).to_be_visible()
    como_admin.reload()
    expect(como_admin.get_by_test_id("vista-login")).to_be_visible()


def test_la_sesion_se_conserva_al_recargar(como_admin):
    """Entrando como administrador y recargando la página, sigue en la gestión de usuarios."""
    como_admin.reload()
    expect(como_admin.get_by_test_id("vista-usuarios")).to_be_visible()


def test_en_pantalla_de_telefono_no_hay_desplazamiento_horizontal(page):
    """En una pantalla de 390 px de ancho, el inicio de sesión cabe sin desplazamiento horizontal."""
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto("/")
    expect(page.get_by_test_id("vista-login")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

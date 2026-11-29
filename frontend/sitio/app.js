"use strict";

const CLAVE_TOKEN = "token";
const POR_PAGINA = 10;
const estado = { usuario: null, pagina: 1, total: 0, buscar: "" };
const $ = (id) => document.getElementById(id);

// ---------------------------------------------------------------- utilidades
function mostrarAviso(mensaje, tipo = "ok") {
  const aviso = $("aviso");
  aviso.textContent = mensaje;
  aviso.className = `aviso ${tipo}`;
}

function ocultarAviso() {
  $("aviso").className = "aviso oculto";
}

async function api(metodo, ruta, cuerpo) {
  const cabeceras = {};
  const token = sessionStorage.getItem(CLAVE_TOKEN);
  if (token) cabeceras.Authorization = `Bearer ${token}`;
  if (cuerpo) cabeceras["Content-Type"] = "application/json";
  let respuesta;
  try {
    respuesta = await fetch(`/api${ruta}`, { method: metodo, headers: cabeceras, body: cuerpo ? JSON.stringify(cuerpo) : undefined });
  } catch {
    throw new Error("No se pudo conectar con el servidor");
  }
  const datos = respuesta.status === 204 ? null : await respuesta.json().catch(() => null);
  if (!respuesta.ok) {
    let mensaje = (datos && datos.detail) || `Error ${respuesta.status}`;
    if (datos && datos.errores) mensaje = datos.errores.map((e) => `${e.campo}: ${e.mensaje}`).join("\n");
    const error = new Error(mensaje);
    error.status = respuesta.status;
    throw error;
  }
  return datos;
}

function manejarError(error) {
  if (error.status === 401 && estado.usuario) {
    cerrarSesion();
  }
  mostrarAviso(error.message, "error");
}

function mostrarVista(nombre) {
  for (const vista of ["login", "registro", "perfil", "usuarios"]) {
    $(`vista-${vista}`).classList.toggle("oculto", vista !== nombre);
  }
}

function cerrarSesion() {
  sessionStorage.removeItem(CLAVE_TOKEN);
  estado.usuario = null;
  estado.pagina = 1;
  estado.buscar = "";
  $("sesion").classList.add("oculto");
  $("form-login").reset();
  location.hash = "#login";
  mostrarVista("login");
}

async function entrar(usuario) {
  estado.usuario = usuario;
  $("usuario-actual").textContent = `${usuario.nombre} (${usuario.rol})`;
  $("sesion").classList.remove("oculto");
  if (usuario.rol === "admin") {
    location.hash = "#usuarios";
    mostrarVista("usuarios");
    reiniciarFormulario();
    $("buscar").value = "";
    await cargarUsuarios();
  } else {
    location.hash = "#perfil";
    $("perfil-nombre").textContent = usuario.nombre;
    $("perfil-email").textContent = usuario.email;
    $("perfil-rol").textContent = usuario.rol;
    mostrarVista("perfil");
  }
}

// ---------------------------------------------------------------- CRUD
async function cargarUsuarios() {
  const parametros = new URLSearchParams({ pagina: estado.pagina, por_pagina: POR_PAGINA, buscar: estado.buscar });
  const datos = await api("GET", `/users?${parametros}`);
  estado.total = datos.total;
  const paginas = Math.max(1, Math.ceil(datos.total / POR_PAGINA));
  if (estado.pagina > paginas) {
    estado.pagina = paginas;
    return cargarUsuarios();
  }
  const cuerpo = $("filas");
  cuerpo.replaceChildren(...datos.usuarios.map(crearFila));
  $("total").textContent = `(${datos.total})`;
  $("pagina").textContent = `Página ${estado.pagina} de ${paginas}`;
  $("anterior").disabled = estado.pagina <= 1;
  $("siguiente").disabled = estado.pagina >= paginas;
  $("sin-resultados").classList.toggle("oculto", datos.usuarios.length > 0);
}

function crearFila(usuario) {
  const fila = document.createElement("tr");
  fila.dataset.email = usuario.email;
  for (const valor of [usuario.id, usuario.nombre, usuario.email, usuario.rol]) {
    const celda = document.createElement("td");
    celda.textContent = valor; // textContent: el nombre nunca se interpreta como HTML
    fila.appendChild(celda);
  }
  const acciones = document.createElement("td");
  const editar = document.createElement("button");
  editar.type = "button";
  editar.textContent = "Editar";
  editar.dataset.testid = "editar";
  editar.addEventListener("click", () => editarUsuario(usuario));
  const borrar = document.createElement("button");
  borrar.type = "button";
  borrar.textContent = "Eliminar";
  borrar.className = "peligro";
  borrar.dataset.testid = "eliminar";
  borrar.disabled = usuario.id === estado.usuario.id;
  borrar.addEventListener("click", () => eliminarUsuario(usuario));
  acciones.append(editar, borrar);
  fila.appendChild(acciones);
  return fila;
}

function reiniciarFormulario() {
  $("form-usuario").reset();
  $("usuario-id").value = "";
  $("titulo-formulario").textContent = "Nuevo usuario";
  $("usuario-guardar").textContent = "Crear usuario";
  $("ayuda-password").textContent = "Mínimo 8, con letra y número";
  $("usuario-cancelar").classList.add("oculto");
}

function editarUsuario(usuario) {
  ocultarAviso();
  $("usuario-id").value = usuario.id;
  $("usuario-nombre").value = usuario.nombre;
  $("usuario-email").value = usuario.email;
  $("usuario-rol").value = usuario.rol;
  $("usuario-password").value = "";
  $("titulo-formulario").textContent = `Editar usuario #${usuario.id}`;
  $("usuario-guardar").textContent = "Guardar cambios";
  $("ayuda-password").textContent = "Déjala vacía para no cambiarla";
  $("usuario-cancelar").classList.remove("oculto");
  $("usuario-nombre").focus();
}

async function eliminarUsuario(usuario) {
  if (!window.confirm(`¿Eliminar a ${usuario.nombre} (${usuario.email})?`)) return;
  try {
    await api("DELETE", `/users/${usuario.id}`);
    mostrarAviso("Usuario eliminado");
    reiniciarFormulario();
    await cargarUsuarios();
  } catch (error) {
    manejarError(error);
  }
}

// ---------------------------------------------------------------- eventos
$("form-login").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  ocultarAviso();
  const email = $("login-email").value.trim();
  const password = $("login-password").value;
  if (!email || !password) return mostrarAviso("Escribe tu correo y tu contraseña", "error");
  try {
    const datos = await api("POST", "/auth/login", { email, password });
    sessionStorage.setItem(CLAVE_TOKEN, datos.access_token);
    $("form-login").reset();
    await entrar(datos.usuario);
  } catch (error) {
    manejarError(error);
  }
});

$("form-registro").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  ocultarAviso();
  const nombre = $("registro-nombre").value.trim();
  const email = $("registro-email").value.trim();
  const password = $("registro-password").value;
  if (!nombre || !email || !password) return mostrarAviso("Completa todos los campos", "error");
  if (password !== $("registro-confirmar").value) return mostrarAviso("Las contraseñas no coinciden", "error");
  try {
    await api("POST", "/auth/register", { nombre, email, password });
    $("form-registro").reset();
    location.hash = "#login";
    mostrarVista("login");
    $("login-email").value = email;
    mostrarAviso("Cuenta creada. Ya puedes iniciar sesión.");
  } catch (error) {
    manejarError(error);
  }
});

$("form-usuario").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  ocultarAviso();
  const id = $("usuario-id").value;
  const datos = { nombre: $("usuario-nombre").value.trim(), email: $("usuario-email").value.trim(), rol: $("usuario-rol").value };
  const password = $("usuario-password").value;
  if (!datos.nombre || !datos.email || (!id && !password)) return mostrarAviso("Completa nombre, correo y contraseña", "error");
  if (password) datos.password = password;
  try {
    await api(id ? "PUT" : "POST", id ? `/users/${id}` : "/users", datos);
    mostrarAviso(id ? "Cambios guardados" : "Usuario creado");
    reiniciarFormulario();
    await cargarUsuarios();
  } catch (error) {
    manejarError(error);
  }
});

$("usuario-cancelar").addEventListener("click", () => { ocultarAviso(); reiniciarFormulario(); });
$("salir").addEventListener("click", () => { ocultarAviso(); cerrarSesion(); });

$("form-buscar").addEventListener("submit", (evento) => {
  evento.preventDefault();
  estado.buscar = $("buscar").value.trim();
  estado.pagina = 1;
  cargarUsuarios().catch(manejarError);
});
$("limpiar").addEventListener("click", () => {
  $("buscar").value = "";
  estado.buscar = "";
  estado.pagina = 1;
  cargarUsuarios().catch(manejarError);
});
$("anterior").addEventListener("click", () => { estado.pagina -= 1; cargarUsuarios().catch(manejarError); });
$("siguiente").addEventListener("click", () => { estado.pagina += 1; cargarUsuarios().catch(manejarError); });

window.addEventListener("hashchange", () => {
  if (estado.usuario) return;
  ocultarAviso();
  mostrarVista(location.hash === "#registro" ? "registro" : "login");
});

// ---------------------------------------------------------------- arranque
(async () => {
  if (sessionStorage.getItem(CLAVE_TOKEN)) {
    try {
      return await entrar(await api("GET", "/auth/me"));
    } catch {
      sessionStorage.removeItem(CLAVE_TOKEN);
    }
  }
  mostrarVista(location.hash === "#registro" ? "registro" : "login");
})();

"""Endpoints: salud, registro, login, perfil y CRUD de usuarios."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import config, security
from .db import obtener_sesion
from .models import Usuario
from .schemas import Credenciales, ListaUsuarios, Registro, Token, UsuarioCambios, UsuarioNuevo, UsuarioPublico
from .telemetry import registro

router = APIRouter(prefix="/api")
CORREO_REPETIDO = "Ya existe un usuario con ese correo"


def _guardar(sesion: Session) -> None:
    try:
        sesion.commit()
    except IntegrityError:
        sesion.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, CORREO_REPETIDO) from None


def _crear(sesion: Session, nombre: str, email: str, password: str, rol: str) -> Usuario:
    email = email.lower()
    if sesion.scalar(select(Usuario.id).where(Usuario.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, CORREO_REPETIDO)
    usuario = Usuario(nombre=nombre, email=email, password_hash=security.cifrar(password), rol=rol)
    sesion.add(usuario)
    _guardar(sesion)
    sesion.refresh(usuario)
    return usuario


def _buscar(sesion: Session, usuario_id: int) -> Usuario:
    usuario = sesion.get(Usuario, usuario_id)
    if usuario is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Usuario no encontrado")
    return usuario


# ------------------------------------------------------------------ salud
@router.get("/health")
def salud(sesion: Session = Depends(obtener_sesion)):
    sesion.execute(text("SELECT 1"))
    return {"status": "ok", "base_de_datos": "ok", "version": config.VERSION,
            "hora_mexico": datetime.now(config.ZONA_MEXICO).isoformat(timespec="seconds")}


# ------------------------------------------------------------------ autenticacion
@router.post("/auth/register", response_model=UsuarioPublico, status_code=status.HTTP_201_CREATED)
def registrar(datos: Registro, sesion: Session = Depends(obtener_sesion)):
    usuario = _crear(sesion, datos.nombre, datos.email, datos.password, "usuario")
    registro.info("Usuario registrado", extra={"evento": "registro", "usuario_id": usuario.id})
    return usuario


@router.post("/auth/login", response_model=Token)
def iniciar_sesion(datos: Credenciales, sesion: Session = Depends(obtener_sesion)):
    usuario = sesion.scalar(select(Usuario).where(Usuario.email == datos.email.lower()))
    if usuario is None or not security.coincide(datos.password, usuario.password_hash):
        registro.warning("Intento de acceso fallido", extra={"evento": "login_fallido"})
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Correo o contrasena incorrectos")
    registro.info("Inicio de sesion correcto", extra={"evento": "login", "usuario_id": usuario.id})
    return Token(access_token=security.crear_token(usuario), usuario=UsuarioPublico.model_validate(usuario))


@router.get("/auth/me", response_model=UsuarioPublico)
def perfil(actual: Usuario = Depends(security.usuario_actual)):
    return actual


# ------------------------------------------------------------------ CRUD de usuarios (administrador)
@router.get("/users", response_model=ListaUsuarios)
def listar(
    buscar: str = Query(default="", max_length=100),
    pagina: int = Query(default=1, ge=1),
    por_pagina: int = Query(default=10, ge=1, le=100),
    _: Usuario = Depends(security.solo_admin),
    sesion: Session = Depends(obtener_sesion),
):
    consulta = select(Usuario)
    if buscar.strip():
        patron = f"%{buscar.strip()}%"
        consulta = consulta.where(or_(Usuario.nombre.ilike(patron), Usuario.email.ilike(patron)))
    total = sesion.scalar(select(func.count()).select_from(consulta.subquery()))
    filas = sesion.scalars(consulta.order_by(Usuario.id).offset((pagina - 1) * por_pagina).limit(por_pagina)).all()
    return ListaUsuarios(total=total, pagina=pagina, por_pagina=por_pagina,
                         usuarios=[UsuarioPublico.model_validate(f) for f in filas])


@router.post("/users", response_model=UsuarioPublico, status_code=status.HTTP_201_CREATED)
def crear(datos: UsuarioNuevo, actual: Usuario = Depends(security.solo_admin), sesion: Session = Depends(obtener_sesion)):
    usuario = _crear(sesion, datos.nombre, datos.email, datos.password, datos.rol)
    registro.info("Usuario creado por el administrador", extra={"evento": "usuario_creado", "usuario_id": usuario.id})
    return usuario


@router.get("/users/{usuario_id}", response_model=UsuarioPublico)
def consultar(usuario_id: int, actual: Usuario = Depends(security.usuario_actual), sesion: Session = Depends(obtener_sesion)):
    if actual.rol != "admin" and actual.id != usuario_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Solo puedes consultar tu propio usuario")
    return _buscar(sesion, usuario_id)


@router.put("/users/{usuario_id}", response_model=UsuarioPublico)
def actualizar(usuario_id: int, datos: UsuarioCambios, actual: Usuario = Depends(security.solo_admin), sesion: Session = Depends(obtener_sesion)):
    usuario = _buscar(sesion, usuario_id)
    if datos.rol and usuario.id == actual.id and datos.rol != "admin":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No puedes quitarte el rol de administrador")
    if datos.nombre is not None:
        usuario.nombre = datos.nombre
    if datos.email is not None:
        correo = datos.email.lower()
        if sesion.scalar(select(Usuario.id).where(Usuario.email == correo, Usuario.id != usuario.id)):
            raise HTTPException(status.HTTP_409_CONFLICT, CORREO_REPETIDO)
        usuario.email = correo
    if datos.password is not None:
        usuario.password_hash = security.cifrar(datos.password)
    if datos.rol is not None:
        usuario.rol = datos.rol
    _guardar(sesion)
    registro.info("Usuario actualizado", extra={"evento": "usuario_actualizado", "usuario_id": usuario.id})
    return usuario


@router.delete("/users/{usuario_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar(usuario_id: int, actual: Usuario = Depends(security.solo_admin), sesion: Session = Depends(obtener_sesion)):
    if usuario_id == actual.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No puedes eliminar tu propia cuenta")
    usuario = _buscar(sesion, usuario_id)
    # DEMO: se olvida borrar el registro
    sesion.commit()
    registro.info("Usuario eliminado", extra={"evento": "usuario_eliminado", "usuario_id": usuario_id})
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ error controlado para probar alertas
@router.get("/debug/error")
def error_simulado(_: Usuario = Depends(security.solo_admin)):
    """Genera una excepcion a proposito: sirve para comprobar logs de excepciones, metricas de error y alertas."""
    raise RuntimeError("Error simulado para probar la observabilidad")

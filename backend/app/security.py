"""Contrasenas con bcrypt y sesiones con tokens JWT."""

from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from . import config
from .db import obtener_sesion
from .models import Usuario

esquema_bearer = HTTPBearer(auto_error=False)


def cifrar(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def coincide(password: str, password_hash: str) -> bool:
    datos = password.encode("utf-8")
    if len(datos) > 72:
        return False
    return bcrypt.checkpw(datos, password_hash.encode("ascii"))


def crear_token(usuario: Usuario) -> str:
    ahora = datetime.now(timezone.utc)
    carga = {"sub": str(usuario.id), "rol": usuario.rol, "iat": ahora, "exp": ahora + timedelta(minutes=config.JWT_MINUTOS)}
    return jwt.encode(carga, config.JWT_SECRET, algorithm="HS256")


def _no_autorizado(detalle: str) -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detalle, headers={"WWW-Authenticate": "Bearer"})


def usuario_actual(
    request: Request,
    credenciales: HTTPAuthorizationCredentials | None = Depends(esquema_bearer),
    sesion: Session = Depends(obtener_sesion),
) -> Usuario:
    if credenciales is None:
        raise _no_autorizado("Falta el token de acceso")
    try:
        carga = jwt.decode(credenciales.credentials, config.JWT_SECRET, algorithms=["HS256"], options={"require": ["exp", "sub"]})
        usuario_id = int(carga["sub"])
    except (jwt.PyJWTError, ValueError):
        raise _no_autorizado("Token invalido o vencido") from None
    usuario = sesion.get(Usuario, usuario_id)
    if usuario is None:
        raise _no_autorizado("El usuario del token ya no existe")
    request.state.usuario_id = usuario.id
    return usuario


def solo_admin(usuario: Usuario = Depends(usuario_actual)) -> Usuario:
    if usuario.rol != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Se requiere el rol de administrador")
    return usuario

"""Datos de entrada y salida de la API, con sus validaciones."""

import re
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Rol = Literal["admin", "usuario"]


def _validar_nombre(valor: str) -> str:
    valor = " ".join(valor.split())
    if len(valor) < 2:
        raise ValueError("El nombre debe tener al menos 2 caracteres")
    if not re.fullmatch(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ' .-]+", valor):
        raise ValueError("El nombre solo puede llevar letras, espacios, apostrofo, punto y guion")
    return valor


def _validar_password(valor: str) -> str:
    if len(valor) < 8:
        raise ValueError("La contrasena debe tener al menos 8 caracteres")
    if len(valor.encode("utf-8")) > 72:
        raise ValueError("La contrasena no puede pasar de 72 bytes")
    if not re.search(r"[A-Za-z]", valor) or not re.search(r"\d", valor):
        raise ValueError("La contrasena debe llevar al menos una letra y un numero")
    return valor


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)


class Registro(Entrada):
    nombre: str = Field(max_length=80)
    email: EmailStr
    password: str

    _nombre = field_validator("nombre")(_validar_nombre)
    _password = field_validator("password")(_validar_password)


class Credenciales(Entrada):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class UsuarioNuevo(Registro):
    rol: Rol = "usuario"


class UsuarioCambios(Entrada):
    nombre: Optional[str] = Field(default=None, max_length=80)
    email: Optional[EmailStr] = None
    password: Optional[str] = None
    rol: Optional[Rol] = None

    @field_validator("nombre")
    @classmethod
    def nombre_valido(cls, valor):
        return None if valor is None else _validar_nombre(valor)

    @field_validator("password")
    @classmethod
    def password_valida(cls, valor):
        return None if valor is None else _validar_password(valor)


class UsuarioPublico(BaseModel):
    """Lo que la API devuelve de un usuario (nunca incluye la contrasena ni su hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str
    email: str
    rol: Rol
    creado_en: datetime


class ListaUsuarios(BaseModel):
    total: int
    pagina: int
    por_pagina: int
    usuarios: list[UsuarioPublico]


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    usuario: UsuarioPublico

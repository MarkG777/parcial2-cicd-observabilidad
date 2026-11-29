"""Conexion a PostgreSQL con SQLAlchemy."""

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from . import config

motor = create_engine(config.DATABASE_URL, pool_pre_ping=True, pool_size=5, max_overflow=5)
Sesion = sessionmaker(bind=motor, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def obtener_sesion():
    """Dependencia de FastAPI: una sesion por peticion."""
    with Sesion() as sesion:
        yield sesion

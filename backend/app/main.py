"""Punto de entrada de la API."""

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.trace import Status, StatusCode
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from . import config, security, telemetry
from .db import Base, Sesion, motor
from .models import Usuario
from .routes import router
from .telemetry import contador_errores, contador_peticiones, histograma_latencia, registro


def preparar_base_de_datos(intentos: int = 30) -> None:
    """Espera a PostgreSQL, crea la tabla si falta y crea el administrador inicial."""
    for intento in range(1, intentos + 1):
        try:
            Base.metadata.create_all(motor)
            break
        except OperationalError:
            if intento == intentos:
                raise
            time.sleep(2)
    with Sesion() as sesion:
        if not sesion.scalar(select(Usuario.id).where(Usuario.email == config.ADMIN_EMAIL)):
            sesion.add(Usuario(nombre=config.ADMIN_NOMBRE, email=config.ADMIN_EMAIL,
                               password_hash=security.cifrar(config.ADMIN_PASSWORD), rol="admin"))
            sesion.commit()
            registro.info("Administrador inicial creado", extra={"evento": "admin_inicial"})


# Errores 4xx que se esperan durante el uso normal
ERRORES_FRECUENTES = [("POST", "/api/auth/login", 401), ("POST", "/api/auth/register", 422), ("GET", "/api/auth/me", 401),
                      ("GET", "/api/users", 401), ("GET", "no_encontrada", 404)]


def iniciar_contadores_en_cero() -> None:
    """Crea en cero los contadores de error antes de que ocurra el primero.

    Prometheus calcula cuanto SUBIO un contador. Si la serie apareciera ya en 1, ese primer error no
    contaria: la grafica quedaria en cero y la alerta de Grafana no se dispararia.
    """
    errores_del_servidor = [(metodo, ruta.path, 500) for ruta in router.routes for metodo in ruta.methods]
    for metodo, endpoint, status_code in errores_del_servidor + ERRORES_FRECUENTES:
        atributos = {"endpoint": endpoint, "metodo": metodo, "status_code": status_code}
        contador_peticiones.add(0, atributos)
        contador_errores.add(0, atributos)


@asynccontextmanager
async def ciclo_de_vida(_: FastAPI):
    preparar_base_de_datos()
    iniciar_contadores_en_cero()
    registro.info("API iniciada", extra={"evento": "inicio"})
    yield
    telemetry.apagar_telemetria()


telemetry.configurar_telemetria()
app = FastAPI(title="Sistema de usuarios", version=config.VERSION, lifespan=ciclo_de_vida,
              docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
app.include_router(router)


@app.middleware("http")
async def medir_peticion(request: Request, call_next):
    """Registra cada peticion: metodo, endpoint, status code, tiempo de respuesta y hora de Mexico."""
    inicio = time.perf_counter()
    estado = 500
    try:
        respuesta = await call_next(request)
        estado = respuesta.status_code
    except Exception as error:
        span = trace.get_current_span()
        span.record_exception(error)
        span.set_status(Status(StatusCode.ERROR, f"{type(error).__name__}: {error}"))
        registro.exception("Excepcion no controlada", extra={"evento": "excepcion", "ruta": request.url.path})
        respuesta = JSONResponse({"detail": "Error interno del servidor"}, status_code=500)
    duracion = round((time.perf_counter() - inicio) * 1000, 2)
    # Se usa la plantilla de la ruta (/api/users/{usuario_id}) para no crear una metrica por cada id
    plantilla = getattr(request.scope.get("route"), "path", "no_encontrada")
    atributos = {"endpoint": plantilla, "metodo": request.method, "status_code": estado}
    contador_peticiones.add(1, atributos)
    histograma_latencia.record(duracion, atributos)
    if estado >= 400:
        contador_errores.add(1, atributos)
    nivel = registro.error if estado >= 500 else registro.warning if estado >= 400 else registro.info
    if not (plantilla == "/api/health" and estado < 400):
        nivel(f"{request.method} {request.url.path} -> {estado} en {duracion} ms",
              extra={"evento": "peticion", "metodo": request.method, "endpoint": plantilla, "ruta": request.url.path,
                     "status_code": estado, "duracion_ms": duracion,
                     "usuario_id": getattr(request.state, "usuario_id", None) or "anonimo",
                     "ip_cliente": request.headers.get("x-forwarded-for", request.client.host if request.client else "")})
    return respuesta


@app.exception_handler(RequestValidationError)
async def datos_invalidos(_: Request, error: RequestValidationError):
    """Responde 422 con el campo y el motivo, sin repetir lo que envio el cliente (puede traer contrasenas)."""
    errores = [{"campo": ".".join(str(p) for p in e["loc"][1:]) or str(e["loc"][0]),
                "mensaje": e["msg"].replace("Value error, ", "")} for e in error.errors()]
    return JSONResponse({"detail": "Datos invalidos", "errores": errores}, status_code=422)


FastAPIInstrumentor.instrument_app(app, excluded_urls="api/health")
SQLAlchemyInstrumentor().instrument(engine=motor)

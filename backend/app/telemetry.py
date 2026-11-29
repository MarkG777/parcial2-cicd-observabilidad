"""
Observabilidad con OpenTelemetry (OTLP).

- Logs: JSON estructurado en consola (con la hora de Mexico) y enviados por OTLP.
- Metricas: peticiones, latencia y errores por endpoint, metodo y status code.
- Trazas: cada peticion HTTP y cada consulta a la base de datos.
"""

import json
import logging
import sys
from datetime import datetime

from opentelemetry import metrics, trace
from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.logging.handler import LoggingHandler
from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from . import config

# Atributos propios que se agregan a cada registro de log
CAMPOS_EXTRA = ("evento", "metodo", "endpoint", "ruta", "status_code", "duracion_ms", "usuario_id", "ip_cliente")


class FormatoJSON(logging.Formatter):
    """Una linea JSON por evento, con la marca de tiempo en la zona horaria de Mexico."""

    def format(self, registro: logging.LogRecord) -> str:
        salida = {
            "timestamp_mx": getattr(registro, "hora_mexico", ""),
            "nivel": registro.levelname,
            "servicio": config.NOMBRE_SERVICIO,
            "mensaje": registro.getMessage(),
        }
        for campo in CAMPOS_EXTRA:
            if hasattr(registro, campo):
                salida[campo] = getattr(registro, campo)
        contexto = trace.get_current_span().get_span_context()
        if contexto.is_valid:
            salida["trace_id"] = format(contexto.trace_id, "032x")
            salida["span_id"] = format(contexto.span_id, "016x")
        if registro.exc_info:
            salida["excepcion"] = self.formatException(registro.exc_info)
        return json.dumps(salida, ensure_ascii=False)


class HoraDeMexico(logging.Filter):
    """Agrega a cada registro la hora de Mexico, para que tambien viaje por OTLP hasta OpenObserve."""

    def filter(self, registro_log: logging.LogRecord) -> bool:
        registro_log.hora_mexico = datetime.fromtimestamp(registro_log.created, config.ZONA_MEXICO).isoformat(timespec="milliseconds")
        return True


registro = logging.getLogger("api")
registro.addFilter(HoraDeMexico())
_proveedores = []


def configurar_telemetria() -> None:
    consola = logging.StreamHandler(sys.stdout)
    consola.setFormatter(FormatoJSON())
    registro.handlers = [consola]
    registro.setLevel(logging.INFO)
    registro.propagate = False

    if not config.OTLP_ENDPOINT:
        registro.warning("Sin OTEL_EXPORTER_OTLP_ENDPOINT: la telemetria solo se escribe en consola", extra={"evento": "telemetria_local"})
        return

    base = config.OTLP_ENDPOINT.rstrip("/")
    recurso = Resource.create({"service.name": config.NOMBRE_SERVICIO, "service.version": config.VERSION})

    trazas = TracerProvider(resource=recurso)
    trazas.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{base}/v1/traces")))
    trace.set_tracer_provider(trazas)

    lector = PeriodicExportingMetricReader(OTLPMetricExporter(endpoint=f"{base}/v1/metrics"), export_interval_millis=10000)
    metricas = MeterProvider(resource=recurso, metric_readers=[lector])
    metrics.set_meter_provider(metricas)

    logs = LoggerProvider(resource=recurso)
    logs.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter(endpoint=f"{base}/v1/logs")))
    set_logger_provider(logs)
    registro.addHandler(LoggingHandler(level=logging.INFO, logger_provider=logs))

    _proveedores.extend([trazas, metricas, logs])


def apagar_telemetria() -> None:
    for proveedor in _proveedores:
        proveedor.shutdown()


_medidor = metrics.get_meter("api-usuarios")
contador_peticiones = _medidor.create_counter("app_peticiones", unit="1", description="Peticiones HTTP atendidas")
contador_errores = _medidor.create_counter("app_errores", unit="1", description="Respuestas HTTP con codigo 4xx o 5xx")
histograma_latencia = _medidor.create_histogram("app_latencia", unit="ms", description="Tiempo de respuesta por peticion")

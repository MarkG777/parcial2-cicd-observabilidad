"""Genera los tableros de Grafana (JSON) y las alertas. Ejecutar solo cuando se cambie algun panel."""

import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
GRAFANA = RAIZ / "observabilidad" / "grafana"
DS = {"type": "prometheus", "uid": "prometheus"}


def panel(numero, titulo, consultas, x, y, w=12, h=8, unidad=None, tipo="timeseries", descripcion="", extra=None):
    configuracion = {"defaults": {"unit": unidad} if unidad else {}, "overrides": []}
    resultado = {
        "id": numero, "type": tipo, "title": titulo, "description": descripcion, "datasource": DS,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "targets": [{"refId": chr(65 + i), "datasource": DS, "expr": expr, "legendFormat": leyenda} for i, (expr, leyenda) in enumerate(consultas)],
        "fieldConfig": configuracion,
    }
    if extra:
        resultado.update(extra)
    return resultado


def tablero(uid, titulo, paneles):
    return {"uid": uid, "title": titulo, "tags": ["parcial2"], "timezone": "America/Mexico_City", "schemaVersion": 39,
            "refresh": "15s", "time": {"from": "now-1h", "to": "now"}, "panels": paneles}


API = tablero("api-endpoints", "API - endpoints (Prometheus)", [
    panel(1, "Peticiones por segundo por endpoint", [("sum by (metodo, endpoint) (rate(app_peticiones_total[1m]))", "{{metodo}} {{endpoint}}")], 0, 0, unidad="reqps"),
    panel(2, "Tiempo de respuesta p95 por endpoint", [("histogram_quantile(0.95, sum by (le, endpoint) (rate(app_latencia_milliseconds_bucket[5m])))", "{{endpoint}}")], 12, 0, unidad="ms"),
    panel(3, "Tiempo de respuesta promedio por endpoint", [("sum by (endpoint) (rate(app_latencia_milliseconds_sum[5m])) / sum by (endpoint) (rate(app_latencia_milliseconds_count[5m]))", "{{endpoint}}")], 0, 8, unidad="ms"),
    panel(4, "Peticiones por status code", [("sum by (status_code) (increase(app_peticiones_total[5m]))", "{{status_code}}")], 12, 8),
    panel(5, "Tasa de error HTTP 5xx (%)", [('100 * (sum(rate(app_peticiones_total{status_code=~"5.."}[5m])) or vector(0)) / clamp_min(sum(rate(app_peticiones_total[5m])), 0.001)', "5xx")], 0, 16, unidad="percent"),
    panel(6, "Errores 4xx y 5xx por endpoint", [("sum by (endpoint, status_code) (increase(app_errores_total[5m]))", "{{endpoint}} {{status_code}}")], 12, 16),
])

SERVIDOR = tablero("servidor-ec2", "Servidor EC2 (CPU, RAM, ancho de banda, temperatura)", [
    panel(1, "CPU en uso", [('100 * (1 - avg(rate(node_cpu_seconds_total{mode="idle"}[1m])))', "CPU")], 0, 0, unidad="percent"),
    panel(2, "Memoria RAM en uso", [("100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)", "RAM")], 12, 0, unidad="percent"),
    panel(3, "Ancho de banda (recibido y enviado)", [
        ('sum(rate(system_network_io_bytes_total{direction="receive", device!="lo"}[1m]))', "recibido"),
        ('sum(rate(system_network_io_bytes_total{direction="transmit", device!="lo"}[1m]))', "enviado")], 0, 8, unidad="Bps"),
    panel(4, "Disco en uso (/)", [('100 * (1 - node_filesystem_avail_bytes{mountpoint="/"} / node_filesystem_size_bytes{mountpoint="/"})', "disco")], 12, 8, unidad="percent"),
    panel(5, "Temperatura del procesador", [("max(node_hwmon_temp_celsius > -40) or max(node_thermal_zone_temp > -40)", "temperatura")], 0, 16, 12, 8, unidad="celsius", tipo="stat",
          descripcion="Lectura directa del sensor del sistema. Si dice 'Sin sensor' es porque la maquina virtual no expone ninguno; no se estima ni se simula. En la EC2 el disco virtual publica -273.1 (cero absoluto), valor que se descarta.",
          extra={"fieldConfig": {"defaults": {"unit": "celsius", "noValue": "Sin sensor"}, "overrides": []}}),
    panel(6, "Sensores de temperatura detectados", [("(count(node_hwmon_temp_celsius > -40) or vector(0)) + (count(node_thermal_zone_temp > -40) or vector(0))", "sensores")], 12, 16, 12, 8, tipo="stat"),
])


def regla(uid, titulo, expr, umbral, duracion, resumen, operador="gt"):
    return {
        "uid": uid, "title": titulo, "condition": "C", "for": duracion, "noDataState": "OK", "execErrState": "Error",
        "annotations": {"summary": resumen}, "labels": {"proyecto": "parcial2"},
        "data": [
            {"refId": "A", "relativeTimeRange": {"from": 300, "to": 0}, "datasourceUid": "prometheus", "model": {"refId": "A", "expr": expr, "instant": True}},
            {"refId": "C", "datasourceUid": "__expr__", "model": {"refId": "C", "type": "threshold", "expression": "A",
             "conditions": [{"evaluator": {"type": operador, "params": [umbral]}}]}},
        ],
    }


ALERTAS = {"apiVersion": 1, "groups": [{"orgId": 1, "name": "operacion", "folder": "Parcial 2", "interval": "1m", "rules": [
    regla("api-5xx", "Errores 5xx en la API", 'sum(increase(app_peticiones_total{status_code=~"5.."}[5m])) or vector(0)', 0, "0m", "La API respondio con errores 5xx en los ultimos 5 minutos"),
    regla("api-latencia", "Latencia p95 mayor a 1.5 s", "histogram_quantile(0.95, sum by (le) (rate(app_latencia_milliseconds_bucket[5m])))", 1500, "2m", "El 95 % de las peticiones tarda mas de 1.5 segundos"),
    regla("cpu-alta", "CPU del servidor mayor a 85 %", '100 * (1 - avg(rate(node_cpu_seconds_total{mode="idle"}[2m])))', 85, "3m", "El procesador del servidor esta saturado"),
    regla("ram-alta", "RAM del servidor mayor a 90 %", "100 * (1 - node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)", 90, "3m", "Queda menos del 10 % de memoria disponible"),
    regla("telemetria-caida", "Sin telemetria de la aplicacion", 'up{job="aplicacion"}', 1, "2m", "Prometheus no puede leer las metricas de la aplicacion", operador="lt"),
]}]}


def escribir(ruta, contenido):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(contenido, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    escribir(GRAFANA / "dashboards" / "api.json", API)
    escribir(GRAFANA / "dashboards" / "servidor.json", SERVIDOR)
    escribir(GRAFANA / "provisioning" / "alerting" / "alertas.yaml", ALERTAS)  # JSON es YAML valido
    print("tableros y alertas generados")

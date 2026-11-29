"""
Crea (o vuelve a crear) en OpenObserve el tablero del proyecto y las alertas operativas.

Uso:  python scripts/configurar_openobserve.py [URL]      URL por defecto: http://localhost/o2
Las credenciales se toman de las variables ZO_ROOT_USER_EMAIL y ZO_ROOT_USER_PASSWORD (o del .env).
"""

import os
import sys
import time

from openobserve_api import OpenObserve, cargar_env

TITULO = "Proyecto Parcial 2 - CI/CD y observabilidad"
CARPETA = "default"


# ------------------------------------------------------------------ construccion de paneles
def _eje(alias, etiqueta=None):
    return {"label": etiqueta or alias, "alias": alias, "column": alias}


def panel(numero, titulo, tipo, consulta, stream, tipo_stream="logs", x=(), y=(), desglose=(), posicion=(0, 0, 96, 9),
          descripcion="", unidad=None, promql=False, leyenda=""):
    columna, fila, ancho, alto = posicion
    configuracion = {"show_legends": True, "legends_position": "bottom", "connect_nulls": True, "decimals": 2}
    if unidad:
        configuracion.update({"unit": "custom", "unit_custom": unidad})
    if tipo == "table":
        configuracion.update({"table_pagination": True, "table_pagination_rows_per_page": 10, "wrap_table_cells": True})
    return {
        "id": f"panel_{numero}", "type": tipo, "title": titulo, "description": descripcion,
        "queryType": "promql" if promql else "sql",
        "queries": [{
            "query": consulta, "customQuery": True,
            "fields": {"stream": stream, "stream_type": tipo_stream, "x": [_eje(a) for a in x], "y": [_eje(a) for a in y],
                       "breakdown": [_eje(a) for a in desglose],
                       "filter": {"filterType": "group", "logicalOperator": "AND", "conditions": []}},
            "config": {"promql_legend": leyenda},
        }],
        "layout": {"x": columna, "y": fila, "w": ancho, "h": alto, "i": numero},
        "config": configuracion,
    }


def tabla(numero, titulo, consulta, stream, columnas, posicion, descripcion=""):
    return panel(numero, titulo, "table", consulta, stream, x=columnas[:1], y=columnas[1:], posicion=posicion, descripcion=descripcion)


PIPELINE = [
    tabla(1, "Ejecuciones del pipeline (pruebas)",
          "SELECT timestamp_mx, resultado, commit_corto, rama, usuario, pruebas_total, pruebas_fallidas, duracion_s, url_ejecucion "
          "FROM \"pipeline_ci\" WHERE evento='pruebas' ORDER BY _timestamp DESC",
          "pipeline_ci", ["timestamp_mx", "resultado", "commit_corto", "rama", "usuario", "pruebas_total", "pruebas_fallidas", "duracion_s", "url_ejecucion"], (0, 0, 192, 20)),
    tabla(2, "Despliegues completados en EC2",
          "SELECT timestamp_mx, resultado, commit_corto, rama, usuario, servidor, duracion_s FROM \"pipeline_ci\" WHERE evento='despliegue' ORDER BY _timestamp DESC",
          "pipeline_ci", ["timestamp_mx", "resultado", "commit_corto", "rama", "usuario", "servidor", "duracion_s"], (0, 20, 192, 18)),
    tabla(3, "Pruebas del pipeline: peticiones por endpoint (T.R., status code, timeouts)",
          "SELECT metodo, endpoint, status_code, count(*) AS peticiones, round(avg(tiempo_respuesta_ms), 2) AS tr_promedio_ms, "
          "round(max(tiempo_respuesta_ms), 2) AS tr_maximo_ms, sum(CASE WHEN timeout_agotado THEN 1 ELSE 0 END) AS timeouts "
          "FROM \"pipeline_peticiones\" WHERE endpoint <> 'n/a' GROUP BY metodo, endpoint, status_code ORDER BY endpoint, metodo, status_code",
          "pipeline_peticiones", ["endpoint", "metodo", "status_code", "peticiones", "tr_promedio_ms", "tr_maximo_ms", "timeouts"], (0, 38, 192, 24)),
]

APLICACION = [
    panel(4, "Peticiones por intervalo y por endpoint", "line",
          "SELECT histogram(_timestamp) AS momento, endpoint AS serie, count(*) AS peticiones FROM \"app_logs\" WHERE evento='peticion' "
          "GROUP BY momento, serie ORDER BY momento", "app_logs", x=["momento"], y=["peticiones"], desglose=["serie"], posicion=(0, 0, 96, 18)),
    panel(5, "Tiempo de respuesta promedio por endpoint (ms)", "line",
          "SELECT histogram(_timestamp) AS momento, endpoint AS serie, round(avg(duracion_ms), 2) AS ms FROM \"app_logs\" WHERE evento='peticion' "
          "GROUP BY momento, serie ORDER BY momento", "app_logs", x=["momento"], y=["ms"], desglose=["serie"], posicion=(96, 0, 96, 18), unidad="ms"),
    panel(6, "Errores HTTP (4xx y 5xx) por status code", "bar",
          "SELECT histogram(_timestamp) AS momento, CAST(status_code AS VARCHAR) AS serie, count(*) AS errores FROM \"app_logs\" "
          "WHERE evento='peticion' AND status_code >= 400 GROUP BY momento, serie ORDER BY momento",
          "app_logs", x=["momento"], y=["errores"], desglose=["serie"], posicion=(0, 18, 96, 22)),
    tabla(7, "Ultimas peticiones (hora de Mexico)",
          "SELECT hora_mexico, metodo, endpoint, status_code, duracion_ms, severity FROM \"app_logs\" WHERE evento='peticion' ORDER BY _timestamp DESC",
          "app_logs", ["hora_mexico", "metodo", "endpoint", "status_code", "duracion_ms", "severity"], (96, 18, 96, 22)),
    tabla(8, "Excepciones del sistema",
          "SELECT body, severity, ruta, trace_id FROM \"app_logs\" WHERE evento='excepcion' ORDER BY _timestamp DESC",
          "app_logs", ["body", "severity", "ruta", "trace_id"], (0, 40, 192, 16)),
]

SERVIDOR = [
    panel(9, "CPU del servidor (% en uso)", "line",
          "SELECT histogram(_timestamp) AS momento, round(100 * (1 - avg(value)), 2) AS uso FROM \"system_cpu_utilization\" WHERE state='idle' "
          "GROUP BY momento ORDER BY momento", "system_cpu_utilization", "metrics", x=["momento"], y=["uso"], posicion=(0, 0, 96, 18), unidad="%"),
    panel(10, "Memoria RAM del servidor (% en uso)", "line",
          "SELECT histogram(_timestamp) AS momento, round(100 * avg(value), 2) AS uso FROM \"system_memory_utilization\" WHERE state='used' "
          "GROUP BY momento ORDER BY momento", "system_memory_utilization", "metrics", x=["momento"], y=["uso"], posicion=(96, 0, 96, 18), unidad="%"),
    panel(11, "Ancho de banda (bytes por segundo, recibido y enviado)", "line",
          "sum by (direction) (rate(system_network_io{device!=\"lo\"}[2m]))", "system_network_io", "metrics", posicion=(0, 18, 96, 22),
          promql=True, leyenda="{direction}", unidad="B/s"),
    tabla(12, "Temperatura del servidor (lectura del sensor)",
          "SELECT timestamp_mx, sensor_disponible, zonas_termicas, dispositivos_hwmon, mensaje FROM \"temperatura_servidor\" ORDER BY _timestamp DESC",
          "temperatura_servidor", ["timestamp_mx", "sensor_disponible", "zonas_termicas", "dispositivos_hwmon", "mensaje"], (96, 18, 96, 22),
          descripcion="Solo se muestran grados si la maquina expone un sensor fisico. No se estiman ni se simulan lecturas."),
    tabla(13, "Alertas disparadas",
          "SELECT alerta, stream, detalle, disparada_en FROM \"alertas_disparadas\" WHERE alerta <> 'configuracion' ORDER BY _timestamp DESC",
          "alertas_disparadas", ["alerta", "stream", "detalle", "disparada_en"], (0, 40, 192, 20)),
]

TABLERO = {
    "version": 8,
    "title": TITULO,
    "description": "Pipeline de CI/CD, aplicacion (logs, metricas) y recursos del servidor EC2",
    "tabs": [
        {"tabId": "default", "name": "Pipeline CI-CD", "panels": PIPELINE},
        {"tabId": "aplicacion", "name": "Aplicacion", "panels": APLICACION},
        {"tabId": "servidor", "name": "Servidor EC2", "panels": SERVIDOR},
    ],
    "variables": {"list": [], "showDynamicFilters": False},
    "defaultDatetimeDuration": {"type": "relative", "relativeTimePeriod": "3h"},
}

# ------------------------------------------------------------------ alertas
ALERTAS = [
    ("api_errores_5xx", "app_logs", "logs", "La API respondio con error 5xx",
     "SELECT _timestamp FROM \"app_logs\" WHERE evento='peticion' AND status_code >= 500"),
    ("api_latencia_alta", "app_logs", "logs", "Peticiones con tiempo de respuesta mayor a 1500 ms",
     "SELECT _timestamp FROM \"app_logs\" WHERE evento='peticion' AND duracion_ms > 1500"),
    ("api_accesos_fallidos", "app_logs", "logs", "Varios intentos de inicio de sesion fallidos",
     "SELECT _timestamp FROM \"app_logs\" WHERE evento='login_fallido'"),
    ("pipeline_fallido", "pipeline_ci", "logs", "Una ejecucion del pipeline fallo y el despliegue quedo bloqueado",
     "SELECT _timestamp FROM \"pipeline_ci\" WHERE evento='pruebas' AND resultado='fallo'"),
    ("servidor_memoria_alta", "system_memory_utilization", "metrics", "La memoria del servidor supera el 90 %",
     "SELECT _timestamp FROM \"system_memory_utilization\" WHERE state='used' AND value > 0.9"),
]
UMBRALES = {"api_accesos_fallidos": 10, "servidor_memoria_alta": 4}


def preparar_streams(o2: OpenObserve):
    """Los paneles y las alertas necesitan que el stream exista: se crea con un registro marcado como 'configuracion'."""
    ahora = time.strftime("%Y-%m-%dT%H:%M:%S")
    o2.ingerir("pipeline_ci", [{"evento": "configuracion", "resultado": "n/a", "timestamp_mx": ahora, "commit_corto": "n/a", "rama": "n/a",
                                "usuario": "n/a", "servidor": "n/a", "duracion_s": 0, "pruebas_total": 0, "pruebas_fallidas": 0, "url_ejecucion": "n/a"}])
    o2.ingerir("pipeline_peticiones", [{"evento": "configuracion", "metodo": "n/a", "endpoint": "n/a", "status_code": 0,
                                        "tiempo_respuesta_ms": 0.0, "timeout_agotado": False}])
    o2.ingerir("alertas_disparadas", [{"alerta": "configuracion", "stream": "n/a", "detalle": "Alertas configuradas", "disparada_en": ahora}])


def crear_tablero(o2: OpenObserve):
    estado, lista = o2.pedir("GET", f"/api/{o2.org}/dashboards?folder={CARPETA}")
    if estado == 200:
        for item in lista.get("dashboards", []):
            if item.get("title") == TITULO:
                identificador = item.get("dashboard_id") or item.get("dashboardId")
                o2.pedir("DELETE", f"/api/{o2.org}/dashboards/{identificador}?folder={CARPETA}")
    estado, respuesta = o2.pedir("POST", f"/api/{o2.org}/dashboards?folder={CARPETA}", TABLERO)
    print(f"tablero: {estado}", "" if estado in (200, 201) else str(respuesta)[:600])
    return estado in (200, 201)


def crear_alertas(o2: OpenObserve, url_destino: str):
    plantilla = {"name": "plantilla_proyecto", "type": "http",
                 "body": '[{"alerta": "{alert_name}", "stream": "{stream_name}", "detalle": "{alert_count} coincidencias", "disparada_en": "{alert_trigger_time_str}"}]'}
    estado, respuesta = o2.pedir("POST", f"/api/{o2.org}/alerts/templates", plantilla)
    if estado not in (200, 201):
        estado, respuesta = o2.pedir("PUT", f"/api/{o2.org}/alerts/templates/{plantilla['name']}", plantilla)
    print(f"plantilla de alerta: {estado}", "" if estado in (200, 201) else str(respuesta)[:300])

    destino = {"name": "registro_de_alertas", "type": "http", "method": "post", "template": plantilla["name"], "skip_tls_verify": False,
               "url": f"{url_destino}/api/{o2.org}/alertas_disparadas/_json",
               "headers": {"Authorization": o2.auth, "Content-Type": "application/json"}}
    estado, respuesta = o2.pedir("POST", f"/api/{o2.org}/alerts/destinations", destino)
    if estado not in (200, 201):
        estado, respuesta = o2.pedir("PUT", f"/api/{o2.org}/alerts/destinations/{destino['name']}", destino)
    print(f"destino de alerta: {estado}", "" if estado in (200, 201) else str(respuesta)[:300])

    estado, existentes = o2.pedir("GET", f"/api/v2/{o2.org}/alerts")
    existentes = {a["name"]: a.get("alert_id") for a in existentes.get("list", [])} if estado == 200 else {}
    correctas = 0
    for nombre, stream, tipo, descripcion, sql in ALERTAS:
        if nombre in existentes:
            o2.pedir("DELETE", f"/api/v2/{o2.org}/alerts/{existentes[nombre]}")
        alerta = {"name": nombre, "stream_name": stream, "stream_type": tipo, "description": descripcion, "enabled": True,
                  "is_real_time": False, "destinations": [destino["name"]],
                  "query_condition": {"type": "sql", "sql": sql},
                  "trigger_condition": {"period": 5, "operator": ">=", "threshold": UMBRALES.get(nombre, 1), "frequency": 1,
                                        "frequency_type": "minutes", "silence": 5}}
        estado, respuesta = o2.pedir("POST", f"/api/v2/{o2.org}/alerts?folder={CARPETA}", alerta)
        correctas += estado in (200, 201)
        print(f"alerta {nombre}: {estado}", "" if estado in (200, 201) else str(respuesta)[:300])
    return correctas == len(ALERTAS)


def main():
    cargar_env()
    url = sys.argv[1] if len(sys.argv) > 1 else "http://localhost/o2"
    # Las alertas se entregan al propio OpenObserve por su direccion PUBLICA: su proteccion contra SSRF
    # bloquea destinos de red privada y no se desactiva.
    url_destino = os.environ.get("URL_ALERTAS", url).rstrip("/")
    o2 = OpenObserve(url, os.environ["ZO_ROOT_USER_EMAIL"], os.environ["ZO_ROOT_USER_PASSWORD"])
    preparar_streams(o2)
    time.sleep(3)
    tablero = crear_tablero(o2)
    alertas = crear_alertas(o2, url_destino)
    sys.exit(0 if tablero and alertas else 1)


if __name__ == "__main__":
    main()

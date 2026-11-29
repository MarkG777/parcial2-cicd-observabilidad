"""
Busca sensores de temperatura en el servidor y reporta a OpenObserve lo que encuentra.

No inventa lecturas: si la maquina no expone ningun sensor (caso normal en una instancia EC2
virtualizada), el registro lo dice con sensor_disponible=false y sin ningun valor de grados.
"""

import base64
import glob
import json
import os
import time
import urllib.request
from datetime import datetime, timedelta, timezone

SYS = os.environ.get("RUTA_SYS", "/host/sys")
INTERVALO = int(os.environ.get("INTERVALO_SEGUNDOS", "60"))
MEXICO = timezone(timedelta(hours=-6))  # Ciudad de Mexico: UTC-6 todo el ano


def _leer(ruta):
    try:
        with open(ruta, encoding="utf-8") as archivo:
            return archivo.read().strip()
    except OSError:
        return None


def leer_sensores():
    lecturas = []
    for zona in glob.glob(f"{SYS}/class/thermal/thermal_zone*"):
        valor = _leer(f"{zona}/temp")
        if valor and valor.lstrip("-").isdigit():
            lecturas.append((_leer(f"{zona}/type") or os.path.basename(zona), int(valor) / 1000))
    for entrada in glob.glob(f"{SYS}/class/hwmon/hwmon*/temp*_input"):
        valor = _leer(entrada)
        if valor and valor.lstrip("-").isdigit():
            nombre = _leer(os.path.join(os.path.dirname(entrada), "name")) or "hwmon"
            lecturas.append((nombre, int(valor) / 1000))
    return lecturas


def registro():
    lecturas = leer_sensores()
    base = {
        "timestamp_mx": datetime.now(MEXICO).isoformat(timespec="seconds"),
        "zonas_termicas": len(glob.glob(f"{SYS}/class/thermal/thermal_zone*")),
        "dispositivos_hwmon": len(glob.glob(f"{SYS}/class/hwmon/hwmon*")),
        "sensor_disponible": bool(lecturas),
    }
    if lecturas:
        base["temperatura_c"] = round(max(v for _, v in lecturas), 1)
        base["detalle"] = ", ".join(f"{n}={v:.1f}" for n, v in lecturas)
        base["mensaje"] = "Lectura de sensor fisico"
    else:
        base["mensaje"] = "Sin sensor de temperatura: el servidor virtualizado no expone lecturas"
    return base


def enviar(dato):
    credencial = f"{os.environ['ZO_ROOT_USER_EMAIL']}:{os.environ['ZO_ROOT_USER_PASSWORD']}"
    peticion = urllib.request.Request(
        f"{os.environ['ZO_URL'].rstrip('/')}/api/default/temperatura_servidor/_json",
        data=json.dumps([dato]).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Basic " + base64.b64encode(credencial.encode()).decode()},
    )
    with urllib.request.urlopen(peticion, timeout=10) as respuesta:
        return respuesta.status


if __name__ == "__main__":
    while True:
        dato = registro()
        try:
            estado = enviar(dato)
            print(json.dumps({**dato, "envio": estado}, ensure_ascii=False))
        except Exception as error:  # OpenObserve puede tardar en arrancar: se reintenta en el siguiente ciclo
            print(json.dumps({**dato, "error_envio": str(error)}, ensure_ascii=False))
        time.sleep(INTERVALO)

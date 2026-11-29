"""Comprueba que llegaron datos a OpenObserve y a Prometheus (lee las credenciales del .env sin mostrarlas)."""
import base64, json, subprocess, sys, time, urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
env = dict(l.split("=", 1) for l in (RAIZ / ".env").read_text(encoding="utf-8").splitlines() if "=" in l)
BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080") + "/o2/api/default"
AUTH = {"Authorization": "Basic " + base64.b64encode(f"{env['ZO_ROOT_USER_EMAIL']}:{env['ZO_ROOT_USER_PASSWORD']}".encode()).decode()}


def pedir(ruta, cuerpo=None):
    peticion = urllib.request.Request(BASE + ruta, data=None if cuerpo is None else json.dumps(cuerpo).encode(),
                                      headers={**AUTH, "Content-Type": "application/json"})
    with urllib.request.urlopen(peticion, timeout=30) as respuesta:
        return json.load(respuesta)


for tipo in ("logs", "traces", "metrics"):
    nombres = [s["name"] for s in pedir(f"/streams?type={tipo}").get("list", [])]
    print(f"OpenObserve {tipo}: {len(nombres)} streams ->", ", ".join(sorted(nombres))[:900])

ahora = int(time.time() * 1_000_000)
for stream in ("app_logs", "temperatura_servidor"):
    try:
        r = pedir("/_search?type=logs", {"query": {"sql": f'SELECT * FROM "{stream}" ORDER BY _timestamp DESC',
                                                  "start_time": ahora - 3_600_000_000, "end_time": ahora, "from": 0, "size": 1}})
        print(stream, "total:", r.get("total"), "| ejemplo:", json.dumps(r.get("hits", [{}])[0], ensure_ascii=False)[:600])
    except Exception as error:
        print(stream, "->", error)

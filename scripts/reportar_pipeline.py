"""
RF-03: envia a OpenObserve (API HTTP/JSON) la trazabilidad del pipeline.

  python scripts/reportar_pipeline.py pruebas --backend success --frontend failure --carpeta artefactos
  python scripts/reportar_pipeline.py despliegue --resultado success --servidor mi-servidor --duracion 40

Toma commit, rama y usuario de las variables de GitHub Actions. Escribe ademas un resumen en la
pagina de la ejecucion (GITHUB_STEP_SUMMARY). Si OpenObserve no esta configurado o no responde,
avisa pero NO cambia el resultado del pipeline.
"""

import argparse
import json
import os
import sys
import xml.etree.ElementTree as ET
from collections import OrderedDict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from openobserve_api import OpenObserve  # noqa: E402

MEXICO = ZoneInfo("America/Mexico_City")


def contexto():
    sha = os.environ.get("GITHUB_SHA", "local")
    servidor = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    ejecucion = os.environ.get("GITHUB_RUN_ID", "")
    return {
        "timestamp_mx": datetime.now(MEXICO).isoformat(timespec="seconds"),
        "commit": sha,
        "commit_corto": sha[:7],
        "rama": os.environ.get("GITHUB_HEAD_REF") or os.environ.get("GITHUB_REF_NAME", "local"),
        "usuario": os.environ.get("GITHUB_ACTOR", "local"),
        "evento_git": os.environ.get("GITHUB_EVENT_NAME", "local"),
        "mensaje_commit": os.environ.get("MENSAJE_COMMIT", "").split("\n")[0][:200],
        "numero_ejecucion": int(os.environ.get("GITHUB_RUN_NUMBER", "0")),
        "url_ejecucion": f"{servidor}/{repo}/actions/runs/{ejecucion}" if ejecucion else "local",
    }


def leer_junit(carpeta: Path):
    pruebas = []
    for archivo in sorted(carpeta.rglob("junit_*.xml")):
        suite = archivo.stem.replace("junit_", "")
        for caso in ET.parse(archivo).getroot().iter("testcase"):
            fallo = caso.find("failure")
            if fallo is None:
                fallo = caso.find("error")
            omitida = caso.find("skipped")
            descripcion = next((p.get("value") for p in caso.iter("property") if p.get("name") == "descripcion"), "")
            pruebas.append({
                "suite": suite,
                "prueba": caso.get("name"),
                "archivo": caso.get("classname", ""),
                "resultado": "fallo" if fallo is not None else "omitida" if omitida is not None else "exito",
                "duracion_s": round(float(caso.get("time", 0)), 3),
                "descripcion": descripcion,
                "error": (fallo.get("message", "") if fallo is not None else "")[:800],
            })
    return pruebas


def leer_peticiones(carpeta: Path):
    peticiones = []
    for archivo in sorted(carpeta.rglob("peticiones_*.jsonl")):
        peticiones += [json.loads(l) for l in archivo.read_text(encoding="utf-8").splitlines() if l.strip()]
    return peticiones


def tabla_por_endpoint(peticiones):
    grupos = OrderedDict()
    for p in sorted(peticiones, key=lambda x: (x["endpoint"], x["metodo"])):
        g = grupos.setdefault((p["metodo"], p["endpoint"]), {"n": 0, "tiempos": [], "codigos": {}, "timeouts": 0, "ultima": ""})
        g["n"] += 1
        if p["tiempo_respuesta_ms"] is not None:
            g["tiempos"].append(p["tiempo_respuesta_ms"])
        codigo = str(p["status_code"] or "sin respuesta")
        g["codigos"][codigo] = g["codigos"].get(codigo, 0) + 1
        g["timeouts"] += bool(p["timeout_agotado"])
        g["ultima"] = max(g["ultima"], p["timestamp_mx"])
    filas = []
    for (metodo, endpoint), g in grupos.items():
        t = sorted(g["tiempos"]) or [0]
        filas.append({
            "metodo": metodo, "endpoint": endpoint, "peticiones": g["n"],
            "status_codes": ", ".join(f"{c}×{n}" for c, n in sorted(g["codigos"].items())),
            "tr_promedio_ms": round(sum(t) / len(t), 1), "tr_p95_ms": round(t[int(0.95 * (len(t) - 1))], 1),
            "tr_maximo_ms": round(t[-1], 1), "timeouts": g["timeouts"], "ultima_peticion_mx": g["ultima"],
        })
    return filas


def imprimir_y_resumir(texto):
    print(texto)
    ruta = os.environ.get("GITHUB_STEP_SUMMARY")
    if ruta:
        with open(ruta, "a", encoding="utf-8") as archivo:
            archivo.write(texto + "\n")


def conectar():
    url, usuario, password = (os.environ.get(v, "").strip() for v in ("OPENOBSERVE_URL", "OPENOBSERVE_USER", "OPENOBSERVE_PASSWORD"))
    if not (url and usuario and password):
        print("::warning::OpenObserve no esta configurado (faltan secretos): no se envia la trazabilidad.")
        return None
    return OpenObserve(url, usuario, password)


def enviar(o2, stream, registros):
    if o2 is None or not registros:
        return
    try:
        for i in range(0, len(registros), 500):
            o2.ingerir(stream, registros[i:i + 500])
        print(f"OpenObserve <- {len(registros)} registros en '{stream}'")
    except Exception as error:
        print(f"::warning::No se pudo enviar a OpenObserve ({stream}): {error}")


def reportar_pruebas(args):
    base = contexto()
    carpeta = Path(args.carpeta)
    pruebas, peticiones = leer_junit(carpeta), leer_peticiones(carpeta)
    fallidas = [p for p in pruebas if p["resultado"] == "fallo"]
    exito = args.backend == "success" and args.frontend == "success"
    resumen = {
        **base, "evento": "pruebas", "resultado": "exito" if exito else "fallo",
        "resultado_backend": args.backend, "resultado_frontend": args.frontend,
        "pruebas_total": len(pruebas), "pruebas_correctas": sum(p["resultado"] == "exito" for p in pruebas),
        "pruebas_fallidas": len(fallidas), "nombres_fallidas": "; ".join(f"{p['suite']}:{p['prueba']}" for p in fallidas)[:1500],
        "duracion_s": round(sum(p["duracion_s"] for p in pruebas), 1), "peticiones": len(peticiones),
        "timeouts": sum(bool(p["timeout_agotado"]) for p in peticiones),
        "despliegue": "autorizado" if exito else "bloqueado", "servidor": "n/a",
    }

    imprimir_y_resumir(f"## {'✅ Pruebas aprobadas' if exito else '❌ Pruebas fallidas: despliegue BLOQUEADO'}")
    imprimir_y_resumir(f"\n| Dato | Valor |\n|---|---|\n| Hora de México | {base['timestamp_mx']} |\n| Commit | `{base['commit_corto']}` {base['mensaje_commit']} |"
                       f"\n| Rama | {base['rama']} |\n| Usuario | {base['usuario']} |\n| Backend / Frontend | {args.backend} / {args.frontend} |"
                       f"\n| Pruebas | {resumen['pruebas_correctas']} correctas, {len(fallidas)} fallidas de {len(pruebas)} |"
                       f"\n| Peticiones / timeouts | {len(peticiones)} / {resumen['timeouts']} |")
    if fallidas:
        imprimir_y_resumir("\n### Pruebas que fallaron\n| Suite | Prueba | Qué comprobaba |\n|---|---|---|")
        for p in fallidas[:30]:
            imprimir_y_resumir(f"| {p['suite']} | `{p['prueba']}` | {p['descripcion'].replace('|', '/')} |")
    imprimir_y_resumir("\n### Tiempo de respuesta, status code y timeouts por endpoint\n"
                       "| Método | Endpoint | Peticiones | Status codes | T.R. prom. (ms) | T.R. p95 (ms) | T.R. máx. (ms) | Timeouts | Última (hora MX) |\n|---|---|---|---|---|---|---|---|---|")
    for f in tabla_por_endpoint(peticiones):
        imprimir_y_resumir(f"| {f['metodo']} | `{f['endpoint']}` | {f['peticiones']} | {f['status_codes']} | {f['tr_promedio_ms']} | "
                           f"{f['tr_p95_ms']} | {f['tr_maximo_ms']} | {f['timeouts']} | {f['ultima_peticion_mx'][11:23]} |")

    o2 = conectar()
    comun = {k: base[k] for k in ("commit_corto", "rama", "usuario", "numero_ejecucion")}
    enviar(o2, "pipeline_ci", [resumen])
    enviar(o2, "pipeline_pruebas", [{**comun, **p} for p in pruebas])
    enviar(o2, "pipeline_peticiones", [{**comun, **p} for p in peticiones])


def reportar_despliegue(args):
    base = contexto()
    exito = args.resultado == "success"
    registro = {**base, "evento": "despliegue", "resultado": "exito" if exito else "fallo", "servidor": args.servidor,
                "duracion_s": args.duracion, "despliegue": "completado" if exito else "fallido",
                "pruebas_total": 0, "pruebas_fallidas": 0}
    imprimir_y_resumir(f"## {'🚀 Despliegue completado en EC2' if exito else '❌ El despliegue en EC2 falló'}\n"
                       f"Commit `{base['commit_corto']}` · rama {base['rama']} · usuario {base['usuario']} · {base['timestamp_mx']} (hora de México)")
    enviar(conectar(), "pipeline_ci", [registro])


def main():
    analizador = argparse.ArgumentParser()
    sub = analizador.add_subparsers(dest="que", required=True)
    p = sub.add_parser("pruebas")
    p.add_argument("--backend", required=True)
    p.add_argument("--frontend", required=True)
    p.add_argument("--carpeta", default="artefactos")
    d = sub.add_parser("despliegue")
    d.add_argument("--resultado", required=True)
    d.add_argument("--servidor", default="EC2")
    d.add_argument("--duracion", type=int, default=0)
    args = analizador.parse_args()
    reportar_pruebas(args) if args.que == "pruebas" else reportar_despliegue(args)


if __name__ == "__main__":
    main()

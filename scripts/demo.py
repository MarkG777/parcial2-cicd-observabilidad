"""
Guion de la demostracion. Usa solo la biblioteca estandar de Python, mas git y gh.

  .\\demo.cmd                          menu
  .\\demo.cmd revisar                  consulta cada endpoint del servidor (hora MX, status code, T.R., timeout)
  .\\demo.cmd trafico                  genera peticiones para las graficas y la alerta de accesos fallidos
  .\\demo.cmd fallo endpoint           sube un commit con un error intencional en un endpoint
  .\\demo.cmd fallo visual             sube un commit con un error intencional en una pantalla
  .\\demo.cmd correcto                 corrige el error (si lo hay) y sube un commit valido
  .\\demo.cmd preparar                 sube un commit con fallo y enseguida uno correcto
  .\\demo.cmd estado                   ultimas ejecuciones de GitHub Actions y version desplegada
  .\\demo.cmd error500                 provoca una excepcion en la API (pide la contrasena de administrador)
  .\\demo.cmd abrir                    abre en el navegador las paginas que se van a mostrar
  .\\demo.cmd crud                     prueba el CRUD completo en el servidor (pide la contrasena de administrador)

Opciones: --si (no pide confirmacion), --sin-esperar (no sigue la ejecucion en GitHub),
--sin-navegador (no abre la ejecucion en el navegador).
"""

import getpass
import json
import os
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
REPO = "MarkG777/parcial2-cicd-observabilidad"
MEXICO = timezone(timedelta(hours=-6))  # Ciudad de Mexico: UTC-6 todo el ano
TIMEOUT = 5

# Errores intencionales: se aplican y se deshacen cambiando exactamente un texto
ERRORES = {
    "endpoint": {
        "archivo": "backend/app/routes.py",
        "bueno": "    sesion.delete(usuario)",
        "roto": "    # DEMO: se olvida borrar el registro",
        "titulo": "DELETE /api/users/{id} responde 204 pero no borra al usuario",
        "esperado": "fallan pytest (2 pruebas de eliminar) y Playwright (1 prueba de eliminar)",
    },
    "visual": {
        "archivo": "frontend/sitio/index.html",
        "bueno": "<th>Correo</th>",
        "roto": "<th>Corre0</th>",
        "titulo": "el encabezado de la tabla de usuarios queda mal escrito (Corre0)",
        "esperado": "falla Playwright (1 prueba de la tabla); pytest del backend pasa",
    },
}

# (metodo, ruta, cuerpo, status esperado, que comprueba)
REVISIONES = [
    ("GET", "/", None, 200, "pantalla principal"),
    ("GET", "/api/health", None, 200, "API y base de datos"),
    ("POST", "/api/auth/login", {"email": "nadie@example.com", "password": "Incorrecta123"}, 401, "login rechazado"),
    ("POST", "/api/auth/register", {"nombre": "x", "email": "no-es-correo", "password": "1"}, 422, "registro valida datos"),
    ("GET", "/api/auth/me", None, 401, "perfil exige sesion"),
    ("GET", "/api/users", None, 401, "CRUD: listar exige sesion"),
    ("POST", "/api/users", {}, 401, "CRUD: crear exige sesion"),
    ("PUT", "/api/users/1", {}, 401, "CRUD: editar exige sesion"),
    ("DELETE", "/api/users/1", None, 401, "CRUD: borrar exige sesion"),
    ("GET", "/api/no-existe", None, 404, "ruta inexistente"),
    ("GET", "/o2/healthz", None, 200, "OpenObserve"),
    ("GET", "/grafana/api/health", None, 200, "Grafana"),
]


def hora():
    return datetime.now(MEXICO).strftime("%Y-%m-%d %H:%M:%S")


def titulo(texto):
    print(f"\n{'=' * 100}\n{texto}  |  {hora()} (hora de Mexico)\n{'=' * 100}")


def ejecutar(*orden, revisar=True):
    resultado = subprocess.run(orden, cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if revisar and resultado.returncode != 0:
        sys.exit(f"Fallo la orden: {' '.join(orden)}\n{resultado.stdout}{resultado.stderr}")
    return resultado.stdout.strip()


def url_publica():
    url = os.environ.get("DEMO_URL") or ejecutar("gh", "variable", "get", "URL_PUBLICA", "--repo", REPO, revisar=False)
    if not url:
        sys.exit("No se pudo obtener la direccion del servidor. Revisa 'gh auth status' o define DEMO_URL.")
    return url.rstrip("/")


# ------------------------------------------------------------------ peticiones HTTP
def pedir(base, metodo, ruta, cuerpo=None, token=None):
    """Devuelve (status, T.R. en ms, texto de la respuesta, se agoto el tiempo)."""
    cabeceras = {"Content-Type": "application/json"}
    if token:
        cabeceras["Authorization"] = f"Bearer {token}"
    datos = None if cuerpo is None else json.dumps(cuerpo).encode()
    inicio = time.perf_counter()
    try:
        with urllib.request.urlopen(urllib.request.Request(base + ruta, data=datos, headers=cabeceras, method=metodo), timeout=TIMEOUT) as r:
            estado, texto = r.status, r.read().decode(errors="replace")
    except urllib.error.HTTPError as error:
        estado, texto = error.code, error.read().decode(errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        agotado = "timed out" in str(error).lower()
        return None, (time.perf_counter() - inicio) * 1000, str(error), agotado
    return estado, (time.perf_counter() - inicio) * 1000, texto, False


def linea(metodo, ruta, estado, ms, agotado, extra=""):
    print(f"[{hora()}] {metodo:<6} {ruta:<22} status={str(estado or 'sin respuesta'):<4} T.R.={ms:8.1f} ms "
          f"timeout={TIMEOUT}s agotado={'si' if agotado else 'no'}  {extra}")


def version_desplegada(base):
    estado, _, texto, _ = pedir(base, "GET", "/api/health")
    try:
        return json.loads(texto)["version"] if estado == 200 else "sin respuesta"
    except (ValueError, KeyError):
        return "sin respuesta"


def revisar(base):
    titulo(f"REVISION DEL SERVIDOR  {base}")
    correctas = 0
    for metodo, ruta, cuerpo, esperado, que in REVISIONES:
        estado, ms, _, agotado = pedir(base, metodo, ruta, cuerpo)
        bien = estado == esperado
        correctas += bien
        linea(metodo, ruta, estado, ms, agotado, f"{'OK   ' if bien else 'FALLA'} esperado={esperado}  {que}")
    print(f"\nResultado: {correctas} de {len(REVISIONES)} correctas. Version desplegada: {version_desplegada(base)}")
    return correctas == len(REVISIONES)


def trafico(base, rondas=3):
    titulo("GENERANDO TRAFICO (graficas, logs, trazas y alerta de accesos fallidos)")
    mezcla = [REVISIONES[i] for i in (0, 1, 2, 2, 3, 2, 5, 2, 9, 2, 1, 4)]
    for ronda in range(1, rondas + 1):
        print(f"-- ronda {ronda} de {rondas}")
        for metodo, ruta, cuerpo, _, _ in mezcla:
            estado, ms, _, agotado = pedir(base, metodo, ruta, cuerpo)
            linea(metodo, ruta, estado, ms, agotado)
            time.sleep(0.4)
    print(f"\nListo: {rondas * len(mezcla)} peticiones, {rondas * 5} accesos fallidos (la alerta se dispara con 10 o mas en 5 minutos).")
    print("En 1 a 2 minutos revisa en OpenObserve: Dashboards > pestanas 'Aplicacion' y 'Servidor EC2'.")


def entrar_como_admin(base):
    """Pide las credenciales a la persona (la contrasena no se muestra ni se guarda) y devuelve el token de sesion."""
    correo = input("Correo del administrador [admin@example.com]: ").strip() or "admin@example.com"
    clave = getpass.getpass("Contrasena del administrador (ADMIN_PASSWORD; no se muestra): ")
    estado, ms, texto, agotado = pedir(base, "POST", "/api/auth/login", {"email": correo, "password": clave})
    linea("POST", "/api/auth/login", estado, ms, agotado)
    if estado != 200:
        sys.exit("No se pudo iniciar sesion: revisa el correo y la contrasena.")
    return json.loads(texto)["access_token"]


def error500(base):
    titulo("EXCEPCION CONTROLADA EN LA API (log de excepcion, traza y alerta de errores 5xx)")
    token = entrar_como_admin(base)
    estado, ms, texto, agotado = pedir(base, "GET", "/api/debug/error", token=token)
    linea("GET", "/api/debug/error", estado, ms, agotado, texto[:80])
    print("\nEn 1 a 2 minutos: OpenObserve > Dashboards > 'Aplicacion' (Excepciones del sistema) y 'Servidor EC2' (Alertas disparadas).")


def crud(base):
    titulo(f"CRUD DE USUARIOS EN EL SERVIDOR  {base}")
    print("Se crea una cuenta temporal, se consulta, se modifica, se elimina y se comprueba que ya no exista.")
    token = entrar_como_admin(base)
    correo = f"demo.{secrets.token_hex(4)}@example.com"
    datos = {"nombre": "Usuario De Demostracion", "email": correo, "password": "Tmp1" + secrets.token_urlsafe(12), "rol": "usuario"}
    resultados, creado, eliminado = [], None, False

    def paso(que, metodo, ruta, esperado, cuerpo=None, comprobar=None):
        estado, ms, texto, agotado = pedir(base, metodo, ruta, cuerpo, token)
        respuesta = json.loads(texto) if estado in (200, 201) else None
        bien = estado == esperado and (comprobar is None or (respuesta is not None and comprobar(respuesta)))
        resultados.append(bien)
        plantilla = "/api/users/{id}" if ruta.startswith("/api/users/") else ruta.split("?")[0]
        linea(metodo, plantilla, estado, ms, agotado, f"{'OK   ' if bien else 'FALLA'} esperado={esperado}  {que}")
        return respuesta

    try:
        creado = paso("CREAR la cuenta temporal", "POST", "/api/users", 201, datos, lambda r: r["email"] == correo)
        if not creado:
            sys.exit("No se pudo crear la cuenta temporal; no se continua.")
        ruta = f"/api/users/{creado['id']}"
        paso("LEER: buscarla en la lista", "GET", f"/api/users?buscar={urllib.parse.quote(correo)}", 200,
             comprobar=lambda r: r["total"] == 1 and r["usuarios"][0]["id"] == creado["id"])
        paso("LEER: consultarla por su id", "GET", ruta, 200, comprobar=lambda r: r["nombre"] == datos["nombre"])
        paso("ACTUALIZAR el nombre", "PUT", ruta, 200, {"nombre": "Usuario Modificado"}, lambda r: r["nombre"] == "Usuario Modificado")
        paso("ELIMINAR la cuenta", "DELETE", ruta, 204)
        eliminado = resultados[-1]
        paso("COMPROBAR que ya no existe", "GET", ruta, 404)
    finally:
        if creado and not eliminado:
            estado, _, _, _ = pedir(base, "DELETE", f"/api/users/{creado['id']}", token=token)
            print(f"Limpieza de la cuenta temporal {correo}: status={estado}")
    print(f"\nResultado del CRUD en el servidor: {sum(resultados)} de 6 pasos correctos. Version desplegada: {version_desplegada(base)}")
    return sum(resultados) == 6


# ------------------------------------------------------------------ git y GitHub Actions
def errores_presentes():
    return [n for n, e in ERRORES.items() if e["roto"] in (RAIZ / e["archivo"]).read_bytes().decode("utf-8")]


def cambiar_texto(archivo, viejo, nuevo):
    ruta = RAIZ / archivo
    texto = ruta.read_bytes().decode("utf-8")  # en binario para conservar los saltos de linea
    if texto.count(viejo) != 1:
        sys.exit(f"No se puede aplicar el cambio: '{viejo}' no aparece exactamente una vez en {archivo}.")
    ruta.write_bytes(texto.replace(viejo, nuevo).encode("utf-8"))


def validar_repositorio():
    if ejecutar("git", "branch", "--show-current") != "main":
        sys.exit("Cambia a la rama main antes de continuar.")
    pendientes = ejecutar("git", "status", "--porcelain", "--untracked-files=no")
    if pendientes:
        sys.exit(f"Hay cambios sin guardar en el repositorio; revisalos antes de la demostracion:\n{pendientes}")
    ejecutar("git", "pull", "--ff-only", "--quiet", "origin", "main")


def confirmar(texto, opciones):
    if "--si" not in opciones and input(f"{texto} Escribe s para continuar: ").strip().lower() != "s":
        sys.exit("Cancelado: no se subio nada.")


def subir(mensaje, archivos=()):
    if archivos:
        ejecutar("git", "add", *archivos)
    pie = os.environ.get("DEMO_PIE", "")
    ejecutar("git", "commit", "--quiet", "--allow-empty", "-m", mensaje, *(["-m", pie] if pie else []))
    ejecutar("git", "push", "--quiet", "origin", "main")
    sha = ejecutar("git", "rev-parse", "HEAD")
    print(f"[{hora()}] push hecho: {sha[:7]}  {mensaje}")
    return sha


def buscar_ejecucion(sha):
    for _ in range(30):
        salida = ejecutar("gh", "run", "list", "--repo", REPO, "--commit", sha, "--json", "databaseId,url", revisar=False)
        if salida and json.loads(salida):
            return json.loads(salida)[0]
        time.sleep(3)
    sys.exit("GitHub todavia no muestra la ejecucion. Revisa la pestana Actions.")


def seguir(base, sha, abrir_navegador=True):
    ejecucion = buscar_ejecucion(sha)
    print(f"GitHub Actions: {ejecucion['url']}")
    if abrir_navegador:
        webbrowser.open(ejecucion["url"])
    vistos = {}
    while True:
        datos = json.loads(ejecutar("gh", "run", "view", str(ejecucion["databaseId"]), "--repo", REPO, "--json", "status,conclusion,jobs"))
        for trabajo in datos["jobs"]:
            estado = trabajo["conclusion"] or trabajo["status"]
            if vistos.get(trabajo["name"]) != estado:
                vistos[trabajo["name"]] = estado
                print(f"[{hora()}] {trabajo['name']:<36} {estado}")
        if datos["status"] == "completed":
            break
        time.sleep(8)

    version = version_desplegada(base)
    print(f"\nResultado del pipeline para {sha[:7]}: {datos['conclusion'].upper()}")
    despliegue = next((t["conclusion"] for t in datos["jobs"] if t["name"].startswith("Desplegar")), "skipped")
    if despliegue == "skipped":
        print(f"DESPLIEGUE BLOQUEADO: el trabajo de SSH se omitio; el commit {sha[:7]} no llego al servidor (version actual: {version}).")
    elif despliegue == "success" and version == sha[:7]:
        print(f"DESPLEGADO: el servidor ya responde con la version {version}.")
    else:
        print(f"Revisar: despliegue={despliegue}, version del servidor={version}.")
    return datos["conclusion"]


def hacer_fallo(base, tipo, opciones):
    if tipo not in ERRORES:
        sys.exit("Indica el tipo de error: endpoint o visual.")
    error = ERRORES[tipo]
    titulo(f"COMMIT CON ERROR INTENCIONAL ({tipo})")
    validar_repositorio()
    if errores_presentes():
        sys.exit("El codigo ya tiene un error de demostracion. Ejecuta primero: .\\demo.cmd correcto")
    print(f"Error: {error['titulo']}\nArchivo: {error['archivo']}\nResultado esperado: {error['esperado']}; el despliegue se bloquea.")
    confirmar("Esto sube un commit CON FALLO a GitHub.", opciones)
    cambiar_texto(error["archivo"], error["bueno"], error["roto"])
    print(ejecutar("git", "diff", "--unified=1"))
    sha = subir(f"DEMO FALLO: {error['titulo']}", [error["archivo"]])
    if "--sin-esperar" not in opciones:
        seguir(base, sha, "--sin-navegador" not in opciones)
    return sha


def hacer_correcto(base, opciones):
    titulo("COMMIT CORRECTO")
    validar_repositorio()
    rotos = errores_presentes()
    texto = "se corrige el error intencional" if rotos else "cambio valido sin errores"
    confirmar(f"Esto sube un commit CORRECTO a GitHub ({texto}) y despliega en la EC2.", opciones)
    for nombre in rotos:
        cambiar_texto(ERRORES[nombre]["archivo"], ERRORES[nombre]["roto"], ERRORES[nombre]["bueno"])
    if rotos:
        print(ejecutar("git", "diff", "--unified=1"))
    sha = subir(f"DEMO CORRECTO: {texto}", [ERRORES[n]["archivo"] for n in rotos])
    if "--sin-esperar" not in opciones:
        seguir(base, sha, "--sin-navegador" not in opciones)
    return sha


def preparar(base, tipo, opciones):
    """Deja en GitHub Actions una ejecucion fallida y una exitosa recientes."""
    confirmar("Se subiran DOS commits seguidos: uno con fallo y otro correcto.", opciones)
    opciones = set(opciones) | {"--si", "--sin-esperar"}
    mal = hacer_fallo(base, tipo, opciones)
    bien = hacer_correcto(base, opciones)
    titulo("SIGUIENDO LA EJECUCION CON FALLO")
    seguir(base, mal, abrir_navegador=False)
    titulo("SIGUIENDO LA EJECUCION CORRECTA")
    seguir(base, bien, "--sin-navegador" not in opciones)


def estado(base):
    titulo("ULTIMAS EJECUCIONES DE GITHUB ACTIONS")
    campos = "createdAt,conclusion,status,headSha,displayTitle,url"
    for r in json.loads(ejecutar("gh", "run", "list", "--repo", REPO, "--limit", "6", "--json", campos)):
        cuando = datetime.fromisoformat(r["createdAt"].replace("Z", "+00:00")).astimezone(MEXICO).strftime("%d-%m %H:%M")
        print(f"{cuando}  {(r['conclusion'] or r['status']):<12} {r['headSha'][:7]}  {r['displayTitle'][:70]}\n{'':13}{r['url']}")
    print(f"\nVersion desplegada en el servidor: {version_desplegada(base)}")
    if errores_presentes():
        print(f"AVISO: el codigo local tiene un error de demostracion ({', '.join(errores_presentes())}). Ejecuta: .\\demo.cmd correcto")


def abrir(base):
    titulo("ABRIENDO LAS PAGINAS DE LA DEMOSTRACION")
    for nombre, url in (("Aplicacion", base), ("GitHub Actions", f"https://github.com/{REPO}/actions"),
                        ("OpenObserve", f"{base}/o2/web/"), ("Grafana", f"{base}/grafana/dashboards"),
                        ("Repositorio", f"https://github.com/{REPO}")):
        print(f"{nombre:<16}{url}")
        webbrowser.open(url)
        time.sleep(1)


MENU = """
  1) Revisar el servidor (cada endpoint)
  2) Generar trafico para las graficas y alertas
  3) Subir commit CON FALLO en un endpoint
  4) Subir commit CON FALLO en una pantalla
  5) Subir commit CORRECTO (corrige y despliega)
  6) Preparar la presentacion (un fallo y un correcto seguidos)
  7) Ver ejecuciones de GitHub Actions y version desplegada
  8) Provocar un error 500
  9) Abrir en el navegador todo lo que se muestra
 10) Probar el CRUD en el servidor
  0) Salir
"""
OPCIONES_MENU = {"1": ["revisar"], "2": ["trafico"], "3": ["fallo", "endpoint"], "4": ["fallo", "visual"], "5": ["correcto"],
                 "6": ["preparar"], "7": ["estado"], "8": ["error500"], "9": ["abrir"], "10": ["crud"]}


def despachar(base, palabras, opciones):
    orden, resto = palabras[0], palabras[1:]
    acciones = {
        "revisar": lambda: revisar(base), "trafico": lambda: trafico(base), "error500": lambda: error500(base),
        "fallo": lambda: hacer_fallo(base, resto[0] if resto else "", opciones),
        "correcto": lambda: hacer_correcto(base, opciones),
        "preparar": lambda: preparar(base, resto[0] if resto else "endpoint", opciones),
        "estado": lambda: estado(base), "abrir": lambda: abrir(base), "crud": lambda: crud(base),
    }
    if orden not in acciones:
        sys.exit(__doc__)
    return acciones[orden]()


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    opciones = {a for a in sys.argv[1:] if a.startswith("--")}
    palabras = [a for a in sys.argv[1:] if not a.startswith("--")]
    base = url_publica()
    if palabras:
        resultado = despachar(base, palabras, opciones)
        sys.exit(1 if resultado is False else 0)
    while True:
        print(MENU)
        eleccion = input("Opcion: ").strip()
        if eleccion == "0":
            return
        if eleccion in OPCIONES_MENU:
            try:
                despachar(base, OPCIONES_MENU[eleccion], opciones)
            except SystemExit as aviso:  # un aviso no cierra el menu
                print(aviso)


if __name__ == "__main__":
    main()

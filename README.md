# Proyecto Parcial 2: CI/CD, pruebas automatizadas y observabilidad

Sistema de usuarios (Login, Register y CRUD) con entrega continua a AWS EC2 mediante GitHub Actions.
El despliegue **solo ocurre si pasan todas las pruebas**, y todo queda registrado en OpenObserve.

## Arquitectura

```
git push
  -> GitHub Actions
       1. Pruebas backend (pytest)          -> cada petición: hora MX, método, endpoint, status code, T.R., timeout
       2. Pruebas frontend (Playwright)
       3. Registro en OpenObserve (API HTTP/JSON): resultado, commit, rama y usuario (pase o falle)
       4. Despliegue por SSH a EC2          -> solo si 1 y 2 pasan; si no, nunca se abre la conexión SSH
  -> EC2 (un contenedor por servicio; solo el frontend publica los puertos 80 y 443)
       frontend (Caddy) -> /           pantallas
                           /api        api (FastAPI) -> db (PostgreSQL)
                           /o2         openobserve
                           /grafana    grafana -> prometheus <- node-exporter, otel-collector
       api --OTLP--> otel-collector --> openobserve (logs, métricas, trazas) y prometheus
       sensor-temperatura --> openobserve (informa si el servidor expone un sensor)
```

| Carpeta | Contenido |
|---|---|
| `backend/` | API FastAPI: autenticación con JWT, contraseñas con bcrypt, CRUD con roles, OpenTelemetry |
| `frontend/` | Pantallas (HTML, CSS, JavaScript) y configuración de Caddy |
| `pruebas/backend/` | pytest contra la API |
| `pruebas/frontend/` | Playwright contra las pantallas |
| `observabilidad/` | OpenTelemetry Collector, Prometheus, Grafana (tableros y alertas) y sensor de temperatura |
| `scripts/` | Generar `.env`, reportar el pipeline, configurar OpenObserve y desplegar |
| `.github/workflows/pipeline.yml` | Pipeline de GitHub Actions |

## Ejecutar en local

Requisitos: Docker y Python 3.12.

```bash
python scripts/generar_env.py                       # crea .env con contraseñas aleatorias (no se sube)
docker compose up -d --build                        # solo la aplicación (OTEL_ENDPOINT= para no enviar telemetría)
docker compose --profile observabilidad up -d       # aplicación + observabilidad
```

La aplicación queda en <http://localhost:8080>. Las cuentas iniciales son las del archivo `.env`.

## Pruebas

```bash
pip install -r pruebas/requirements.txt
playwright install chromium
pytest pruebas/backend
pytest pruebas/frontend
```

## Preparar el servidor (una sola vez)

La instancia necesita una IP elástica, un disco de al menos 20 GB y los puertos 22, 80 y 443 abiertos.
Desde la carpeta del proyecto:

```bash
ssh -i llave.pem ubuntu@IP "bash -s -- IP" < scripts/preparar_servidor.sh
```

El script instala Docker, crea memoria de intercambio, detiene contenedores anteriores sin borrarlos,
clona el repositorio, genera el `.env` del servidor y muestra los datos que se capturan en GitHub.

## Demostración

`demo.cmd` abre un menú para la presentación: revisa cada endpoint del servidor, genera tráfico, sube un
commit con un error intencional (en un endpoint o en una pantalla), sube el commit que lo corrige, sigue la
ejecución en GitHub Actions y comprueba qué versión quedó desplegada.

```powershell
.\demo.cmd
```

## Configuración en GitHub (Settings > Secrets and variables > Actions)

En Windows (con `gh` autenticado) se registran todos con un solo comando, sin mostrar sus valores:

```powershell
.\scripts\configurar_secretos.cmd "C:\ruta\llave.pem" IP
```

| Tipo | Nombre | Contenido |
|---|---|---|
| Secreto | `EC2_HOST` | IP elástica del servidor |
| Secreto | `EC2_SSH_KEY` | Contenido de la llave `.pem` |
| Secreto | `OPENOBSERVE_URL` | `https://<dominio>/o2` |
| Secreto | `OPENOBSERVE_USER` | Correo del usuario de OpenObserve |
| Secreto | `OPENOBSERVE_PASSWORD` | Contraseña de OpenObserve |
| Variable | `URL_PUBLICA` | `https://<dominio>` |
| Variable | `DESPLIEGUE_ACTIVO` | `true` para habilitar el despliegue |

El repositorio no contiene contraseñas, llaves ni direcciones del servidor.

## Temperatura del servidor

Las instancias EC2 virtualizadas no exponen sensores de temperatura. El sistema no estima ni simula lecturas:
el contenedor `sensor-temperatura` revisa `/sys/class/thermal` y `/sys/class/hwmon` y registra
`sensor_disponible=false` cuando no hay ninguno.

En la instancia usada no hay zonas térmicas y la única entrada es la del disco virtual (`nvme`), que
marca -273.1 °C (cero absoluto). Es un valor de relleno, por lo que el sensor y Grafana lo descartan.

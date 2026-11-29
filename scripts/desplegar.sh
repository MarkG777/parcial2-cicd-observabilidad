#!/usr/bin/env bash
# Se ejecuta EN LA EC2, enviado por el pipeline mediante SSH:  bash -s -- <commit>
# Descarga exactamente el commit que paso las pruebas y actualiza los contenedores.
set -euo pipefail

COMMIT="${1:?falta el commit a desplegar}"
CARPETA="$HOME/parcial2"

cd "$CARPETA"
echo "== $(TZ=America/Mexico_City date '+%F %T %Z') | desplegando ${COMMIT:0:7}"
git fetch --quiet origin
git checkout --quiet --force "$COMMIT"

export APP_VERSION="${COMMIT:0:7}"
docker compose --profile observabilidad up -d --build --remove-orphans
# Los archivos de configuracion montados no recrean el contenedor al cambiar: se reinician a proposito
docker compose --profile observabilidad restart frontend otel-collector prometheus grafana sensor-temperatura >/dev/null

echo "== esperando a la API"
for _ in $(seq 1 40); do
  estado=$(docker inspect -f '{{.State.Health.Status}}' "$(docker compose ps -q api)" 2>/dev/null || echo "sin-estado")
  [ "$estado" = "healthy" ] && break
  sleep 3
done
[ "$estado" = "healthy" ] || { echo "La API no quedo sana" >&2; docker compose logs api --tail 40; exit 1; }

echo "== tablero y alertas de OpenObserve"
SITIO=$(grep '^SITE_ADDRESS=' .env | cut -d= -f2-)
case "$SITIO" in :*) URL_O2="http://localhost/o2" ;; *) URL_O2="https://$SITIO/o2" ;; esac
for _ in $(seq 1 20); do curl -fsSk --max-time 5 "$URL_O2/healthz" >/dev/null 2>&1 && break; sleep 3; done
python3 scripts/configurar_openobserve.py "$URL_O2" || echo "AVISO: no se pudo actualizar el tablero de OpenObserve"

docker image prune -f >/dev/null
docker compose --profile observabilidad ps --format 'table {{.Service}}\t{{.Status}}'
echo "== despliegue terminado"

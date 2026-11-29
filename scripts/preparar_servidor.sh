#!/usr/bin/env bash
# Prepara la EC2 (Ubuntu). Se ejecuta una sola vez desde la computadora propia:
#
#   ssh -i llave.pem ubuntu@IP "bash -s -- IP" < scripts/preparar_servidor.sh
#
# Se puede repetir sin danar nada: cada paso revisa si ya esta hecho.
# No borra contenedores, imagenes ni datos anteriores.
set -euo pipefail

IP="${1:?falta la IP elastica del servidor, por ejemplo 3.14.15.92}"
[[ "$IP" =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]] || { echo "'$IP' no es una IPv4" >&2; exit 1; }
DOMINIO="${IP//./-}.sslip.io"     # nombre publico gratuito que apunta a la IP; permite HTTPS
REPO="https://github.com/MarkG777/parcial2-cicd-observabilidad.git"
CARPETA="$HOME/parcial2"

paso() { echo; echo "== $(TZ=America/Mexico_City date '+%F %T %Z') | $*"; }

paso "1/6 disco"
TOTAL_GB=$(df -BG --output=size / | tail -1 | tr -dc '0-9')
df -h /
if [ "$TOTAL_GB" -lt 18 ]; then
  echo "El disco tiene ${TOTAL_GB} GB y se necesitan al menos 20 GB." >&2
  echo "Amplia el volumen en AWS y reinicia la instancia antes de continuar." >&2
  exit 1
fi

paso "2/6 memoria de intercambio (swap de 2 GB)"
if swapon --show=NAME --noheadings | grep -q .; then
  echo "ya existe"
else
  sudo fallocate -l 2G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile >/dev/null
  sudo swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi
free -h

paso "3/6 Docker, Compose y Buildx"
if ! command -v docker >/dev/null; then
  sudo apt-get update -qq
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq docker.io docker-compose-v2 docker-buildx git
elif ! docker compose version >/dev/null 2>&1 || ! docker buildx version >/dev/null 2>&1; then
  sudo apt-get update -qq
  # los nombres cambian segun si Docker viene de Ubuntu o del repositorio de Docker
  if dpkg -s docker-ce >/dev/null 2>&1; then
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq docker-compose-plugin docker-buildx-plugin
  else
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq docker-compose-v2 docker-buildx
  fi
fi
sudo systemctl enable --now docker >/dev/null 2>&1
sudo usermod -aG docker "$USER"     # el pipeline usa docker sin sudo
docker --version
sudo docker compose version

paso "4/6 contenedores de practicas anteriores (se detienen, no se borran)"
for id in $(sudo docker ps -q); do
  proyecto=$(sudo docker inspect -f '{{index .Config.Labels "com.docker.compose.project"}}' "$id")
  [ "$proyecto" = "parcial2" ] && continue
  nombre=$(sudo docker inspect -f '{{.Name}}' "$id")
  sudo docker update --restart=no "$id" >/dev/null
  sudo docker stop "$id" >/dev/null
  echo "detenido: ${nombre#/}"
done
OCUPADOS=$(sudo ss -ltnpH '( sport = :80 or sport = :443 )' | grep -v docker-proxy || true)
if [ -n "$OCUPADOS" ]; then
  echo "Otro programa usa el puerto 80 o 443; hay que detenerlo:" >&2
  echo "$OCUPADOS" >&2
  exit 1
fi

paso "5/6 repositorio en $CARPETA"
if [ -d "$CARPETA/.git" ]; then
  git -C "$CARPETA" fetch --quiet origin
  git -C "$CARPETA" checkout --quiet --force origin/main
else
  git clone --quiet "$REPO" "$CARPETA"
fi
git -C "$CARPETA" log --oneline -1

paso "6/6 archivo .env (contrasenas aleatorias, solo existe en el servidor)"
cd "$CARPETA"
[ -f .env ] || python3 scripts/generar_env.py --servidor
sed -i "s|^SITE_ADDRESS=.*|SITE_ADDRESS=$DOMINIO|" .env
chmod 600 .env

cat <<FIN

== servidor listo
Direccion publica:  https://$DOMINIO
OpenObserve:        https://$DOMINIO/o2
Grafana:            https://$DOMINIO/grafana/

Secretos y variables que se capturan en GitHub (Settings > Secrets and variables > Actions):
  secreto  EC2_HOST              $IP
  secreto  EC2_SSH_KEY           contenido completo de la llave .pem
  secreto  OPENOBSERVE_URL       https://$DOMINIO/o2
  secreto  OPENOBSERVE_USER      valor de ZO_ROOT_USER_EMAIL
  secreto  OPENOBSERVE_PASSWORD  valor de ZO_ROOT_USER_PASSWORD
  variable URL_PUBLICA           https://$DOMINIO
  variable DESPLIEGUE_ACTIVO     true

Las contrasenas se consultan en el servidor con:  cat ~/parcial2/.env
FIN

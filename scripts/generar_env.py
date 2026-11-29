"""
Crea el archivo .env con contrasenas aleatorias. El .env NUNCA se sube al repositorio.

Uso:  python scripts/generar_env.py                 (entorno local)
      python3 scripts/generar_env.py --servidor     (en la EC2)
No sobrescribe un .env existente.
"""

import argparse
import os
import secrets
import string
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def contrasena(largo=16):
    """Contrasena aleatoria con mayusculas, minusculas, numeros y un simbolo seguro para .env."""
    alfabeto = string.ascii_letters + string.digits
    while True:
        texto = "".join(secrets.choice(alfabeto) for _ in range(largo - 1)) + secrets.choice("_-.")
        if any(c.isupper() for c in texto) and any(c.islower() for c in texto) and any(c.isdigit() for c in texto):
            return texto


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--servidor", action="store_true", help="puertos 80/443 para la EC2")
    args.add_argument("--admin-email", default="admin@example.com")
    opciones = args.parse_args()
    ruta = os.path.join(RAIZ, ".env")
    if os.path.exists(ruta):
        sys.exit(f"{ruta} ya existe: no se sobrescribe.")
    valores = {
        "POSTGRES_PASSWORD": secrets.token_hex(16),
        "JWT_SECRET": secrets.token_hex(32),
        "ADMIN_EMAIL": opciones.admin_email,
        "ADMIN_PASSWORD": contrasena(),
        "ZO_ROOT_USER_EMAIL": "observabilidad@example.com",
        "ZO_ROOT_USER_PASSWORD": contrasena(),
        "GRAFANA_ADMIN_PASSWORD": contrasena(),
        "SITE_ADDRESS": ":80",
        "HTTP_PORT": "80" if opciones.servidor else "8080",
        "HTTPS_PORT": "443" if opciones.servidor else "8443",
    }
    with open(ruta, "w", encoding="utf-8", newline="\n") as archivo:
        archivo.write("".join(f"{k}={v}\n" for k, v in valores.items()))
    if os.name != "nt":
        os.chmod(ruta, 0o600)
    print(f"Creado {ruta}")


if __name__ == "__main__":
    main()

#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ ! -f .env ]]; then
  echo "Falta .env. Copiá .env.example y completá AUTH_SECRET, COOKIE_SECURE, CORS_ORIGINS y CLOUDFLARE_TUNNEL_TOKEN."
  exit 1
fi

if ! grep -q '^CLOUDFLARE_TUNNEL_TOKEN=.\+' .env; then
  echo "CLOUDFLARE_TUNNEL_TOKEN vacío. Creá el túnel en Cloudflare Zero Trust y pegá el token."
  exit 1
fi

if [[ -d /mnt/vuelos ]]; then
  mkdir -p /mnt/vuelos/proyectos /mnt/vuelos/crudo /mnt/vuelos/mosaicos /mnt/vuelos/backups
  dest_has=$(find /mnt/vuelos/proyectos -mindepth 1 -maxdepth 1 -type d 2>/dev/null | head -1 || true)
  if [[ -z "$dest_has" && -d data/projects && -n "$(ls -A data/projects 2>/dev/null || true)" ]]; then
    echo "Copiando data/projects existentes a /mnt/vuelos/proyectos"
    cp -a data/projects/. /mnt/vuelos/proyectos/
  fi
fi

# Qué se arma: lo muestra la web en la barra de sesión (/api/version).
GIT_COMMIT="$(git rev-parse --short HEAD 2>/dev/null || true)"
if [[ -n "$GIT_COMMIT" ]] && ! git diff --quiet HEAD 2>/dev/null; then
  GIT_COMMIT="${GIT_COMMIT}+cambios"
fi
BUILD_DATE="$(date -u +%Y-%m-%dT%H:%MZ)"
export GIT_COMMIT BUILD_DATE

COMPOSE=(docker compose -f docker-compose.yml)
if [[ -f docker-compose.server.yml && -d /mnt/vuelos/crudo ]]; then
  COMPOSE+=(-f docker-compose.server.yml)
fi
"${COMPOSE[@]}" --profile cloudflare up -d --build
"${COMPOSE[@]}" --profile cloudflare ps

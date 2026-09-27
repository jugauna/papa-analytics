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

docker compose --profile cloudflare pull cloudflared || true
docker compose --profile cloudflare up -d --build
docker compose --profile cloudflare ps

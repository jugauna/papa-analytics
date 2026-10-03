#!/usr/bin/env bash
# Corre los tests del backend dentro de la imagen del backend (trae GDAL y rasterio).
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose build backend >/dev/null
docker run --rm -v "$PWD:/repo" -w /repo \
  -e DATA_DIR=/tmp/papa -e DATABASE_URL=sqlite:////tmp/papa/papa.db -e BACKUP_KEEP=0 \
  papa-analytics-backend sh -c "pip install -q -r backend/requirements-dev.txt && python -m pytest -q -p no:cacheprovider -W ignore tests $*"

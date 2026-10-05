# Papa Analytics GIS

App web **local-first** para análisis de papa con ortomosaicos de dron. Alternativa ligera a PIX4Dfields: proyectos, visor RGB/DSM, polígonos en hectáreas, VARI e informe PDF.

Se instala en esta PC o en otra con Docker. No sube vuelos a la nube.

## Requisitos

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Windows, Mac o Linux)
- Navegador moderno
- Para **solo ver** GeoTIFFs ya procesados: 8 GB RAM alcanzan
- Cosido de fotos crudas: opcional. Lo hace **Surco** en la Yoga (ver Cosida, abajo); NodeODM en Docker sigue sirviendo como alternativa.

## Instalar en este equipo o en otro

1. Copiá esta carpeta (o `git clone`) al disco. Los GeoTIFFs viven en `data/` y se pueden copiar junto con el repo.
2. En la raíz del proyecto:

```bash
docker compose up -d --build
```

En Windows, mejor `powershell -ExecutionPolicy Bypass -File scripts\local-up.ps1`: hace lo mismo y deja el commit a la vista (ver **Versión**).

3. Abrí [http://localhost:3000](http://localhost:3000)

La primera vez crea el **administrador** (usuario + contraseña de 8+). Después: **Usuarios** en el header para dar de alta editor/visor.

En internet (Ubuntu + Cloudflare): el frontend escucha solo en `127.0.0.1:3000`. El túnel publica **https://papa-analytics.jugauna.com**.

1. En Cloudflare Zero Trust → Networks → Tunnels, creá un túnel y un hostname `papa-analytics.jugauna.com` → servicio `http://frontend:3000`.
2. En el Ubuntu, `.env` con `AUTH_SECRET` largo, `COOKIE_SECURE=true`, `CORS_ORIGINS=https://papa-analytics.jugauna.com` y `CLOUDFLARE_TUNNEL_TOKEN=...`.
3. `scripts/server-up.sh` (hace `docker compose --profile cloudflare up -d --build` con el commit y la fecha del armado)

**Depósito:** el analista remoto sube fotos sueltas (no ZIP) en `/deposito`. En el Ubuntu el tera está en `/mnt/vuelos` (Samba `\\192.168.0.206\vuelos` → `P:\`). Crudo en `P:\crudo`, mosaicos de proyectos en `P:\proyectos`.

**Copia de la base:** el backend copia `papa.db` una vez por día a `/mnt/vuelos/backups` (en esta PC, `backups/`) y guarda las últimas 14. Para volver a una copia: `docker compose stop backend`, reemplazar `data/papa.db` por la copia y `docker compose start backend`.

**Cosida:** una sola app (https://papa-analytics.jugauna.com). El motor corre en la Yoga, puerto 3001 en LAN: **Surco**, el motor de Papa Field, con la misma API que NodeODM (en Papa Field: Configuración → Cosido para la web; `pythonw -m papa_field.nodo`). Es más rápido que OpenDroneMap y cose RGB y multiespectral. NodeODM sigue sirviendo igual (`docker compose --profile odm up -d`), pero no los dos a la vez en el mismo puerto. En el Ubuntu, `.env` con `NODEODM_URL=http://<IP-YOGA>:3001`. Si la notebook está apagada, el botón queda en “Motor Yoga apagado”.

En esta PC: [http://localhost:3000](http://localhost:3000). El puerto 3000 no queda abierto a la LAN.

Parar:

```bash
docker compose down
```

Los proyectos quedan en `./data` (SQLite + COGs). No se borran al bajar los contenedores.

## Uso (flujo del MVP)

1. **Nuevo proyecto** en la galería.
2. Importá un GeoTIFF RGB o **Procesar vuelo** (fotos DJI → Surco en la Yoga).
3. En el visor: capas, opacidad, basemap satelital.
4. **Área** o **Rectángulo** para delimitar el lote. Se calcula ha y m².
5. **Generador de índice** → VARI (TGI opcional). Paleta, histograma y sliders de rango.
6. **Exportar** → informe PDF con capturas, histograma y tabla de zonas.

Los GeoTIFFs grandes (1–3 GB) se convierten a COG en el backend. La primera importación puede tardar.

## Puertos

| Servicio | Puerto | Rol |
| --- | --- | --- |
| Frontend (Next.js) | 127.0.0.1:3000 | UI + proxy API/tiles (túnel Cloudflare) |
| Backend (FastAPI) | 127.0.0.1:8000 | Proyectos, VARI, zonas, PDF, login |
| TiTiler | 127.0.0.1:8080 | Teselas XYZ de los COG |
| Surco o NodeODM | 3001 | Cosido en la Yoga (LAN): Surco desde Papa Field, o NodeODM con `--profile odm`. No va por Cloudflare. |

API: [http://localhost:8000/docs](http://localhost:8000/docs)

## Estructura

```
backend/     FastAPI + Rasterio + ReportLab
frontend/    Next.js + MapLibre
data/        GeoTIFFs, COGs, papa.db (gitignored)
docker-compose.yml
```

## Generar ortomosaico con NodeODM en Docker (alternativa a Surco)

Con Docker Desktop + WSL2 los sliders de RAM no existen. En `C:\Users\<usuario>\.wslconfig`:

```ini
[wsl2]
memory=24GB
processors=8
swap=8GB
```

Después: `wsl --shutdown` y reabrí Docker Desktop (esta Slim tiene 32 GB; dejá ~8 GB para Windows).

```bash
docker compose --profile odm up -d --build
```

En el proyecto: **Procesar vuelo (fotos)**.

- Preset **Notebook**: más rápido (`fast-orthophoto`, 5 cm/px). Ideal para 200–700 fotos.
- Preset **Calidad**: más lento, mejor detalle.
- Subí JPEG / ZIP, o copiá la carpeta DJI a `data/incoming/NOMBRE_VUELO` y elegila en el panel.

La Radeon 860M **no acelera** OpenDroneMap (hace falta NVIDIA CUDA). Va por CPU: enchufá la notebook y no la uses para otra cosa mientras corre.

Parar solo el motor de fotos:

```bash
docker compose --profile odm stop nodeodm
```

## Base de datos

El esquema lo maneja Alembic (`backend/app/migrations`). Al arrancar, el backend lleva la base a la última revisión; una base de antes de Alembic se completa con las migraciones viejas y se marca en `0001`. Para un cambio de modelo, generar la revisión dentro de la imagen:

```bash
docker compose run --rm backend python -c "from alembic.config import Config; from alembic import command; c = Config(); c.set_main_option('script_location', 'app/migrations'); command.revision(c, message='qué cambia', autogenerate=True)"
```

## Versión

La versión está en `backend/app/version.py` y se sube con cada cambio que llega a server1: el último número para arreglos, el del medio para funciones nuevas. Se ve arriba a la derecha, junto al avatar (`v1.0.1 · <commit>`; en el celular sin el commit), completa en el menú del avatar y debajo del formulario de login; al pasar el mouse, la fecha del armado. También `/api/version` y `/health`. El commit lo ponen `scripts/server-up.sh` y `scripts/local-up.ps1`; con `+cambios` si se armó con cambios sin commitear, y vacío si se armó con `docker compose` a mano. Papa Field (la desktop) muestra la misma versión en Configuración.

## Casos y pruebas

Los flujos vigentes están en `docs/casos-de-uso/` y `docs/casos-de-prueba/`. Cada cambio de comportamiento se anota ahí (`docs/REGISTRO.md`). Tests automáticos: `tests/`.

Tests del backend: `scripts/test.sh` (corren en la imagen del backend, que ya trae GDAL). Frontend: `npm run lint`, `npm run typecheck` y `npm run build` en `frontend/`. GitHub Actions corre las dos cosas en cada push a `main` (`.github/workflows/ci.yml`).

## Fuera de este corte

PWA/MBTiles de campo y zonificación automática de papa (emergencia, lomos).

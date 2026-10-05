from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.auth import router as auth_router
from app.api.cultivo import router as cultivo_router
from app.api.deposito import router as deposito_router
from app.api.odm import router as odm_router
from app.api.projects import router as projects_router
from app.api.zones import router as zones_router
from app.core.config import settings
from app.core.db import SessionLocal, init_db
from app.core.errors import UserError
from app.services.auth import session_user, verify_file_token
from app.services.background import fail_interrupted_tasks
from app.services.backup import start_backups
from app.services.odm import odm_available
from app.services.odm_worker import resume_active_jobs
from app.version import __version__, build_info


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    settings.projects_dir.mkdir(parents=True, exist_ok=True)
    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    settings.incoming_dir.mkdir(parents=True, exist_ok=True)
    (settings.data_dir / "mosaicos").mkdir(parents=True, exist_ok=True)
    fail_interrupted_tasks()
    resume_active_jobs()
    start_backups()
    yield


app = FastAPI(title="Papa Analytics GIS", version=__version__, lifespan=lifespan)


@app.exception_handler(UserError)
async def user_error(_: Request, exc: UserError):
    return JSONResponse({"detail": str(exc)}, status_code=exc.status_code)


_origins = [item.strip() for item in settings.cors_origins.split(",") if item.strip()]
if not _origins or _origins == ["*"]:
    _origins = ["http://localhost:3000", "http://127.0.0.1:3000"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class FileAuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method != "OPTIONS" and request.url.path.startswith("/files"):
            token = request.query_params.get("token", "")
            if not verify_file_token(request.url.path, token):
                db = SessionLocal()
                try:
                    user = session_user(db, request.cookies.get(settings.cookie_name), touch=True)
                finally:
                    db.close()
                if not user:
                    return JSONResponse({"detail": "No autorizado"}, status_code=401)
        return await call_next(request)


app.add_middleware(FileAuthMiddleware)


@app.get("/health")
def health():
    odm_ok, odm_detail = odm_available()
    return {
        "ok": True,
        "service": "papa-analytics-backend",
        "version": __version__,
        "odm": odm_ok,
        "odm_detail": odm_detail,
    }


@app.get("/api/version")
def version():
    """Versión, commit y fecha del armado; la web la muestra en la barra de sesión."""
    return build_info()


app.include_router(auth_router, prefix="/api/auth", tags=["auth"])
app.include_router(projects_router, prefix="/api/projects", tags=["projects"])
app.include_router(cultivo_router, prefix="/api/projects", tags=["cultivo"])
app.include_router(zones_router, prefix="/api/projects", tags=["zones"])
app.include_router(odm_router, prefix="/api/odm", tags=["odm"])
app.include_router(deposito_router, prefix="/api/deposito", tags=["deposito"])

# Solo los rasters de los proyectos. La base, los informes y las fotos crudas no se publican.
app.mount("/files/projects", StaticFiles(directory=str(settings.projects_dir)), name="files")

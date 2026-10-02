from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    data_dir: Path = Path("/data")
    database_url: str = "sqlite:////data/papa.db"
    titiler_internal_url: str = "http://titiler:80"
    backend_public_url: str = "http://backend:8000"
    nodeodm_url: str = "http://nodeodm:3000"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    report_org: str = "Papa Analytics"
    report_contact: str = ""
    auth_secret: str = "dev-change-me"
    bootstrap_admin_user: str = "admin"
    bootstrap_admin_password: str = ""
    session_days: int = 14
    session_idle_minutes: int = 60
    session_online_seconds: int = 120
    cookie_secure: bool = False
    cookie_name: str = "papa_session"
    # Fuera de data_dir: /files publica esa carpeta.
    backup_dir: Path = Path("/backups")
    backup_keep: int = 14
    backup_every_hours: float = 24

    @property
    def projects_dir(self) -> Path:
        return self.data_dir / "projects"

    @property
    def reports_dir(self) -> Path:
        return self.data_dir / "reports"

    @property
    def incoming_dir(self) -> Path:
        return self.data_dir / "incoming"


settings = Settings()
settings.data_dir.mkdir(parents=True, exist_ok=True)
settings.projects_dir.mkdir(parents=True, exist_ok=True)
settings.reports_dir.mkdir(parents=True, exist_ok=True)
settings.incoming_dir.mkdir(parents=True, exist_ok=True)

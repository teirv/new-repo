import os
import secrets
from pathlib import Path


def _bool(name: str, default: bool = False) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    def __init__(self):
        self.data_dir = Path(os.getenv("DATA_DIR", "./data")).resolve()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.database_url = os.getenv("DATABASE_URL", f"sqlite:///{self.data_dir / 'jobscout.db'}")
        self.secret_key = os.getenv("SECRET_KEY") or self._persistent_secret()
        self.allow_signup = _bool("ALLOW_SIGNUP", False)
        self.base_url = os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")
        self.secure_cookies = _bool("SECURE_COOKIES", self.base_url.startswith("https"))

        # Job sources
        self.adzuna_app_id = os.getenv("ADZUNA_APP_ID", "")
        self.adzuna_app_key = os.getenv("ADZUNA_APP_KEY", "")
        self.adzuna_country = os.getenv("ADZUNA_COUNTRY", "us")
        self.usajobs_api_key = os.getenv("USAJOBS_API_KEY", "")
        self.usajobs_email = os.getenv("USAJOBS_EMAIL", "")
        self.demo_mode = _bool("DEMO_MODE", False)

        # Notifications
        self.smtp_host = os.getenv("SMTP_HOST", "")
        self.smtp_port = int(os.getenv("SMTP_PORT", "587"))
        self.smtp_user = os.getenv("SMTP_USER", "")
        self.smtp_password = os.getenv("SMTP_PASSWORD", "")
        self.smtp_from = os.getenv("SMTP_FROM", self.smtp_user)
        self.smtp_tls = _bool("SMTP_TLS", True)
        self.ntfy_server = os.getenv("NTFY_SERVER", "https://ntfy.sh").rstrip("/")

        # Scheduler
        self.scheduler_enabled = _bool("SCHEDULER_ENABLED", True)
        self.check_interval_minutes = int(os.getenv("CHECK_INTERVAL_MINUTES", "60"))

    def _persistent_secret(self) -> str:
        path = self.data_dir / ".secret_key"
        if path.exists():
            return path.read_text().strip()
        key = secrets.token_urlsafe(48)
        path.write_text(key)
        try:
            path.chmod(0o600)
        except OSError:
            pass
        return key


settings = Settings()

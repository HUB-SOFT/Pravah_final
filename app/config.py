"""Application configuration, read from the environment with sane defaults."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
WEB_DIR = BASE_DIR / "web"
UPLOAD_DIR = DATA_DIR / "uploads"
DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def _load_dotenv(path: Path) -> None:
    """Load KEY=VALUE pairs from a .env file into os.environ.

    Existing environment variables always win, so a value exported by the
    shell (or the platform) is never clobbered by the file. Called before the
    Settings class body runs so that ``os.getenv`` below sees the file values.
    """
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv(BASE_DIR / ".env")


def _flag(name: str, default: str = "0") -> bool:
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes", "on")


def _normalise_db_url(url: str) -> str:
    """Accept the URL shapes that hosts hand out.

    Render and Heroku still emit ``postgres://``; SQLAlchemy 2 wants
    ``postgresql://``. Some providers need ``?sslmode=require`` appended.
    """
    url = (url or "").strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://") and "sslmode=" not in url:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}sslmode=require"
    return url


class Settings:
    APP_NAME = "Pravah"
    APP_TAGLINE = "Social media operations, end to end"
    VERSION = "2.0.0"

    # --- security ---------------------------------------------------------
    SECRET_KEY: str = os.getenv("PRAVAH_SECRET_KEY", "pravah-dev-secret-do-not-use-in-prod")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_TTL_MIN: int = int(os.getenv("PRAVAH_TOKEN_TTL_MIN", "720"))

    # --- authentication policy -------------------------------------------
    OTP_TTL_MIN: int = 10
    MAX_FAILED_ATTEMPTS: int = 5
    LOCKOUT_MINUTES: int = 15
    OTP_DEV_MODE: bool = _flag("PRAVAH_OTP_DEV_MODE", "1")
    # Load the sample workspace (posts, sandbox accounts, metrics). Off by
    # default: a real workspace starts empty and fills with real data.
    SEED_DEMO: bool = _flag("PRAVAH_SEED_DEMO", "0")

    # --- persistence ------------------------------------------------------
    DATABASE_URL: str = _normalise_db_url(
        os.getenv("PRAVAH_DATABASE_URL", f"sqlite:///{DATA_DIR / 'pravah.db'}")
    )

    # --- server -----------------------------------------------------------
    HOST: str = os.getenv("PRAVAH_HOST", "127.0.0.1")
    PORT: int = int(os.getenv("PRAVAH_PORT", "8000"))
    # Public origin of this app. OAuth redirects are built from it, so it must
    # match exactly what is registered with each provider. Set it to your
    # tunnel/domain when demonstrating (e.g. https://abcd.ngrok-free.app).
    PUBLIC_BASE_URL: str = os.getenv(
        "PRAVAH_PUBLIC_BASE_URL", f"http://{HOST}:{PORT}"
    ).rstrip("/")

    # --- publisher --------------------------------------------------------
    # The publisher runs inside the web process. Serverless platforms cannot
    # host a long-lived loop, so they set this to 0 and drive publishing from a
    # cron instead (see /api/cron/publish-due).
    SCHEDULER_ENABLED: bool = _flag("PRAVAH_SCHEDULER_ENABLED", "1")
    # Shared secret for the cron endpoint. Empty disables the endpoint.
    CRON_TOKEN: str = os.getenv("PRAVAH_CRON_TOKEN", "")
    # True when running as a serverless function (Vercel, AWS Lambda, ...).
    SERVERLESS: bool = bool(os.getenv("VERCEL") or os.getenv("AWS_LAMBDA_FUNCTION_NAME"))
    SCHEDULER_TICK_SECONDS: float = float(os.getenv("PRAVAH_SCHEDULER_TICK", "2"))
    MAX_PUBLISH_RETRIES: int = int(os.getenv("PRAVAH_MAX_RETRIES", "3"))
    HTTP_TIMEOUT_SECONDS: float = float(os.getenv("PRAVAH_HTTP_TIMEOUT", "20"))

    # --- platform credentials --------------------------------------------
    # Optional fallback; the app stores these itself when you set a platform up
    # on the Accounts page.
    LINKEDIN_CLIENT_ID: str = os.getenv("LINKEDIN_CLIENT_ID", "")
    LINKEDIN_CLIENT_SECRET: str = os.getenv("LINKEDIN_CLIENT_SECRET", "")
    # "auto" asks for the current month and steps back until LinkedIn accepts it.
    LINKEDIN_VERSION: str = os.getenv("LINKEDIN_API_VERSION", "auto")

    # Roles recognised by the system (one role per user).
    ROLES = {
        "admin": "Administrator",
        "manager": "Content Manager",
        "creator": "Content Creator",
        "analyst": "Analyst",
    }

    PLATFORMS = ["LinkedIn", "Telegram"]

    PLATFORM_LIMITS = {
        "Telegram": 4096,
        "LinkedIn": 3000,
    }

    # Platforms that can genuinely publish through this build.
    LIVE_PLATFORMS = ["LinkedIn", "Telegram"]

    def provider_configured(self, platform: str) -> bool:
        """True when .env holds the app-level credentials for a platform."""
        if platform.lower() == "linkedin":
            return bool(self.LINKEDIN_CLIENT_ID and self.LINKEDIN_CLIENT_SECRET)
        return False


settings = Settings()

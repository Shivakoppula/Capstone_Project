import os

from dotenv import load_dotenv

load_dotenv()

MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
MYSQL_PORT = os.getenv("MYSQL_PORT", "3306")
MYSQL_DB = os.getenv("MYSQL_DB", "netpulse_db")
MYSQL_USER = os.getenv("MYSQL_USER", "netpulse_user")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "change_me")

DEFAULT_MYSQL_URL = (
    f"mysql+pymysql://{MYSQL_USER}:{MYSQL_PASSWORD}@{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DB}"
)


def database_url_kind(url: str) -> str:
    scheme = url.partition("://")[0].lower()
    if scheme in {"mongodb", "mongodb+srv"}:
        return "mongodb"
    if scheme in {"mysql", "mysql+pymysql"}:
        return "mysql"
    if scheme in {"sqlite", "sqlite+pysqlite"}:
        return "sqlite"
    raise ValueError(
        "Unsupported DATABASE_URL scheme; use mongodb://, mongodb+srv://, "
        "mysql://, or mysql+pymysql://"
    )


def get_repository_mode() -> str:
    mode = os.getenv("NETPULSE_REPOSITORY", "").lower()
    if mode and mode not in {"auto", "memory", "mysql", "mongodb", "mongo"}:
        raise ValueError("Unsupported NETPULSE_REPOSITORY")
    url = os.getenv("DATABASE_URL")
    if mode == "memory":
        return mode
    kind = database_url_kind(url) if url else None
    if mode in {"mongodb", "mongo"}:
        if kind and kind != "mongodb":
            raise ValueError("DATABASE_URL must be a MongoDB URL for the MongoDB repository")
        return "mongodb"
    if mode == "mysql":
        if kind and kind not in {"mysql", "sqlite"}:
            raise ValueError("DATABASE_URL must be a SQL URL for the MySQL repository")
        return "mysql"
    if kind == "sqlite":
        raise ValueError("SQLite URLs require NETPULSE_REPOSITORY=mysql for testing")
    return kind or "memory"


url = os.getenv("DATABASE_URL")
url_kind = database_url_kind(url) if url else None
DATABASE_URL = url if url and url_kind in {"mysql", "sqlite"} else DEFAULT_MYSQL_URL
if DATABASE_URL.startswith("mysql://"):
    DATABASE_URL = DATABASE_URL.replace("mysql://", "mysql+pymysql://", 1)

MONGODB_URI = (
    url if url and url_kind == "mongodb"
    else os.getenv("MONGODB_URI", "mongodb://localhost:27017")
)
MONGODB_DB_NAME = os.getenv("MONGODB_DB_NAME")
DEVICES_COLLECTION = os.getenv("DEVICES_COLLECTION", "devices")
ALERTS_COLLECTION = os.getenv("ALERTS_COLLECTION", "alerts")

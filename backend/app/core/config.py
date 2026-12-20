import os
import re
from functools import lru_cache

from sqlalchemy import URL, make_url


def database_url() -> URL:
    if "DATABASE_URL" in os.environ:
        url = make_url(os.environ["DATABASE_URL"])
    else:
        url = URL.create("postgresql+psycopg", username=os.environ["DB_USER"],
                         password=os.environ["DB_PASSWORD"], host=os.environ["DB_HOST"],
                         database=os.environ["DB_NAME"])
    if url.drivername != "postgresql+psycopg":
        raise ValueError("DATABASE_URL must use postgresql+psycopg")
    return url


@lru_cache
def signing_key() -> str:
    key = os.environ["JWT_SECRET"]
    if len(key.encode()) < 32:
        raise ValueError("JWT_SECRET must contain at least 32 bytes")
    return key


def gemini_settings() -> tuple[str, str]:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    if not model or len(model) > 120:
        raise ValueError("GEMINI_MODEL must be a non-empty model identifier")
    return key, model


def vulnarena_settings() -> dict[str, str]:
    api_url = os.getenv("VULNARENA_API_URL", "http://gateway:8080/integration/v1").strip().rstrip("/")
    target_origin = os.getenv("VULNARENA_TARGET_ORIGIN", "http://vulnarena.localhost:8765").strip().rstrip("/")
    api_token = os.getenv("VULNARENA_API_TOKEN", "").strip()
    reset_token = os.getenv("VULNARENA_RESET_TOKEN", "").strip()
    if not re.fullmatch(r"http://gateway:8080/integration/v1", api_url):
        raise ValueError("VULNARENA_API_URL must use the private gateway service and /integration/v1 path")
    if target_origin != "http://vulnarena.localhost:8765":
        raise ValueError("VULNARENA_TARGET_ORIGIN must be the isolated VulnArena loopback origin")
    return {"api_url": api_url, "target_origin": target_origin, "api_token": api_token, "reset_token": reset_token}


def zap_settings() -> dict[str, str]:
    api_url = os.getenv("ZAP_API_URL", "http://zap:8080").strip().rstrip("/")
    api_key = os.getenv("ZAP_API_KEY", "").strip()
    if api_url != "http://zap:8080":
        raise ValueError("ZAP_API_URL must use the private ZAP service on the training network")
    return {"api_url": api_url, "api_key": api_key}

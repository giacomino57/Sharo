import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    database_url: str
    secret_key: str
    environment: str 


def load_settings() -> Settings:
    database_url = os.getenv(
        "SHAROBOOKS_DATABASE_URL",
        f"sqlite:///{PROJECT_ROOT / 'sharobooks.db'}",
    )
    environment = os.getenv("SHAROBOOKS_ENVIRONMENT", "development").lower()
    secret_key = os.getenv(
        "SHAROBOOKS_SECRET_KEY",
        "local-development-only-not-for-production",
    )
    if environment == "production" and secret_key in {
        "",
        "change-me-in-production",
        "local-development-only-not-for-production",
    }:
        raise RuntimeError("Impostare SHAROBOOKS_SECRET_KEY prima dell'avvio in produzione.")
    return Settings(
        database_url=database_url,
        secret_key=secret_key,
        environment=environment,
    )


settings = load_settings()

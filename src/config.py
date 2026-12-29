
import logging
import os
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


APP_NAME = os.getenv("APP_NAME", "Lead Management System")
APP_VERSION = os.getenv("APP_VERSION", "0.1.0")

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

if not isinstance(getattr(logging, LOG_LEVEL, None), int):
    raise ValueError(
        f"Invalid LOG_LEVEL: {LOG_LEVEL}. "
        "Available levels: DEBUG, INFO, WARNING, ERROR, CRITICAL."
    )


DATABASE_PATH = Path(os.getenv("LEAD_DATABASE_PATH", str(BASE_DIR / "data" / "leads.db"))).resolve()
DATABASE_URL = f"sqlite:///{DATABASE_PATH.as_posix()}"

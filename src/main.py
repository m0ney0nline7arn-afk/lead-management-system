import logging

from fastapi import FastAPI

from src.config import APP_NAME, APP_VERSION
from src.logging_config import setup_logging

setup_logging()
logger = logging.getLogger(__name__)

app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


logger.info("Application initialized")
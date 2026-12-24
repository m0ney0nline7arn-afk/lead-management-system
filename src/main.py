import logging

from fastapi import FastAPI

from src.config import APP_NAME, APP_VERSION
from src.logging_config import setup_logging

from contextlib import asynccontextmanager

from src.config import BASE_DIR
from src.database import init_db

setup_logging()
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    (BASE_DIR / "data").mkdir(exist_ok=True)
    init_db()
    yield

app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    lifespan=lifespan,
)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


logger.info("Application initialized")
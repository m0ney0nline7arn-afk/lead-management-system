
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.config import APP_NAME, APP_VERSION, BASE_DIR
from src.database import init_db
from src.logging_config import setup_logging
from src.routes import router


setup_logging()

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    (BASE_DIR / "data").mkdir(parents=True, exist_ok=True)

    init_db()

    logger.info("Application started successfully")

    yield

    logger.info("Application shutdown")


app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    lifespan=lifespan,
)

app.include_router(router)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}

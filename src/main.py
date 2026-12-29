
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from src.config import APP_NAME, APP_VERSION, BASE_DIR
from src.database import init_db
from src.logging_config import setup_logging
from src.routes import router
from src.workspace_routes import router as workspace_router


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
app.include_router(workspace_router)
app.mount("/assets", StaticFiles(directory=BASE_DIR / "web"), name="assets")


@app.get("/", include_in_schema=False)
def workspace_page():
    return FileResponse(BASE_DIR / "web" / "index.html")


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}

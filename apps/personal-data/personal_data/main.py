from contextlib import asynccontextmanager

from fastapi import FastAPI

from personal_data import db
from personal_data.config import Settings, get_settings
from personal_data.ingest.router import router as ingest_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        with db.connect(settings.database_url) as conn:
            db.migrate(conn)
        yield

    app = FastAPI(title="personal-data", lifespan=lifespan)
    app.state.settings = settings
    app.include_router(ingest_router)

    @app.get("/health")
    def health():
        with db.connect(settings.database_url) as conn:
            conn.execute("SELECT 1")
        return {"status": "ok"}

    return app

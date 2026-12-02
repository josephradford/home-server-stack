import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response

from personal_data import db, metrics, retention
from personal_data.config import Settings, get_settings
from personal_data.ingest.router import router as ingest_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        with db.connect(settings.database_url) as conn:
            db.migrate(conn)
        task = asyncio.create_task(retention.run_forever(settings))
        yield
        task.cancel()

    app = FastAPI(title="personal-data", lifespan=lifespan)
    app.state.settings = settings
    app.include_router(ingest_router)

    @app.get("/health")
    def health():
        with db.connect(settings.database_url) as conn:
            conn.execute("SELECT 1")
        return {"status": "ok"}

    @app.get("/metrics")
    def prometheus_metrics():
        # Not routed through Traefik; Prometheus scrapes it on the Docker network.
        return Response(metrics.render(settings), media_type="text/plain; version=0.0.4")

    return app

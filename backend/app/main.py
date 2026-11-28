import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import homelab, epic, analytics, artwork, auth, collections, gaming, library, media_progress, providers, read, system, watch
from app.core.config import get_settings
from app.core.database import Base, engine
from app.jobs.sync_scheduler import sync_scheduler_loop
from app.services.homelab_service import homelab_loop
import app.models  # noqa: F401


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.storage_path  # ensure storage directories exist
    Base.metadata.create_all(bind=engine)

    stop_event = asyncio.Event()
    scheduler_task = asyncio.create_task(sync_scheduler_loop(stop_event))
    homelab_task = asyncio.create_task(homelab_loop(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        scheduler_task.cancel()
        homelab_task.cancel()
        try:
            await homelab_task
        except asyncio.CancelledError:
            pass
        try:
            await scheduler_task
        except asyncio.CancelledError:
            pass


settings = get_settings()
app = FastAPI(
    title="Nexus API",
    description="Self-Hosted Personal Entertainment Operating System",
    version="0.1.0",
    lifespan=lifespan,
)

cors_origins = list(
    dict.fromkeys(
        [
            *settings.cors_origins_list,
            "capacitor://localhost",
            "ionic://localhost",
            "http://localhost",
            "https://localhost",
        ]
    )
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_origin_regex=r"^https://.*\.ts\.net$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_PREFIX = "/api/v1"
app.include_router(homelab.router, prefix=API_PREFIX)
app.include_router(epic.router, prefix=API_PREFIX)
app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(library.router, prefix=API_PREFIX)
app.include_router(gaming.router, prefix=API_PREFIX)
app.include_router(media_progress.router, prefix=API_PREFIX)
app.include_router(artwork.router, prefix=API_PREFIX)
app.include_router(collections.router, prefix=API_PREFIX)
app.include_router(providers.router, prefix=API_PREFIX)
app.include_router(analytics.router, prefix=API_PREFIX)
app.include_router(system.router, prefix=API_PREFIX)
app.include_router(watch.router, prefix=API_PREFIX)
app.include_router(read.router, prefix=API_PREFIX)


@app.get("/health")
def health():
    return {"status": "ok", "service": "nexus-backend", "version": "0.1.0"}

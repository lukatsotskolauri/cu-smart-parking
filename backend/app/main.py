import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    adversarial,
    auth,
    bookings,
    csp,
    dev,
    health,
    live,
    notifications,
    rules,
    search,
    spots,
    zones,
)
from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.services.jobs import job_loop


@asynccontextmanager
async def _run_jobs(_: FastAPI) -> AsyncIterator[None]:
    task = asyncio.create_task(job_loop())
    yield
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


def create_app(*, run_jobs: bool = True) -> FastAPI:
    """Tests pass ``run_jobs=False``: the job loop works on the development database."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        lifespan=_run_jobs if run_jobs else None,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    install_error_handlers(app)
    for module in (
        health,
        auth,
        zones,
        spots,
        search,
        bookings,
        notifications,
        rules,
        csp,
        adversarial,
    ):
        app.include_router(module.router, prefix="/api")
    app.include_router(live.router)
    if settings.is_dev:
        app.include_router(auth.dev_router, prefix="/api")
        app.include_router(dev.router, prefix="/api")
    return app


app = create_app()

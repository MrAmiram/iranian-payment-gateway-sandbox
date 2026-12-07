"""IPGS (Iranian Payment Gateway Sandbox) FastAPI Application.

Standalone Iranian redirect-and-verify payment simulator.
Independent from merchant applications and their databases.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from ipgs.config import settings
from ipgs.db import engine, init_db
from ipgs.routes.checkout import router as checkout_router
from ipgs.routes.gateway import router as gateway_router
from ipgs.routes.merchants import router as merchants_router
from ipgs.routes.scenarios import router as scenarios_router
from ipgs.views import templates

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ipgs")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: ensure SQLite database tables are created
    logger.info("Initializing IPGS independent persistent database...")
    await init_db()
    logger.info("IPGS payment gateway simulator ready; checkout base URL: %s", settings.base_url)
    try:
        yield
    finally:
        await engine.dispose()
        logger.info("IPGS payment gateway simulator shutting down.")


app = FastAPI(
    title=settings.app_name,
    version="2.0.0",
    description="Local Iranian-style redirect-and-verify sandbox. No real money or bank connection.",
    lifespan=lifespan,
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(checkout_router)
app.include_router(gateway_router)
app.include_router(scenarios_router)
app.include_router(merchants_router)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")


@app.middleware("http")
async def response_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Cache-Control"] = "no-store"
    if request.url.path not in {"/docs", "/redoc"}:
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self'; script-src 'self'; font-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action http: https:"
        )
    return response


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def home():
    return HTMLResponse(templates.get_template("dashboard.html").render(base_url=settings.base_url))


@app.get("/demo/callback", response_class=HTMLResponse, include_in_schema=False)
async def demo_callback():
    return HTMLResponse(templates.get_template("callback.html").render())


@app.get("/health")
async def health_check():
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception:
        from fastapi.responses import JSONResponse

        return JSONResponse({"status": "unhealthy", "mode": "test"}, status_code=503)
    return {
        "status": "healthy",
        "service": "Iranian Payment Gateway Sandbox",
        "mode": "test",
        "database": "sqlite",
    }

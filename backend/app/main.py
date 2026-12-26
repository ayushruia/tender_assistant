"""FastAPI application entry point."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .api import ai, chat, company, insights, system, tenders
from .config import settings
from .db import SessionLocal, init_db
from .seed import seed_if_empty
from .services.llm import llm
from .version import APP_VERSION


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        seed_if_empty(db)
        llm.load_from_db(db)
    finally:
        db.close()
    yield


app = FastAPI(title="TenderDesk", version=APP_VERSION, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in (system.router, company.router, tenders.router, chat.router, insights.router, ai.router):
    app.include_router(router)

# Serve the built React app when it exists (production / single-server mode).
if settings.frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(settings.frontend_dist), html=True), name="frontend")

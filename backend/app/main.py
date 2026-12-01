"""Smart AI Voice Assistant — FastAPI backend."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import get_settings
from .db import Base, SessionLocal, engine
from .models import BusinessProfile, KnowledgeItem  # noqa: F401 (table registration)
from .routers import appointments, chat, dashboard, knowledge, voice, whatsapp
from .services.seed import seed_demo

settings = get_settings()

app = FastAPI(title=settings.app_name, version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(voice.router, tags=["voice"])
app.include_router(whatsapp.router, tags=["whatsapp"])
app.include_router(appointments.router, tags=["appointments"])
app.include_router(knowledge.router, tags=["knowledge"])
app.include_router(dashboard.router, tags=["dashboard"])
app.include_router(chat.router, prefix="/chat", tags=["chat"])

# Public customer-facing chat page: what a business would link or embed.
_static_dir = Path(__file__).resolve().parent / "static"
app.mount("/demo", StaticFiles(directory=str(_static_dir), html=True), name="demo")


@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_demo(db)


@app.get("/healthz")
def healthz():
    return {
        "ok": True,
        "integrations": {
            "openai": settings.openai_configured,
            "twilio": settings.twilio_configured,
            "whatsapp": settings.whatsapp_configured,
            "google_calendar": settings.calendar_configured,
        },
    }

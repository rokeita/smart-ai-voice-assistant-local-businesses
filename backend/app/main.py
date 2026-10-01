"""Smart AI Voice Assistant — FastAPI backend."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .db import Base, engine
from .models import BusinessProfile, KnowledgeItem  # noqa: F401 (table registration)
from .routers import (appointments, dashboard, knowledge, onboarding, voice,
                      whatsapp)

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
app.include_router(onboarding.router, tags=["onboarding"])
app.include_router(dashboard.router, tags=["dashboard"])


@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)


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

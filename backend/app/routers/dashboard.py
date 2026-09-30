"""Dashboard APIs: stats, recent calls, business profile."""
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import Appointment, BusinessProfile, CallLog, Customer, KnowledgeItem

router = APIRouter()
settings = get_settings()


class ProfileIn(BaseModel):
    name: str = ""
    phone: str = ""
    hours: str = ""
    greeting: str = ""
    language: str = "en"


@router.get("/dashboard/stats")
def stats(db: Session = Depends(get_db)):
    today = datetime.utcnow().date()
    return {
        "total_calls": db.query(func.count(CallLog.id)).scalar(),
        "voice_calls": db.query(func.count(CallLog.id)).filter(
            CallLog.channel == "voice").scalar(),
        "whatsapp_chats": db.query(func.count(CallLog.id)).filter(
            CallLog.channel == "whatsapp").scalar(),
        "upcoming_appointments": db.query(func.count(Appointment.id)).filter(
            Appointment.status == "booked",
            Appointment.starts_at >= datetime.utcnow()).scalar(),
        "appointments_today": db.query(func.count(Appointment.id)).filter(
            Appointment.status == "booked",
            func.date(Appointment.starts_at) == today).scalar(),
        "customers": db.query(func.count(Customer.id)).scalar(),
        "knowledge_items": db.query(func.count(KnowledgeItem.id)).scalar(),
        "integrations": {
            "openai": settings.openai_configured,
            "twilio": settings.twilio_configured,
            "whatsapp": settings.whatsapp_configured,
            "google_calendar": settings.calendar_configured,
        },
    }


@router.get("/dashboard/recent-calls")
def recent_calls(db: Session = Depends(get_db), limit: int = 20):
    calls = (db.query(CallLog).order_by(CallLog.created_at.desc())
             .limit(min(limit, 100)).all())
    return [{"id": c.id, "channel": c.channel, "caller": c.caller,
             "summary": c.summary, "duration_seconds": c.duration_seconds,
             "created_at": c.created_at.isoformat()} for c in calls]


@router.get("/dashboard/profile")
def get_profile(db: Session = Depends(get_db)):
    profile = db.query(BusinessProfile).first()
    if not profile:
        return {"name": settings.business_name, "phone": settings.business_phone,
                "hours": settings.business_hours,
                "greeting": "Hello! Thanks for calling. How can I help you today?",
                "language": settings.default_language}
    return {"name": profile.name, "phone": profile.phone, "hours": profile.hours,
            "greeting": profile.greeting, "language": profile.language}


@router.put("/dashboard/profile")
def update_profile(data: ProfileIn, db: Session = Depends(get_db)):
    profile = db.query(BusinessProfile).first()
    if not profile:
        profile = BusinessProfile()
        db.add(profile)
    for field, value in data.model_dump().items():
        if value:
            setattr(profile, field, value)
    db.commit()
    return {"ok": True}

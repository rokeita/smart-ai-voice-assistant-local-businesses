"""Web chat channel: the same brain, exposed as an embeddable front-desk widget.

Customers chat with the receptionist on the business's website; the agent
answers from the knowledge base and can complete a booking itself. Completed
conversations land in the same call log as voice and WhatsApp traffic.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Appointment, BusinessProfile, CallLog, Customer, KnowledgeItem
from ..services.brain import Brain
from ..services.profiles import get_or_create_profile

router = APIRouter()
brain = Brain()

SESSIONS: dict[str, dict] = {}  # session_id -> {"history": [...], "transcript": [...]}

# Models are told to emit the marker as the final line, but tolerate it
# inline: take the LAST BOOK| marker anywhere in the reply.
BOOKING_RE = re.compile(r"BOOK\|([^|\n]*)\|([^|\n]*)\|([^|\n]*)\|([^|\n]+)")
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
DEFAULT_APPOINTMENT_MINUTES = 60


class ChatMessage(BaseModel):
    session_id: str = Field(..., min_length=6, max_length=64)
    message: str = Field(..., min_length=1, max_length=2000)


class ChatReply(BaseModel):
    reply: str
    booked: bool = False


class ChatEnd(BaseModel):
    session_id: str = Field(..., min_length=6, max_length=64)


def _parse_when(text: str) -> datetime | None:
    """Parse loose customer phrasing ("tomorrow 3pm", "friday 10:30am") to a time.

    Returns a naive local datetime, or None when no time can be extracted.
    """
    text = (text or "").strip().lower()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        pass
    now = datetime.now()
    days_ahead = 0
    if "tomorrow" in text:
        days_ahead = 1
    else:
        for index, day in enumerate(WEEKDAYS):
            if day in text:
                days_ahead = (index - now.weekday()) % 7 or 7
                break
    match = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)\b", text)
    hour = minute = None
    if match:
        hour, minute = int(match.group(1)), int(match.group(2) or 0)
        marker = match.group(3)
        if marker and "p" in marker and hour != 12:
            hour += 12
        if marker and "a" in marker and hour == 12:
            hour = 0
    else:
        match = re.search(r"\b(\d{1,2}):(\d{2})\b", text)
        if not match:
            return None
        hour, minute = int(match.group(1)), int(match.group(2))
    if hour > 23 or minute > 59:
        return None
    return (now + timedelta(days=days_ahead)).replace(
        hour=hour, minute=minute, second=0, microsecond=0)


def _slot_free(db: Session, when: datetime,
               minutes: int = DEFAULT_APPOINTMENT_MINUTES) -> bool:
    end = when + timedelta(minutes=minutes)
    clash = db.query(Appointment).filter(
        Appointment.status == "booked",
        Appointment.starts_at < end,
        Appointment.ends_at > when,
    ).first()
    return clash is None


@router.post("", response_model=ChatReply)
def chat(message: ChatMessage, db: Session = Depends(get_db)):
    """One turn of the public chat widget."""
    profile = get_or_create_profile(db)
    knowledge = db.query(KnowledgeItem).all()
    session = SESSIONS.setdefault(message.session_id, {"history": [], "transcript": []})

    try:
        answer = brain.reply(profile, knowledge, session["history"], message.message,
                             booking_directive=True)
    except Exception:  # a model outage must never break the front desk
        logging.exception("chat brain call failed")
        answer = ("Thanks for your message! Our assistant is momentarily offline. "
                  "Could I take your name and number so we can call you right back?")

    booked = False
    markers = list(BOOKING_RE.finditer(answer))
    marker = markers[-1] if markers else None
    if marker:
        answer = (answer[:marker.start()] + answer[marker.end():]).strip()
        answer = re.sub(r"\s+([!.?])\s*$", r"\1", answer)  # tidy a dangling pause
        when = _parse_when(marker.group(4))
        if when is None:
            answer += (" One thing: what exact date and time should I put "
                       "this down for?")
        elif not _slot_free(db, when):
            answer = (f"That time is already taken. Our open hours are "
                      f"{profile.hours}; could we pick another slot?")
        else:
            name = (marker.group(1) or "").strip() or "Web visitor"
            phone = (marker.group(2) or "").strip()
            db.add(Appointment(
                customer_name=name[:200], customer_phone=phone[:40],
                starts_at=when,
                ends_at=when + timedelta(minutes=DEFAULT_APPOINTMENT_MINUTES),
                service=((marker.group(3) or "Unspecified service").strip())[:200]))
            if phone and not db.query(Customer).filter_by(phone=phone).first():
                db.add(Customer(name=name[:200], phone=phone[:40],
                                notes="First seen via web chat"))
            db.commit()
            booked = True
            answer += (f" You're booked for {when.strftime('%a %d %b, %I:%M %p')}. "
                       "See you then!")

    session["history"] += [{"role": "user", "content": message.message},
                           {"role": "assistant", "content": answer}]
    session["transcript"] += [f"Visitor: {message.message}",
                              f"Assistant: {answer}"]
    return ChatReply(reply=answer, booked=booked)


@router.post("/end")
def end_chat(payload: ChatEnd, db: Session = Depends(get_db)):
    """Persist the conversation into the call log when the visitor leaves."""
    session = SESSIONS.pop(payload.session_id, None)
    if session and session["transcript"]:
        transcript = "\n".join(session["transcript"])
        db.add(CallLog(channel="web", direction="inbound", caller="web visitor",
                       transcript=transcript, summary=brain.summarize(transcript)))
        db.commit()
    return {"ok": True}

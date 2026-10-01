"""Twilio voice webhooks: inbound AI receptionist call flow."""
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session
from twilio.twiml.voice_response import Gather, VoiceResponse

from ..config import get_settings
from ..db import get_db
from ..models import BusinessProfile, CallLog, Customer, KnowledgeItem
from ..services.booking_tools import BookingTools
from ..services.brain import Brain

router = APIRouter()
settings = get_settings()
brain = Brain()

SESSIONS: dict[str, dict] = {}  # CallSid -> {"history": [...], "transcript": [...]}


def _profile(db: Session) -> BusinessProfile:
    profile = db.query(BusinessProfile).first()
    if profile is None:
        profile = BusinessProfile(
            name=settings.business_name, phone=settings.business_phone,
            hours=settings.business_hours, language=settings.default_language)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


def _twiml(content: str) -> PlainTextResponse:
    return PlainTextResponse(content=content, media_type="application/xml")


@router.post("/voice/incoming")
def incoming(db: Session = Depends(get_db), From: str = Form(default=""),
             CallSid: str = Form(default="")):
    """First webhook Twilio hits on an inbound call."""
    profile = _profile(db)
    SESSIONS[CallSid] = {"history": [], "transcript": [], "caller": From}
    resp = VoiceResponse()
    gather = Gather(input="speech", action="/voice/respond", method="POST",
                    speech_timeout="auto", language="en-GH")
    gather.say(profile.greeting, voice="Polly.Amy")
    resp.append(gather)
    resp.say("I didn't catch that. Please call back when you're ready.", voice="Polly.Amy")
    return _twiml(str(resp))


@router.post("/voice/respond")
def respond(db: Session = Depends(get_db), SpeechResult: str = Form(default=""),
            CallSid: str = Form(default="")):
    """Loop: caller speaks -> brain replies (and can book) -> gather again."""
    profile = _profile(db)
    knowledge = db.query(KnowledgeItem).all()
    session = SESSIONS.setdefault(CallSid, {"history": [], "transcript": [], "caller": ""})

    user_text = (SpeechResult or "").strip()
    if user_text:
        session["transcript"].append(f"Caller: {user_text}")
    tools = BookingTools(db, caller_phone=session.get("caller", ""))
    answer = brain.reply(profile, knowledge, session["history"],
                         user_text or "(the caller was silent)", tools=tools)
    session["history"] += [{"role": "user", "content": user_text},
                           {"role": "assistant", "content": answer}]
    session["transcript"].append(f"Assistant: {answer}")

    resp = VoiceResponse()
    gather = Gather(input="speech", action="/voice/respond", method="POST",
                    speech_timeout="auto", language="en-GH")
    gather.say(answer, voice="Polly.Amy")
    resp.append(gather)
    resp.say("Thanks for calling. Goodbye!", voice="Polly.Amy")
    resp.hangup()
    return _twiml(str(resp))


@router.post("/voice/status")
async def status(request: Request, db: Session = Depends(get_db)):
    """Call-status callback: persist the call log + summary."""
    form = await request.form()
    call_sid = form.get("CallSid", "")
    session = SESSIONS.pop(call_sid, None)
    if session and session["transcript"]:
        transcript = "\n".join(session["transcript"])
        db.add(CallLog(channel="voice", direction="inbound",
                       caller=session.get("caller", ""),
                       transcript=transcript,
                       summary=brain.summarize(transcript),
                       duration_seconds=int(form.get("CallDuration", 0) or 0)))
        db.commit()
        # Upsert the caller as a customer for the CRM-lite view
        caller = session.get("caller", "")
        if caller and not db.query(Customer).filter_by(phone=caller).first():
            db.add(Customer(phone=caller, notes="First seen via voice call"))
            db.commit()
    return {"ok": True}

"""WhatsApp Cloud API webhook: the same brain, on chat."""
from fastapi import APIRouter, Depends, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import BusinessProfile, CallLog, KnowledgeItem
from ..services.booking_tools import BookingTools
from ..services.brain import Brain
from ..services.whatsapp_client import WhatsAppClient

router = APIRouter()
settings = get_settings()
brain = Brain()
wa = WhatsAppClient()

CHAT_HISTORY: dict[str, list[dict]] = {}  # sender -> message history


def _profile(db: Session) -> BusinessProfile:
    profile = db.query(BusinessProfile).first()
    if profile is None:
        profile = BusinessProfile(name=settings.business_name)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


@router.get("/whatsapp/webhook")
def verify(hub_mode: str = "", hub_verify_token: str = "",
           hub_challenge: str = ""):
    if hub_mode == "subscribe" and hub_verify_token == settings.whatsapp_verify_token:
        return PlainTextResponse(hub_challenge)
    return PlainTextResponse("forbidden", status_code=403)


@router.post("/whatsapp/webhook")
async def incoming(request: Request, db: Session = Depends(get_db)):
    body = await request.json()
    try:
        msg = body["entry"][0]["changes"][0]["value"]["messages"][0]
        sender = msg["from"]
        text = msg.get("text", {}).get("body", "").strip()
    except (KeyError, IndexError, TypeError):
        return {"ok": True}  # statuses, reactions etc. — ignore
    if not text:
        return {"ok": True}

    profile = _profile(db)
    knowledge = db.query(KnowledgeItem).all()
    history = CHAT_HISTORY.setdefault(sender, [])
    tools = BookingTools(db, caller_phone=sender)
    answer = brain.reply(profile, knowledge, history, text, tools=tools)
    history += [{"role": "user", "content": text},
                {"role": "assistant", "content": answer}]
    CHAT_HISTORY[sender] = history[-20:]

    if wa.live:
        wa.send_text(sender, answer)
    db.add(CallLog(channel="whatsapp", direction="inbound", caller=sender,
                   transcript=f"Customer: {text}\nAssistant: {answer}",
                   summary=answer[:300]))
    db.commit()
    return {"ok": True}

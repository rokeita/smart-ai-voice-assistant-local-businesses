"""Five-minute onboarding: turn eight answers into a working receptionist.

A local business should be able to sit with the owner, answer a short list of
questions, and have the assistant ready to take calls. This router owns that
flow: `GET /onboarding/questions` is the script to walk through,
`GET /onboarding/templates` carries sensible starting points per trade, and
`POST /onboarding` writes the profile, the greeting and the knowledge base in
one go.

Re-running it is safe. Existing knowledge answers are left exactly as the
business edited them unless `overwrite` is set, so onboarding can be reopened
later to fill gaps without flattening anyone's work.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import BusinessProfile, KnowledgeItem

router = APIRouter()
settings = get_settings()


# -- what a trade looks like by default ---------------------------------------
#
# The change policy is the part most businesses get wrong when left to guess,
# so every template carries one: a salon can hand its chair back at any time,
# a clinic needs a day's notice because the slot is prepped time nobody can
# refill at short notice.

TEMPLATES: dict[str, dict] = {
    "salon": {
        "label": "Salon / spa",
        "services": ["Haircut", "Wash and style", "Colour", "Manicure"],
        "slot_minutes": 45,
        "policy": {"allow_self_service_cancel": True, "cancel_notice_hours": 0,
                   "allow_self_service_reschedule": True, "reschedule_notice_hours": 0},
        "policy_reason": "A chair that frees up gets refilled, so callers can change plans freely.",
    },
    "barbershop": {
        "label": "Barbershop",
        "services": ["Haircut", "Beard trim", "Haircut and beard"],
        "slot_minutes": 30,
        "policy": {"allow_self_service_cancel": True, "cancel_notice_hours": 0,
                   "allow_self_service_reschedule": True, "reschedule_notice_hours": 0},
        "policy_reason": "Walk-ins cover late cancellations.",
    },
    "clinic": {
        "label": "Clinic / doctor",
        "services": ["Consultation", "Follow-up", "Lab test"],
        "slot_minutes": 30,
        "policy": {"allow_self_service_cancel": True, "cancel_notice_hours": 24,
                   "allow_self_service_reschedule": True, "reschedule_notice_hours": 24},
        "policy_reason": ("A clinic slot is prepped time that cannot be refilled on an "
                          "hour's notice, and a phone number is weak proof of identity "
                          "for anything medical. Inside the window the request goes to "
                          "the front desk."),
    },
    "dentist": {
        "label": "Dental practice",
        "services": ["Check-up", "Cleaning", "Filling", "Extraction"],
        "slot_minutes": 45,
        "policy": {"allow_self_service_cancel": True, "cancel_notice_hours": 24,
                   "allow_self_service_reschedule": True, "reschedule_notice_hours": 24},
        "policy_reason": "Chair time is booked around the appointment, so a day's notice.",
    },
    "repair": {
        "label": "Repair shop / mechanic",
        "services": ["Diagnostic", "Service", "Repair drop-off"],
        "slot_minutes": 60,
        "policy": {"allow_self_service_cancel": True, "cancel_notice_hours": 4,
                   "allow_self_service_reschedule": True, "reschedule_notice_hours": 4},
        "policy_reason": "Parts and a bay get set aside, so a few hours' notice.",
    },
    "restaurant": {
        "label": "Restaurant",
        "services": ["Table reservation", "Private function"],
        "slot_minutes": 90,
        "policy": {"allow_self_service_cancel": True, "cancel_notice_hours": 2,
                   "allow_self_service_reschedule": True, "reschedule_notice_hours": 2},
        "policy_reason": "Covers can be resold with a couple of hours' warning.",
    },
    "other": {
        "label": "Something else",
        "services": ["Appointment"],
        "slot_minutes": 30,
        "policy": {"allow_self_service_cancel": True, "cancel_notice_hours": 2,
                   "allow_self_service_reschedule": True, "reschedule_notice_hours": 2},
        "policy_reason": "A safe middle: two hours' notice either way.",
    },
}

# The script, in the order it should be asked. Roughly five minutes out loud.
QUESTIONS = [
    {"id": "business_name", "ask": "What is the business called?", "required": True,
     "example": "Royal Keita Creative"},
    {"id": "business_type", "ask": "Which of these is closest to what you do?",
     "required": True, "choices": [{"value": k, "label": v["label"]} for k, v in TEMPLATES.items()]},
    {"id": "phone", "ask": "What number should callers be given if they need a human?",
     "required": True, "example": "+233 20 000 0000"},
    {"id": "hours", "ask": "When are you open?", "required": True,
     "example": "Mon-Sat 8am-6pm"},
    {"id": "services", "ask": "What can people book? Correct the suggested list.",
     "required": True, "from_template": "services"},
    {"id": "prices", "ask": "What do those cost? Anything you say here, the assistant "
                            "can quote. Leave it out and it will offer to take a message.",
     "required": False, "example": "Haircut 80 cedis, colour from 250"},
    {"id": "location", "ask": "Where are you, and anything callers always ask about "
                              "getting there?", "required": False,
     "example": "Behind the Melcom in Pedu, parking on the street"},
    {"id": "change_policy", "ask": "Can callers cancel or move a booking themselves, and "
                                   "how much notice do you need?", "required": True,
     "from_template": "policy"},
]

EXTRA_SEEDS = [
    ("What are your opening hours?", "hours", "hours"),
    ("What services do you offer?", "services", "services"),
    ("How much does it cost?", "prices", "pricing"),
    ("Where are you located?", "location", "location"),
]


class ChangePolicy(BaseModel):
    allow_self_service_cancel: bool = True
    allow_self_service_reschedule: bool = True
    cancel_notice_hours: int = Field(default=2, ge=0, le=168)
    reschedule_notice_hours: int = Field(default=2, ge=0, le=168)


class OnboardingIn(BaseModel):
    business_name: str
    business_type: str = "other"
    phone: str = ""
    hours: str = ""
    services: list[str] = []
    prices: str = ""
    location: str = ""
    language: str = "en"
    greeting: str = ""
    change_policy: ChangePolicy | None = None
    extra_faqs: list[dict] = []
    overwrite: bool = False


class OnboardingOut(BaseModel):
    business_name: str
    greeting: str
    knowledge_added: int
    knowledge_kept: int
    change_policy: ChangePolicy
    policy_reason: str
    env_lines: list[str]
    ready_to_take_calls: bool
    still_needed: list[str]
    note: str


@router.get("/onboarding/questions")
def onboarding_questions(business_type: str = "other"):
    """The script to walk the owner through, pre-filled from their trade."""
    template = TEMPLATES.get(business_type, TEMPLATES["other"])
    questions = []
    for question in QUESTIONS:
        item = dict(question)
        source = item.pop("from_template", None)
        if source:
            item["suggested"] = template[source]
        questions.append(item)
    return {"business_type": business_type, "label": template["label"],
            "questions": questions, "policy_reason": template["policy_reason"]}


@router.get("/onboarding/templates")
def onboarding_templates():
    return {"templates": [{"value": key, **value} for key, value in TEMPLATES.items()]}


def _greeting(name: str, hours: str) -> str:
    opening = f"Thank you for calling {name}."
    if hours:
        return (f"{opening} I'm the assistant here, and I can book you in or answer "
                "a question. How can I help?")
    return f"{opening} How can I help you today?"


@router.post("/onboarding", response_model=OnboardingOut)
def complete_onboarding(data: OnboardingIn, db: Session = Depends(get_db)):
    """Write the profile, greeting and starter knowledge base in one call."""
    name = data.business_name.strip()
    if not name:
        raise HTTPException(422, "business_name is required")

    template = TEMPLATES.get(data.business_type, TEMPLATES["other"])
    policy = data.change_policy or ChangePolicy(**template["policy"])
    services = [s.strip() for s in (data.services or template["services"]) if s.strip()]

    profile = db.query(BusinessProfile).first()
    if profile is None:
        profile = BusinessProfile()
        db.add(profile)
    profile.name = name
    profile.phone = data.phone.strip() or profile.phone
    profile.hours = data.hours.strip() or profile.hours
    profile.language = data.language or "en"
    profile.greeting = data.greeting.strip() or _greeting(name, profile.hours)

    answers = {"hours": profile.hours, "services": ", ".join(services),
               "prices": data.prices.strip(), "location": data.location.strip()}
    seeds = [(question, answers[key], category)
             for question, key, category in EXTRA_SEEDS if answers[key]]
    seeds += [(f.get("question", "").strip(), f.get("answer", "").strip(),
               f.get("category", "general"))
              for f in data.extra_faqs if f.get("question") and f.get("answer")]

    existing = {item.question.strip().lower(): item
                for item in db.query(KnowledgeItem).all()}
    added = kept = 0
    for question, answer, category in seeds:
        current = existing.get(question.lower())
        if current is None:
            db.add(KnowledgeItem(question=question, answer=answer, category=category))
            added += 1
        elif data.overwrite:
            current.answer = answer
            added += 1
        else:
            kept += 1
    db.commit()
    db.refresh(profile)

    missing = []
    if not profile.phone:
        missing.append("a phone number for callers who need a human")
    if not profile.hours:
        missing.append("opening hours")
    if not answers["prices"]:
        missing.append("prices (without them the assistant takes a message instead)")
    if not settings.openai_configured:
        missing.append("an OpenAI key, so the assistant can actually talk")
    if not settings.twilio_configured and not settings.whatsapp_configured:
        missing.append("Twilio or WhatsApp credentials, so calls reach it")

    env_lines = [
        f"BUSINESS_NAME={name}",
        f"BUSINESS_PHONE={profile.phone}",
        f"BUSINESS_HOURS={profile.hours}",
        f"APPOINTMENT_SLOT_MINUTES={template['slot_minutes']}",
        f"ALLOW_SELF_SERVICE_CANCEL={str(policy.allow_self_service_cancel).lower()}",
        f"ALLOW_SELF_SERVICE_RESCHEDULE={str(policy.allow_self_service_reschedule).lower()}",
        f"CANCEL_NOTICE_HOURS={policy.cancel_notice_hours}",
        f"RESCHEDULE_NOTICE_HOURS={policy.reschedule_notice_hours}",
    ]

    return OnboardingOut(
        business_name=name,
        greeting=profile.greeting,
        knowledge_added=added,
        knowledge_kept=kept,
        change_policy=policy,
        policy_reason=template["policy_reason"],
        env_lines=env_lines,
        ready_to_take_calls=not missing,
        still_needed=missing,
        note=("The booking and change settings live in the environment for now, so "
              "paste env_lines into .env and restart. Moving them into the business "
              "profile row is Week 3 work, once migrations are in."),
    )

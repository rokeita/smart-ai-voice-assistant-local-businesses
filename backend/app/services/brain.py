"""The conversation brain: LLM replies grounded in the business knowledge base.

MVP retrieval is keyword-based (fast, no dependencies). Upgrade path:
swap `retrieve()` for embeddings + pgvector when the knowledge base grows.

The brain can also call tools (see `booking_tools.BookingTools`), which is how
a caller gets booked mid-conversation instead of being promised a call back.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime

from openai import OpenAI

from ..config import get_settings
from ..models import BusinessProfile, KnowledgeItem

settings = get_settings()
log = logging.getLogger(__name__)

MAX_TOOL_HOPS = 3  # one booking attempt plus a retry after a clash


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9']+", text.lower()))


def retrieve(query: str, items: list[KnowledgeItem], top_k: int = 3) -> list[KnowledgeItem]:
    """Rank knowledge items by token overlap with the query (MVP retrieval)."""
    q = _tokens(query)
    scored = []
    for item in items:
        doc = _tokens(f"{item.question} {item.answer} {item.category}")
        overlap = len(q & doc)
        if overlap:
            scored.append((overlap, item))
    scored.sort(key=lambda s: s[0], reverse=True)
    return [item for _, item in scored[:top_k]]


def build_system_prompt(profile: BusinessProfile, knowledge: list[KnowledgeItem],
                        now: datetime | None = None, can_book: bool = False) -> str:
    kb = "\n".join(f"- Q: {k.question}\n  A: {k.answer}" for k in knowledge)
    booking_rules = (
        "You can book, move and cancel appointments yourself with the "
        "book_appointment, reschedule_appointment and cancel_appointment tools. "
        "For a new booking collect the caller's name, the service, and the day and "
        "time, then call the tool. Do not say anything is confirmed until the tool "
        "returns ok; when it comes back with alternatives, or with several bookings "
        "to choose between, work through them in your own words.\n"
        if can_book else
        "If the caller wants to book, reschedule, or cancel an appointment, confirm "
        "their name, phone number, preferred date and time, and the service.\n"
    )
    if not settings.allow_self_service_cancel or settings.cancel_notice_hours:
        booking_rules += (
            " Changes have limits: never tell a caller a booking is cancelled or "
            "moved unless the tool says it worked. If a tool comes back needing "
            "staff, say the appointment still stands and that you are passing the "
            "request to the team."
        )
    clock = ""
    if now is not None:
        clock = (f"The current local date and time is {now.strftime('%A %d %B %Y, %H:%M')}. "
                 "Use it to resolve words like today, tomorrow and Friday.\n")
    return (
        f"You are the friendly AI receptionist for {profile.name}, a local business. "
        f"Business hours: {profile.hours}. Phone: {profile.phone}.\n"
        f"{clock}"
        "Speak naturally and briefly, like a helpful receptionist on the phone. "
        "Keep replies to 1-3 short sentences. Never invent prices, hours, or services "
        "that are not in the knowledge base below — if you don't know, offer to take "
        "a message with the caller's name and number.\n"
        f"{booking_rules}\n"
        f"KNOWLEDGE BASE:\n{kb or '(empty — take messages for anything you cannot answer)'}"
    )


class Brain:
    """Thin wrapper around the chat model with graceful degradation."""

    def __init__(self):
        self.client = OpenAI(api_key=settings.openai_api_key) if settings.openai_configured else None

    @property
    def live(self) -> bool:
        return self.client is not None

    def reply(self, profile: BusinessProfile, knowledge: list[KnowledgeItem],
              history: list[dict], user_text: str, tools=None) -> str:
        """Return the assistant's reply. Falls back to a safe script without a key.

        `tools` is an optional object exposing `.schemas` and `.execute(name, args)`
        (see `BookingTools`). When present, the model can book mid-conversation.
        """
        relevant = retrieve(user_text, knowledge)
        if not self.live:
            if relevant:
                return relevant[0].answer
            return ("Thanks for reaching out to "
                    f"{profile.name}. I've noted your message and someone "
                    "will get back to you shortly. Could I have your name and number?")
        now = tools.now_local() if tools is not None else None
        messages = [{"role": "system",
                     "content": build_system_prompt(profile, relevant, now=now,
                                                    can_book=tools is not None)}]
        messages += history[-10:]
        messages.append({"role": "user", "content": user_text})
        return self._run(messages, tools)

    def _run(self, messages: list[dict], tools=None) -> str:
        """Chat loop that resolves tool calls before returning text to the caller."""
        for _ in range(MAX_TOOL_HOPS):
            kwargs = {"model": settings.llm_model, "messages": messages,
                      "temperature": 0.4, "max_tokens": 220}
            if tools is not None:
                kwargs["tools"] = tools.schemas
                kwargs["tool_choice"] = "auto"
            message = self.client.chat.completions.create(**kwargs).choices[0].message
            calls = getattr(message, "tool_calls", None)
            if not calls:
                return (message.content or "").strip()
            messages.append(message.model_dump(exclude_none=True))
            for call in calls:
                try:
                    args = json.loads(call.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                try:
                    result = tools.execute(call.function.name, args)
                except Exception as exc:  # never drop the call because a tool broke
                    log.exception("tool %s failed", call.function.name)
                    result = {"ok": False, "reason": "tool_error", "detail": str(exc)}
                messages.append({"role": "tool", "tool_call_id": call.id,
                                 "content": json.dumps(result, default=str)})
        log.warning("tool loop exhausted after %s hops", MAX_TOOL_HOPS)
        return ("Sorry, I'm having trouble finishing that booking. "
                "Let me take your name and number and someone will call you back.")

    def summarize(self, transcript: str) -> str:
        if not self.live or not transcript.strip():
            return transcript[:300]
        resp = self.client.chat.completions.create(
            model=settings.llm_model,
            messages=[{"role": "system",
                       "content": "Summarize this customer call transcript in 2 sentences: "
                                  "what the caller wanted and the outcome."},
                      {"role": "user", "content": transcript}],
            max_tokens=120, temperature=0.3)
        return resp.choices[0].message.content.strip()

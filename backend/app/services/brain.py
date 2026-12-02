"""The conversation brain: LLM replies grounded in the business knowledge base.

MVP retrieval is keyword-based (fast, no dependencies). Upgrade path:
swap `retrieve()` for embeddings + pgvector when the knowledge base grows.
"""
from __future__ import annotations

import logging
import re
import time

from openai import OpenAI

from ..config import get_settings
from ..models import BusinessProfile, KnowledgeItem

settings = get_settings()

AUTO_FALLBACK_MODEL = "openrouter/free"

BOOKING_DIRECTIVE = (
    "If the customer has now given all four of their name, phone number, "
    "the service they want, and a date and time, end your reply with a final "
    "line of exactly: BOOK|name|phone|service|when. Use their own words for "
    "each part. Otherwise never include a BOOK line."
)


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
                        booking_directive: bool = False) -> str:
    kb = "\n".join(f"- Q: {k.question}\n  A: {k.answer}" for k in knowledge)
    prompt = (
        f"You are the friendly AI receptionist for {profile.name}, a local business. "
        f"Business hours: {profile.hours}. Phone: {profile.phone}.\n"
        "Speak naturally and briefly, like a helpful receptionist on the phone. "
        "Keep replies to 1-3 short sentences. Never invent prices, hours, or services "
        "that are not in the knowledge base below — if you don't know, offer to take "
        "a message with the caller's name and number.\n"
        "If the caller wants to book, reschedule, or cancel an appointment, confirm "
        "their name, phone number, preferred date and time, and the service.\n\n"
        f"KNOWLEDGE BASE:\n{kb or '(empty — take messages for anything you cannot answer)'}"
    )
    if booking_directive:
        prompt += "\n\n" + BOOKING_DIRECTIVE
    return prompt

def _content(resp) -> str | None:
    """Pull the assistant text out of whatever shape the gateway returned."""
    if isinstance(resp, str):
        low = resp[:600].lower()
        # A WAF / captcha challenge page is not an assistant reply.
        if "<!doctype" in low or "<html" in low or "aliyun_waf" in low:
            logging.error("brain gateway returned a WAF challenge page "
                          "(%d bytes), not a completion", len(resp))
            return None
        return resp
    try:
        return resp.choices[0].message.content
    except Exception:
        pass
    try:
        return resp["choices"][0]["message"]["content"]
    except Exception:
        return None


class Brain:
    """Thin wrapper around the chat model with graceful degradation."""

    def __init__(self):
        self.client = (OpenAI(api_key=settings.openai_api_key,
                              base_url=settings.openai_base_url or None)
                       if settings.openai_configured else None)

    @property
    def live(self) -> bool:
        return self.client is not None

    def reply(self, profile: BusinessProfile, knowledge: list[KnowledgeItem],
              history: list[dict], user_text: str,
              booking_directive: bool = False) -> str:
        """Return the assistant's reply. Falls back to a safe script without a key."""
        relevant = retrieve(user_text, knowledge)
        if not self.live:
            if relevant:
                return relevant[0].answer
            return ("Thanks for reaching out to "
                    f"{profile.name}. I've noted your message and someone "
                    "will get back to you shortly. Could I have your name and number?")
        messages = [{"role": "system",
                     "content": build_system_prompt(profile, relevant, booking_directive)}]
        messages += history[-10:]
        messages.append({"role": "user", "content": user_text})
        # Free-model gateways are flaky: providers rate-limit, and routers
        # sometimes land on a "thinking" model that spends the whole token
        # budget on reasoning and returns no content. Retry across models.
        models = [settings.llm_model]
        if settings.llm_model != AUTO_FALLBACK_MODEL:
            models.append(AUTO_FALLBACK_MODEL)
        last_error: Exception | None = None
        for attempt in range(3):
            model = models[min(attempt, len(models) - 1)]
            try:
                resp = self.client.chat.completions.create(
                    model=model, messages=messages, temperature=0.4,
                    max_tokens=700)
                content = _content(resp)
                if content and content.strip():
                    return content.strip()
                logging.warning("brain attempt %d: empty completion from %s "
                                "(%s)", attempt + 1, model, str(resp)[:200])
                last_error = RuntimeError(f"empty completion from {model}")
            except Exception as exc:
                logging.warning("brain attempt %d failed on %s: %s",
                                attempt + 1, model, exc)
                last_error = exc
            time.sleep(2 if attempt == 0 else 6)
        raise last_error or RuntimeError("brain retries exhausted")

    def summarize(self, transcript: str) -> str:
        if not self.live or not transcript.strip():
            return transcript[:300]
        resp = self.client.chat.completions.create(
            model=settings.llm_model,
            messages=[{"role": "system",
                       "content": "Summarize this customer call transcript in 2 sentences: "
                                  "what the caller wanted and the outcome."},
                      {"role": "user", "content": transcript}],
            max_tokens=400, temperature=0.3)
        return resp.choices[0].message.content.strip()

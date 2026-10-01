"""LLM tools: let the assistant actually book, not just talk about booking.

The brain is handed one real function, `book_appointment`. Execution reuses the
existing `POST /appointments/book` handler, so clash-checking and Google
Calendar sync stay in exactly one place in the codebase.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Appointment, Customer
from ..routers.appointments import AppointmentIn, book_appointment

settings = get_settings()
UTC = ZoneInfo("UTC")

BOOK_APPOINTMENT_TOOL = {
    "type": "function",
    "function": {
        "name": "book_appointment",
        "description": (
            "Book an appointment for the caller. Call this as soon as you know "
            "their name, the service, and the date and time they want. It returns "
            "either a confirmation or the nearest free slots. Never tell a caller "
            "they are booked before this returns ok."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "customer_name": {
                    "type": "string",
                    "description": "The caller's name, as they gave it.",
                },
                "service": {
                    "type": "string",
                    "description": "What they are booking, e.g. 'haircut', 'consultation'.",
                },
                "starts_at": {
                    "type": "string",
                    "description": (
                        "Requested start in the business's local time, ISO 8601, "
                        "e.g. 2026-10-03T14:30. Resolve 'tomorrow', 'Friday' and "
                        "similar against the current date given in your instructions."
                    ),
                },
                "duration_minutes": {
                    "type": "integer",
                    "description": "Length in minutes. Omit to use the business default.",
                },
                "customer_phone": {
                    "type": "string",
                    "description": "Only if it differs from the number they are contacting you from.",
                },
            },
            "required": ["customer_name", "service", "starts_at"],
        },
    },
}


class BookingTools:
    """Executes the brain's tool calls against the database.

    One instance per conversation turn: it carries the caller's number so the
    assistant never has to ask for a number it already has.
    """

    def __init__(self, db: Session, caller_phone: str = "", now: datetime | None = None):
        self.db = db
        self.caller_phone = (caller_phone or "").strip()
        self.tz = ZoneInfo(settings.business_timezone)
        self._now = now

    @property
    def schemas(self) -> list[dict]:
        return [BOOK_APPOINTMENT_TOOL]

    # -- time helpers ----------------------------------------------------

    def now_local(self) -> datetime:
        return (self._now or datetime.now(self.tz)).astimezone(self.tz)

    def _to_utc(self, local_dt: datetime) -> datetime:
        """Storage is naive UTC, matching the existing models and queries."""
        return local_dt.astimezone(UTC).replace(tzinfo=None)

    def _parse(self, raw: str) -> datetime | None:
        text = (raw or "").strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            return None
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=self.tz)
        return parsed.astimezone(self.tz)

    def _spoken(self, dt: datetime) -> str:
        hour = dt.hour % 12 or 12
        minute = f":{dt.minute:02d}" if dt.minute else ""
        suffix = "am" if dt.hour < 12 else "pm"
        return f"{dt.strftime('%A')} {dt.day} {dt.strftime('%B')} at {hour}{minute} {suffix}"

    # -- availability ----------------------------------------------------

    def _within_hours(self, start: datetime, end: datetime) -> bool:
        opens = start.replace(hour=settings.booking_open_hour, minute=0,
                              second=0, microsecond=0)
        closes = start.replace(hour=settings.booking_close_hour, minute=0,
                               second=0, microsecond=0)
        return start >= opens and end <= closes

    def _is_free(self, start: datetime, end: datetime) -> bool:
        clash = (self.db.query(Appointment)
                 .filter(Appointment.status == "booked",
                         Appointment.starts_at < self._to_utc(end),
                         Appointment.ends_at > self._to_utc(start))
                 .first())
        return clash is None

    def _alternatives(self, around: datetime, minutes: int, limit: int = 3) -> list[str]:
        """Free slots nearest the requested time: that day, or the next two."""
        step = timedelta(minutes=max(15, settings.appointment_slot_minutes))
        now = self.now_local()
        candidates = []
        for day_offset in range(0, 3):
            cursor = (around + timedelta(days=day_offset)).replace(
                hour=settings.booking_open_hour, minute=0, second=0, microsecond=0)
            while cursor.hour < settings.booking_close_hour:
                end = cursor + timedelta(minutes=minutes)
                if (cursor > now and self._within_hours(cursor, end)
                        and self._is_free(cursor, end)):
                    candidates.append(cursor)
                cursor += step
        nearest = sorted(candidates, key=lambda slot: abs(slot - around))[:limit]
        return [self._spoken(slot) for slot in sorted(nearest)]

    # -- customers -------------------------------------------------------

    def _remember_customer(self, name: str, phone: str) -> None:
        if not phone:
            return
        customer = self.db.query(Customer).filter_by(phone=phone).first()
        if customer is None:
            self.db.add(Customer(name=name, phone=phone, notes="Booked via AI assistant"))
        elif not customer.name:
            customer.name = name
        self.db.commit()

    # -- tool entry point ------------------------------------------------

    def execute(self, name: str, args: dict) -> dict:
        if name != "book_appointment":
            return {"ok": False, "reason": "unknown_tool", "tool": name}
        args = args or {}
        return self.book(
            customer_name=args.get("customer_name", ""),
            service=args.get("service", ""),
            starts_at=args.get("starts_at", ""),
            duration_minutes=args.get("duration_minutes"),
            customer_phone=args.get("customer_phone", ""),
        )

    def book(self, customer_name: str = "", service: str = "", starts_at: str = "",
             duration_minutes: int | None = None, customer_phone: str = "") -> dict:
        name = (customer_name or "").strip()
        now = self.now_local()
        if not name:
            return {"ok": False, "reason": "missing_name",
                    "ask": "Ask whose name the booking should be under, then call this again."}

        start = self._parse(starts_at)
        if start is None:
            return {"ok": False, "reason": "unclear_time",
                    "now_local": now.isoformat(timespec="minutes"),
                    "ask": "Ask for the day and time again and send it as ISO 8601 local time."}

        minutes = int(duration_minutes or settings.appointment_slot_minutes)
        minutes = max(5, min(minutes, 480))

        if start <= now:
            return {"ok": False, "reason": "in_the_past",
                    "now_local": now.isoformat(timespec="minutes"),
                    "alternatives": self._alternatives(now, minutes),
                    "ask": "That time has already passed. Offer one of these instead."}

        end = start + timedelta(minutes=minutes)

        if not self._within_hours(start, end):
            return {"ok": False, "reason": "outside_opening_hours",
                    "opening_hours": f"{settings.booking_open_hour}:00-{settings.booking_close_hour}:00",
                    "alternatives": self._alternatives(start, minutes),
                    "ask": "Tell the caller that is outside opening hours and offer these."}

        payload = AppointmentIn(
            customer_name=name,
            customer_phone=(customer_phone or self.caller_phone).strip(),
            starts_at=self._to_utc(start),
            ends_at=self._to_utc(end),
            service=(service or "Appointment").strip(),
        )
        try:
            appointment = book_appointment(payload, self.db)
        except HTTPException as exc:
            if exc.status_code == 409:
                return {"ok": False, "reason": "slot_taken",
                        "requested": self._spoken(start),
                        "alternatives": self._alternatives(start, minutes),
                        "ask": "Tell the caller that slot is taken and offer these alternatives."}
            return {"ok": False, "reason": "rejected", "detail": str(exc.detail)}

        self._remember_customer(name, payload.customer_phone)
        return {
            "ok": True,
            "appointment_id": appointment.id,
            "confirmed_for": self._spoken(start),
            "service": appointment.service,
            "duration_minutes": minutes,
            "say": (f"Confirm to the caller: {name} is booked for "
                    f"{payload.service} on {self._spoken(start)}."),
        }

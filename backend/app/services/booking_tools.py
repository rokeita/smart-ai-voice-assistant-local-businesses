"""LLM tools: let the assistant actually book, not just talk about booking.

The brain gets three real functions: `book_appointment`, `reschedule_appointment`
and `cancel_appointment`. Each one executes through the matching appointments
handler, so clash-checking and Google Calendar sync stay in exactly one place in
the codebase. Bookings are found from the number the caller is contacting us on.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Appointment, Customer
from ..routers.appointments import (AppointmentIn, RescheduleIn, book_appointment,
                                   cancel_appointment, reschedule_appointment)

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


CANCEL_APPOINTMENT_TOOL = {
    "type": "function",
    "function": {
        "name": "cancel_appointment",
        "description": (
            "Cancel the caller's existing appointment. Their open bookings are found "
            "from the number they are contacting you on, so call this with no "
            "appointment_id first. If more than one comes back, ask which they mean "
            "and call again with that appointment_id."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "appointment_id": {
                    "type": "integer",
                    "description": "Only when the caller has picked one from a list you offered.",
                },
            },
        },
    },
}

RESCHEDULE_APPOINTMENT_TOOL = {
    "type": "function",
    "function": {
        "name": "reschedule_appointment",
        "description": (
            "Move the caller's existing appointment to a new time, keeping the same "
            "service and length. Their booking is found from the number they are "
            "contacting you on. Returns a confirmation, or the nearest free slots "
            "when the new time will not work."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "starts_at": {
                    "type": "string",
                    "description": (
                        "New start in the business's local time, ISO 8601, e.g. "
                        "2026-10-05T11:00. Resolve 'Monday', 'tomorrow' and similar "
                        "against the current date given in your instructions."
                    ),
                },
                "duration_minutes": {
                    "type": "integer",
                    "description": "Only to change the length; omit to keep the booked length.",
                },
                "appointment_id": {
                    "type": "integer",
                    "description": "Only when the caller has picked one from a list you offered.",
                },
            },
            "required": ["starts_at"],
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
        return [BOOK_APPOINTMENT_TOOL, RESCHEDULE_APPOINTMENT_TOOL,
                CANCEL_APPOINTMENT_TOOL]

    # -- time helpers ----------------------------------------------------

    def now_local(self) -> datetime:
        return (self._now or datetime.now(self.tz)).astimezone(self.tz)

    def _to_utc(self, local_dt: datetime) -> datetime:
        """Storage is naive UTC, matching the existing models and queries."""
        return local_dt.astimezone(UTC).replace(tzinfo=None)

    def _to_local(self, utc_naive: datetime) -> datetime:
        return utc_naive.replace(tzinfo=UTC).astimezone(self.tz)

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

    # -- finding the caller's booking -------------------------------------

    def _open_for_caller(self, phone: str = "") -> list[Appointment]:
        number = (phone or self.caller_phone).strip()
        if not number:
            return []
        return (self.db.query(Appointment)
                .filter(Appointment.customer_phone == number,
                        Appointment.status == "booked",
                        Appointment.ends_at > self._to_utc(self.now_local()))
                .order_by(Appointment.starts_at)
                .all())

    def _change_policy(self, appointment: Appointment, action: str) -> dict | None:
        """Apply the business's own change policy before touching a booking.

        Every business draws this line differently, so it is configuration,
        not code: a salon can leave self-service on with 0 hours notice and
        let callers cancel freely, while a clinic sets 12 or 24 hours, or
        turns self-service off and lets the front desk decide. When the
        policy blocks the change the booking is left exactly as it is and the
        assistant hands the caller to a human instead of promising anything.
        """
        cancelling = action == "cancel"
        allowed = (settings.allow_self_service_cancel if cancelling
                   else settings.allow_self_service_reschedule)
        hours = max(0, int(settings.cancel_notice_hours if cancelling
                           else settings.reschedule_notice_hours))
        start = self._to_local(appointment.starts_at)
        lead = start - self.now_local()
        verb = "cancelled" if cancelling else "moved"

        reason = None
        if not allowed:
            reason = "staff_only"
        elif hours and lead < timedelta(hours=hours):
            reason = "inside_notice_window"
        if reason is None:
            return None

        return {
            "ok": False,
            "reason": reason,
            "needs_staff": True,
            "unchanged": True,
            "booked_for": self._spoken(start),
            "notice_hours": hours,
            "hours_until": max(0.0, round(lead.total_seconds() / 3600, 1)),
            "business_phone": settings.business_phone,
            "ask": (f"{settings.business_name} does not let this be {verb} on the "
                    f"spot{f' inside {hours} hours of the appointment' if reason == 'inside_notice_window' else ''}. "
                    "Tell the caller the appointment still stands for now, say you are "
                    "passing the request straight to the team, and give them the "
                    "business number if they need it sorted sooner. Never say it is "
                    "done, and do not offer a different time as if the change went "
                    "through."),
        }

    def _resolve(self, appointment_id=None) -> tuple[Appointment | None, dict | None]:
        """Find which booking the caller means, or return what to ask them."""
        if appointment_id:
            appointment = (self.db.query(Appointment)
                           .filter(Appointment.id == int(appointment_id),
                                   Appointment.status == "booked")
                           .first())
            if appointment is None:
                return None, {"ok": False, "reason": "no_booking_found",
                              "ask": "That booking is no longer active. Check the details with the caller."}
            return appointment, None

        open_bookings = self._open_for_caller()
        if not open_bookings:
            return None, {"ok": False, "reason": "no_booking_found",
                          "ask": ("Tell the caller you cannot find a booking on this "
                                  "number and offer to make one or take a message.")}
        if len(open_bookings) > 1:
            return None, {"ok": False, "reason": "multiple_bookings",
                          "bookings": [{"appointment_id": a.id,
                                        "when": self._spoken(self._to_local(a.starts_at)),
                                        "service": a.service}
                                       for a in open_bookings],
                          "ask": "Ask which one they mean, then call again with its appointment_id."}
        return open_bookings[0], None

    # -- tool entry point ------------------------------------------------

    def execute(self, name: str, args: dict) -> dict:
        args = args or {}
        if name == "book_appointment":
            return self.book(
                customer_name=args.get("customer_name", ""),
                service=args.get("service", ""),
                starts_at=args.get("starts_at", ""),
                duration_minutes=args.get("duration_minutes"),
                customer_phone=args.get("customer_phone", ""),
            )
        if name == "reschedule_appointment":
            return self.reschedule(
                starts_at=args.get("starts_at", ""),
                duration_minutes=args.get("duration_minutes"),
                appointment_id=args.get("appointment_id"),
            )
        if name == "cancel_appointment":
            return self.cancel(appointment_id=args.get("appointment_id"))
        return {"ok": False, "reason": "unknown_tool", "tool": name}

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
        if start <= now:
            return {"ok": False, "reason": "in_the_past",
                    "now_local": now.isoformat(timespec="minutes"),
                    "alternatives": self._alternatives(now, int(duration_minutes or settings.appointment_slot_minutes)),
                    "ask": "That time has already passed. Offer one of these instead."}

        minutes = int(duration_minutes or settings.appointment_slot_minutes)
        minutes = max(5, min(minutes, 480))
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

    def reschedule(self, starts_at: str = "", duration_minutes: int | None = None,
                   appointment_id=None) -> dict:
        appointment, problem = self._resolve(appointment_id)
        if problem is not None:
            return problem
        blocked = self._change_policy(appointment, "reschedule")
        if blocked is not None:
            return blocked

        now = self.now_local()
        start = self._parse(starts_at)
        if start is None:
            return {"ok": False, "reason": "unclear_time",
                    "now_local": now.isoformat(timespec="minutes"),
                    "ask": "Ask for the new day and time again as ISO 8601 local time."}

        booked_minutes = int((appointment.ends_at - appointment.starts_at).total_seconds() // 60)
        minutes = int(duration_minutes or booked_minutes or settings.appointment_slot_minutes)
        minutes = max(5, min(minutes, 480))
        was = self._spoken(self._to_local(appointment.starts_at))

        if start <= now:
            return {"ok": False, "reason": "in_the_past", "currently_booked_for": was,
                    "now_local": now.isoformat(timespec="minutes"),
                    "alternatives": self._alternatives(now, minutes),
                    "ask": "That time has already passed. Offer one of these instead."}

        end = start + timedelta(minutes=minutes)
        if not self._within_hours(start, end):
            return {"ok": False, "reason": "outside_opening_hours",
                    "currently_booked_for": was,
                    "opening_hours": f"{settings.booking_open_hour}:00-{settings.booking_close_hour}:00",
                    "alternatives": self._alternatives(start, minutes),
                    "ask": "Tell the caller that is outside opening hours and offer these."}

        try:
            moved = reschedule_appointment(
                appointment.id,
                RescheduleIn(starts_at=self._to_utc(start), ends_at=self._to_utc(end)),
                self.db)
        except HTTPException as exc:
            if exc.status_code == 409:
                return {"ok": False, "reason": "slot_taken",
                        "currently_booked_for": was,
                        "requested": self._spoken(start),
                        "alternatives": self._alternatives(start, minutes),
                        "ask": "Tell the caller that slot is taken and offer these alternatives."}
            return {"ok": False, "reason": "rejected", "detail": str(exc.detail)}

        return {"ok": True, "appointment_id": moved.id, "moved_from": was,
                "confirmed_for": self._spoken(start), "service": moved.service,
                "duration_minutes": minutes,
                "say": (f"Confirm the move out loud: {moved.customer_name} is now booked "
                        f"for {self._spoken(start)} instead of {was}.")}

    def cancel(self, appointment_id=None) -> dict:
        appointment, problem = self._resolve(appointment_id)
        if problem is not None:
            return problem

        blocked = self._change_policy(appointment, "cancel")
        if blocked is not None:
            return blocked

        was = self._spoken(self._to_local(appointment.starts_at))
        service = appointment.service
        try:
            cancel_appointment(appointment.id, self.db)
        except HTTPException as exc:
            return {"ok": False, "reason": "rejected", "detail": str(exc.detail)}

        return {"ok": True, "cancelled": was, "service": service,
                "say": (f"Confirm the {service or 'appointment'} on {was} is cancelled, "
                        "and offer to rebook if they want.")}

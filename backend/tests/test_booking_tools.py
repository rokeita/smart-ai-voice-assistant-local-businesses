"""Booking-tool tests: the paths a real caller will hit."""
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import Base  # noqa: E402
from app.models import Appointment, Customer  # noqa: E402
from app.routers import appointments as appointments_router  # noqa: E402
from app.services import booking_tools as booking_tools_module  # noqa: E402
from app.services.booking_tools import BookingTools  # noqa: E402

ACCRA = ZoneInfo("Africa/Accra")
NOW = datetime(2026, 10, 1, 9, 0, tzinfo=ACCRA)  # a Thursday morning


class _StubCalendar:
    """Keeps Google out of the test; the real sync is covered separately."""

    def create_event(self, **kwargs):
        return "stub-event-id"

    def update_event(self, event_id, starts_at, ends_at, summary=""):
        return event_id

    def delete_event(self, event_id):
        return None


@pytest.fixture
def db(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    monkeypatch.setattr(appointments_router, "calendar", _StubCalendar())
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def tools(db):
    return BookingTools(db, caller_phone="+233200000000", now=NOW)


def test_books_a_future_slot(db, tools):
    result = tools.execute("book_appointment", {
        "customer_name": "Ama Mensah", "service": "haircut",
        "starts_at": "2026-10-02T14:00"})

    assert result["ok"] is True
    assert "Friday" in result["confirmed_for"]
    appointment = db.query(Appointment).one()
    assert appointment.customer_name == "Ama Mensah"
    assert appointment.customer_phone == "+233200000000"
    assert appointment.google_event_id == "stub-event-id"
    assert db.query(Customer).filter_by(phone="+233200000000").one().name == "Ama Mensah"


def test_double_booking_is_refused_and_offers_alternatives(db, tools):
    first = tools.execute("book_appointment", {
        "customer_name": "Ama Mensah", "service": "haircut",
        "starts_at": "2026-10-02T14:00"})

    result = tools.execute("book_appointment", {
        "customer_name": "Kofi Owusu", "service": "haircut",
        "starts_at": "2026-10-02T14:00"})

    assert result["ok"] is False
    assert result["reason"] == "slot_taken"
    assert result["alternatives"]
    assert first["confirmed_for"] not in result["alternatives"]
    assert db.query(Appointment).count() == 1


def test_past_time_is_refused(tools):
    result = tools.execute("book_appointment", {
        "customer_name": "Kofi Owusu", "service": "haircut",
        "starts_at": "2026-09-30T14:00"})

    assert result["ok"] is False
    assert result["reason"] == "in_the_past"


def test_outside_opening_hours_is_refused(tools):
    result = tools.execute("book_appointment", {
        "customer_name": "Kofi Owusu", "service": "haircut",
        "starts_at": "2026-10-02T23:30"})

    assert result["ok"] is False
    assert result["reason"] == "outside_opening_hours"


def test_unparseable_time_asks_again(tools):
    result = tools.execute("book_appointment", {
        "customer_name": "Kofi Owusu", "service": "haircut",
        "starts_at": "sometime Friday afternoon"})

    assert result["ok"] is False
    assert result["reason"] == "unclear_time"


def test_missing_name_is_refused(tools):
    result = tools.execute("book_appointment", {
        "customer_name": "", "service": "haircut",
        "starts_at": "2026-10-02T14:00"})

    assert result["ok"] is False
    assert result["reason"] == "missing_name"


def _book(tools, name="Ama Mensah", starts_at="2026-10-02T14:00", service="haircut",
          phone=None):
    args = {"customer_name": name, "service": service, "starts_at": starts_at}
    if phone is not None:
        args["customer_phone"] = phone
    return tools.execute("book_appointment", args)


def test_reschedule_moves_the_booking_and_keeps_its_event(db, tools):
    booked = _book(tools)

    result = tools.execute("reschedule_appointment", {"starts_at": "2026-10-05T11:00"})

    assert result["ok"] is True
    assert result["moved_from"] == booked["confirmed_for"]
    assert "Monday" in result["confirmed_for"]
    appointment = db.query(Appointment).one()
    assert appointment.status == "booked"
    assert appointment.google_event_id == "stub-event-id"
    assert appointment.starts_at.hour == 11


def test_reschedule_into_a_taken_slot_is_refused(db, tools):
    _book(tools, name="Kofi Owusu", starts_at="2026-10-05T11:00", phone="+233555000111")
    _book(tools)

    result = tools.execute("reschedule_appointment", {"starts_at": "2026-10-05T11:00"})

    assert result["ok"] is False
    assert result["reason"] == "slot_taken"
    assert result["alternatives"]
    assert db.query(Appointment).filter_by(customer_name="Ama Mensah").one().starts_at.hour == 14


def test_cancel_frees_the_slot_for_rebooking(db, tools):
    _book(tools)

    result = tools.execute("cancel_appointment", {})

    assert result["ok"] is True
    assert db.query(Appointment).one().status == "cancelled"
    assert _book(tools, name="Kofi Owusu")["ok"] is True


def test_two_open_bookings_are_disambiguated_before_cancelling(db, tools):
    _book(tools)
    _book(tools, starts_at="2026-10-05T11:00", service="colour")

    asked = tools.execute("cancel_appointment", {})

    assert asked["ok"] is False
    assert asked["reason"] == "multiple_bookings"
    assert len(asked["bookings"]) == 2
    assert {b["service"] for b in asked["bookings"]} == {"haircut", "colour"}

    chosen = asked["bookings"][1]["appointment_id"]
    result = tools.execute("cancel_appointment", {"appointment_id": chosen})

    assert result["ok"] is True
    assert db.query(Appointment).filter_by(status="booked").one().service == "haircut"


def test_cancel_with_nothing_booked_says_so(tools):
    result = tools.execute("cancel_appointment", {})

    assert result["ok"] is False
    assert result["reason"] == "no_booking_found"


def test_reschedule_outside_opening_hours_keeps_the_original(db, tools):
    _book(tools)

    result = tools.execute("reschedule_appointment", {"starts_at": "2026-10-05T22:00"})

    assert result["ok"] is False
    assert result["reason"] == "outside_opening_hours"
    assert db.query(Appointment).one().starts_at.hour == 14


def _policy(monkeypatch, **values):
    """Point the tools at one business's change policy."""
    for field, value in values.items():
        monkeypatch.setattr(booking_tools_module.settings, field, value)


def test_cancelling_inside_the_notice_window_leaves_the_booking_alone(db, tools, monkeypatch):
    _policy(monkeypatch, cancel_notice_hours=48)
    _book(tools)  # Friday 14:00 is 29 hours off, inside a 48-hour notice policy

    result = tools.execute("cancel_appointment", {})

    assert result["ok"] is False
    assert result["reason"] == "inside_notice_window"
    assert result["needs_staff"] is True
    assert result["notice_hours"] == 48
    assert db.query(Appointment).one().status == "booked"


def test_a_salon_can_let_callers_cancel_right_up_to_the_slot(db, tools, monkeypatch):
    _policy(monkeypatch, cancel_notice_hours=0)
    tools.execute("book_appointment", {
        "customer_name": "Ama Mensah", "service": "haircut",
        "starts_at": "2026-10-01T09:30"})  # half an hour away

    result = tools.execute("cancel_appointment", {})

    assert result["ok"] is True
    assert db.query(Appointment).one().status == "cancelled"


def test_self_service_can_be_turned_off_entirely(db, tools, monkeypatch):
    _policy(monkeypatch, allow_self_service_cancel=False,
            allow_self_service_reschedule=False)
    _book(tools)

    cancelled = tools.execute("cancel_appointment", {})
    moved = tools.execute("reschedule_appointment", {"starts_at": "2026-10-02T16:00"})

    assert cancelled["reason"] == "staff_only"
    assert moved["reason"] == "staff_only"
    assert all(r["needs_staff"] and r["unchanged"] for r in (cancelled, moved))
    appointment = db.query(Appointment).one()
    assert appointment.status == "booked"
    assert appointment.starts_at.hour == 14


def test_rescheduling_inside_the_notice_window_goes_to_staff(db, tools, monkeypatch):
    _policy(monkeypatch, reschedule_notice_hours=48)
    _book(tools)

    result = tools.execute("reschedule_appointment", {"starts_at": "2026-10-03T14:00"})

    assert result["ok"] is False
    assert result["reason"] == "inside_notice_window"
    assert result["business_phone"] == booking_tools_module.settings.business_phone
    assert db.query(Appointment).one().starts_at.hour == 14

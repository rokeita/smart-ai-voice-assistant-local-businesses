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
from app.services.booking_tools import BookingTools  # noqa: E402

ACCRA = ZoneInfo("Africa/Accra")
NOW = datetime(2026, 10, 1, 9, 0, tzinfo=ACCRA)  # a Thursday morning


class _StubCalendar:
    """Keeps Google out of the test; the real sync is covered separately."""

    def create_event(self, **kwargs):
        return "stub-event-id"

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

"""Onboarding tests: eight answers in, a working receptionist out."""
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import Base  # noqa: E402
from app.models import BusinessProfile, KnowledgeItem  # noqa: E402
from app.routers.onboarding import (OnboardingIn, complete_onboarding,  # noqa: E402
                                    onboarding_questions, onboarding_templates)


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


def _answers(**overrides):
    payload = {
        "business_name": "Royal Keita Creative",
        "business_type": "salon",
        "phone": "+233200000000",
        "hours": "Mon-Sat 8am-6pm",
        "services": ["Haircut", "Colour"],
        "prices": "Haircut 80 cedis, colour from 250",
        "location": "Behind the Melcom in Pedu",
    }
    payload.update(overrides)
    return OnboardingIn(**payload)


def test_onboarding_writes_the_profile_greeting_and_knowledge(db):
    result = complete_onboarding(_answers(), db)

    profile = db.query(BusinessProfile).one()
    assert profile.name == "Royal Keita Creative"
    assert profile.phone == "+233200000000"
    assert "Royal Keita Creative" in result.greeting
    assert result.knowledge_added == 4
    answers = {item.question: item.answer for item in db.query(KnowledgeItem).all()}
    assert answers["What services do you offer?"] == "Haircut, Colour"
    assert "80 cedis" in answers["How much does it cost?"]


def test_rerunning_onboarding_keeps_what_the_business_edited(db):
    complete_onboarding(_answers(), db)
    edited = db.query(KnowledgeItem).filter_by(question="How much does it cost?").one()
    edited.answer = "Haircut 100 cedis now"
    db.commit()

    again = complete_onboarding(_answers(), db)

    assert again.knowledge_added == 0
    assert again.knowledge_kept == 4
    assert db.query(KnowledgeItem).count() == 4
    assert db.query(KnowledgeItem).filter_by(
        question="How much does it cost?").one().answer == "Haircut 100 cedis now"


def test_overwrite_refreshes_the_answers(db):
    complete_onboarding(_answers(), db)

    complete_onboarding(_answers(prices="Haircut 120 cedis", overwrite=True), db)

    assert db.query(KnowledgeItem).filter_by(
        question="How much does it cost?").one().answer == "Haircut 120 cedis"


def test_a_clinic_gets_a_day_of_notice_and_a_salon_gets_none(db):
    clinic = complete_onboarding(_answers(business_type="clinic"), db)
    salon = complete_onboarding(_answers(business_type="salon"), db)

    assert clinic.change_policy.cancel_notice_hours == 24
    assert salon.change_policy.cancel_notice_hours == 0
    assert "CANCEL_NOTICE_HOURS=24" in clinic.env_lines
    assert "identity" in clinic.policy_reason


def test_the_business_can_overrule_the_template(db):
    result = complete_onboarding(_answers(business_type="salon", change_policy={
        "allow_self_service_cancel": False,
        "allow_self_service_reschedule": True,
        "cancel_notice_hours": 48,
        "reschedule_notice_hours": 12}), db)

    assert result.change_policy.allow_self_service_cancel is False
    assert "ALLOW_SELF_SERVICE_CANCEL=false" in result.env_lines
    assert "RESCHEDULE_NOTICE_HOURS=12" in result.env_lines


def test_missing_setup_is_reported_instead_of_claiming_readiness(db):
    result = complete_onboarding(_answers(phone="", prices=""), db)

    assert result.ready_to_take_calls is False
    assert any("phone number" in gap for gap in result.still_needed)
    assert any("prices" in gap for gap in result.still_needed)


def test_a_nameless_business_is_refused(db):
    with pytest.raises(HTTPException) as exc:
        complete_onboarding(_answers(business_name="  "), db)
    assert exc.value.status_code == 422


def test_questions_are_prefilled_from_the_trade():
    script = onboarding_questions(business_type="clinic")

    services = next(q for q in script["questions"] if q["id"] == "services")
    policy = next(q for q in script["questions"] if q["id"] == "change_policy")
    assert "Consultation" in services["suggested"]
    assert policy["suggested"]["cancel_notice_hours"] == 24
    assert len(script["questions"]) == 8
    assert {t["value"] for t in onboarding_templates()["templates"]} >= {"salon", "clinic"}

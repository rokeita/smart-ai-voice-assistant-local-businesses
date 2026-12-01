"""Shared lookup: the single BusinessProfile row, created on first use."""
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import BusinessProfile

settings = get_settings()


def get_or_create_profile(db: Session) -> BusinessProfile:
    profile = db.query(BusinessProfile).first()
    if profile is None:
        profile = BusinessProfile(
            name=settings.business_name, phone=settings.business_phone,
            hours=settings.business_hours, language=settings.default_language)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile

"""First-run demo seed so a fresh deployment demos well immediately.

Seeds one fictional local business (Serene Hands Salon & Spa) and a starter
knowledge base. Runs only when the database has no business profile yet, so a
real customer's data is never overwritten.
"""
from sqlalchemy.orm import Session

from ..models import BusinessProfile, KnowledgeItem

DEMO_PROFILE = dict(
    name="Serene Hands Salon & Spa",
    phone="+1 555 0100",
    hours="Mon-Sat 9am-7pm, Sun 11am-5pm",
    greeting="Hi, welcome to Serene Hands Salon & Spa! How can I help you today?",
)

DEMO_KNOWLEDGE = [
    ("What are your opening hours?",
     "We're open Mon-Sat 9am-7pm and Sundays 11am-5pm.", "hours"),
    ("Where are you located?",
     "We're at 24 Market Street, Suite 3, downtown. Street parking is free "
     "for the first hour, and the Riverside garage is two blocks away.", "location"),
    ("How much is a haircut?",
     "A haircut is $35 for women, $25 for men, and $18 for kids under 12.", "pricing"),
    ("What services do you offer?",
     "Haircuts, braiding, coloring, manicures, pedicures, and massages. "
     "Braiding starts at $60, coloring from $80, manicures $25, and a "
     "60-minute massage is $70.", "services"),
    ("Do you take walk-ins?",
     "Walk-ins are welcome when a stylist is free, but weekends fill up "
     "fast, so booking ahead is the safest way to get your slot.", "policy"),
    ("What is your cancellation policy?",
     "You can cancel or reschedule free of charge up to 4 hours before "
     "your appointment. Later cancellations incur a $10 fee.", "policy"),
    ("Which payment methods do you accept?",
     "Cash, all major cards, and mobile money transfers.", "policy"),
    ("Do you offer gift cards?",
     "Yes, gift cards are available in any amount from $20, valid for "
     "6 months and usable on any service.", "policy"),
]


def seed_demo(db: Session) -> bool:
    """Seed the demo business once. Returns True when anything was written."""
    if db.query(BusinessProfile).first() is not None:
        return False
    profile = BusinessProfile(**DEMO_PROFILE)
    db.add(profile)
    db.add_all([KnowledgeItem(question=q, answer=a, category=c)
                for q, a, c in DEMO_KNOWLEDGE])
    db.commit()
    return True

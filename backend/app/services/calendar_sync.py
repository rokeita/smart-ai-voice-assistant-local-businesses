"""Google Calendar sync for appointments (service-account based)."""
from __future__ import annotations

from datetime import datetime

from ..config import get_settings

settings = get_settings()


def _service():
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    if not settings.calendar_configured:
        return None
    creds = service_account.Credentials.from_service_account_file(
        settings.google_service_account_file,
        scopes=["https://www.googleapis.com/auth/calendar"])
    return build("calendar", "v3", credentials=creds)


class CalendarSync:
    @property
    def live(self) -> bool:
        return settings.calendar_configured

    def create_event(self, summary: str, starts_at: datetime, ends_at: datetime,
                     description: str = "", attendee_phone: str = "") -> str:
        """Create a calendar event. Returns the event id ('' when not configured)."""
        service = _service()
        if service is None:
            return ""
        body = {
            "summary": summary,
            "description": f"{description}\nPhone: {attendee_phone}".strip(),
            "start": {"dateTime": starts_at.isoformat()},
            "end": {"dateTime": ends_at.isoformat()},
        }
        event = service.events().insert(
            calendarId=settings.google_calendar_id, body=body).execute()
        return event.get("id", "")

    def update_event(self, event_id: str, starts_at: datetime, ends_at: datetime,
                     summary: str = "") -> str:
        """Move an existing event. Returns its id ('' when not configured)."""
        service = _service()
        if service is None or not event_id:
            return ""
        body = {
            "start": {"dateTime": starts_at.isoformat()},
            "end": {"dateTime": ends_at.isoformat()},
        }
        if summary:
            body["summary"] = summary
        event = service.events().patch(
            calendarId=settings.google_calendar_id, eventId=event_id,
            body=body).execute()
        return event.get("id", event_id)

    def delete_event(self, event_id: str) -> None:
        service = _service()
        if service is None or not event_id:
            return
        service.events().delete(
            calendarId=settings.google_calendar_id, eventId=event_id).execute()

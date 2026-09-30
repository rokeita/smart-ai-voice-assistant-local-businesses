"""Twilio telephony wrapper (outbound calls; inbound handled by webhooks)."""
from __future__ import annotations

from twilio.rest import Client

from ..config import get_settings

settings = get_settings()


class TelephonyService:
    def __init__(self):
        self.client = (Client(settings.twilio_account_sid, settings.twilio_auth_token)
                       if settings.twilio_configured else None)

    @property
    def live(self) -> bool:
        return self.client is not None

    def make_call(self, to: str, twiml_url: str) -> str:
        """Place an outbound call. Returns the call SID."""
        if not self.live:
            raise RuntimeError("Twilio is not configured — set TWILIO_* in .env")
        call = self.client.calls.create(
            to=to, from_=settings.twilio_phone_number, url=twiml_url)
        return call.sid

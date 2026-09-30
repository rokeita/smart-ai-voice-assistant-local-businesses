"""Meta WhatsApp Cloud API client (text messages)."""
from __future__ import annotations

import httpx

from ..config import get_settings

settings = get_settings()
GRAPH = "https://graph.facebook.com/v21.0"


class WhatsAppClient:
    @property
    def live(self) -> bool:
        return settings.whatsapp_configured

    def send_text(self, to: str, body: str) -> dict:
        if not self.live:
            raise RuntimeError("WhatsApp is not configured — set WHATSAPP_* in .env")
        url = f"{GRAPH}/{settings.whatsapp_phone_number_id}/messages"
        headers = {"Authorization": f"Bearer {settings.whatsapp_token}"}
        payload = {"messaging_product": "whatsapp", "to": to,
                   "type": "text", "text": {"body": body[:4000]}}
        resp = httpx.post(url, headers=headers, json=payload, timeout=20)
        resp.raise_for_status()
        return resp.json()

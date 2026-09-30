"""Speech services: Whisper STT + OpenAI TTS.

Note: Twilio <Say>/<Gather> handles TTS on voice calls directly, so the TTS
here is mainly for the WhatsApp voice-note path and future SIP streaming.
"""
from __future__ import annotations

from openai import OpenAI

from ..config import get_settings

settings = get_settings()


class SpeechService:
    def __init__(self):
        self.client = OpenAI(api_key=settings.openai_api_key) if settings.openai_configured else None

    @property
    def live(self) -> bool:
        return self.client is not None

    def transcribe(self, audio_bytes: bytes, filename: str = "audio.ogg") -> str:
        """Speech -> text via Whisper. Returns '' when not configured."""
        if not self.live:
            return ""
        resp = self.client.audio.transcriptions.create(
            model=settings.stt_model, file=(filename, audio_bytes))
        return resp.text.strip()

    def synthesize(self, text: str) -> bytes:
        """Text -> MP3 bytes. Returns b'' when not configured."""
        if not self.live:
            return b""
        resp = self.client.audio.speech.create(
            model=settings.tts_model, voice=settings.tts_voice, input=text[:4000])
        return resp.read()

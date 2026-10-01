"""Central configuration — everything comes from environment / .env."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Smart AI Voice Assistant"
    environment: str = "development"
    base_url: str = "http://localhost:8000"
    database_url: str = "sqlite:///./assistant.db"

    # Business profile defaults (editable in the dashboard afterwards)
    business_name: str = "Demo Business"
    business_phone: str = ""
    business_hours: str = "Mon-Sat 8am-6pm"
    default_language: str = "en"

    # Appointments / booking
    business_timezone: str = "Africa/Accra"
    appointment_slot_minutes: int = 30
    booking_open_hour: int = 8
    booking_close_hour: int = 18

    # OpenAI — the brain (chat), ears (Whisper STT) and voice (TTS)
    openai_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    stt_model: str = "whisper-1"
    tts_model: str = "tts-1"
    tts_voice: str = "alloy"

    # Twilio — phone calls
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_phone_number: str = ""

    # WhatsApp Cloud API (Meta)
    whatsapp_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_verify_token: str = "change-me"

    # Google Calendar — appointments
    google_calendar_id: str = "primary"
    google_service_account_file: str = ""

    @property
    def openai_configured(self) -> bool:
        return bool(self.openai_api_key)

    @property
    def twilio_configured(self) -> bool:
        return bool(self.twilio_account_sid and self.twilio_auth_token
                    and self.twilio_phone_number)

    @property
    def whatsapp_configured(self) -> bool:
        return bool(self.whatsapp_token and self.whatsapp_phone_number_id)

    @property
    def calendar_configured(self) -> bool:
        return bool(self.google_service_account_file)


@lru_cache
def get_settings() -> Settings:
    return Settings()

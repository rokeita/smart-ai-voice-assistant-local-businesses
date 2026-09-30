# Architecture

## Big picture

```
                ┌──────────────┐
  Phone call ──▶│    Twilio    │── webhook ──▶┐
                └──────────────┘               │
                ┌──────────────┐               ▼
  WhatsApp ───▶ │ Meta Cloud   │── webhook ──▶┌────────────────┐   ┌──────────────┐
  message       │ API          │              │  FastAPI       │──▶│ OpenAI       │
                └──────────────┘              │  backend       │   │ (chat/Whisper│
                                              │                │   │  /TTS)       │
  Browser ────▶ ┌──────────────┐              │                │   └──────────────┘
  dashboard     │ React SPA    │── REST ─────▶└────────────────┘   ┌──────────────┐
                └──────────────┘               │                   │ Google       │
                                               └──────────────────▶│ Calendar     │
                                                                   └──────────────┘
```

## Request flows

**Inbound voice call**
1. Twilio `POST /voice/incoming` → TwiML `<Gather input="speech">` speaks the
   business greeting (Twilio's own TTS, `en-GH` locale).
2. Caller speaks → Twilio `POST /voice/respond` with `SpeechResult`.
3. Backend: load business profile + knowledge base → keyword retrieval picks the
   most relevant entries → GPT-4o-mini drafts a 1–3 sentence reply grounded in
   those entries → TwiML `<Say>` speaks it → `<Gather>` loops.
4. Caller hangs up → Twilio `POST /voice/status` → transcript + AI summary saved
   to `call_logs`; caller upserted into `customers`.

**WhatsApp message**
1. Meta `POST /whatsapp/webhook` → extract text → same brain → reply via
   `POST /<phone-number-id>/messages`.
2. Conversation logged to `call_logs` with `channel='whatsapp'`.

**Booking**
`POST /appointments/book` → clash check in Postgres/SQLite → Google Calendar
event via service account → row saved with `google_event_id`. Cancel reverses it.

## The brain (`services/brain.py`)

- System prompt = business profile + top-3 retrieved knowledge items.
- Guardrail: "never invent prices/hours/services; offer to take a message."
- Without an `OPENAI_API_KEY` it degrades gracefully: answers from the knowledge
  base verbatim, else takes a message. The app never crashes for missing keys.

## Retrieval (MVP)

`retrieve()` scores knowledge items by token overlap with the query. Good enough
for tens of entries. When a business outgrows it: add `pgvector`, embed with
`text-embedding-3-small`, replace `retrieve()` — the interface stays the same.

## Data model

- `business_profile` — one row: name, phone, hours, greeting, language.
- `customers` — CRM-lite: name, phone (unique-ish), notes.
- `call_logs` — every voice call + WhatsApp chat: transcript, AI summary.
- `appointments` — bookings with Google event id; clash-checked.
- `knowledge_items` — Q/A pairs the assistant answers from.

## What the code deliberately does NOT do yet

- No outbound calling UI (Twilio wrapper `make_call` exists; no route calls it).
- No Twi/Fante speech — Twilio STT/TTS and Whisper both struggle with them;
  roadmap covers the data-collection path.
- No auth on the API — add API keys/JWT before exposing beyond localhost.
- No real-time media streaming (Twilio Media Streams / ConversationRelay) —
  the current `<Gather>` loop has ~2–4s turn latency. Fine for MVP, upgrade later.

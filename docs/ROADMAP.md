# Roadmap

## ✅ Week 1 — Project initialisation & architecture (DONE)
- Monorepo scaffold: FastAPI backend, React+TS+Tailwind dashboard, Postgres/SQLite
- Voice webhook loop (Twilio `<Gather>`), WhatsApp webhook (Meta Cloud API)
- Appointments with clash-check + Google Calendar sync
- Knowledge base CRUD, business profile settings, dashboard stats
- Docker Compose, CI, docs (architecture / setup / costs)

## Week 2 — Make the brain book appointments by itself
- Give the LLM a real tool: `book_appointment` function calling
  (`POST /appointments/book`) so callers can book mid-conversation, not just chat.
- Cancellation + reschedule intents ("move my Friday booking to Monday").
- Business onboarding flow: 5-minute form → seeded knowledge base + greeting.

## Week 3 — Hardening for real callers
- Replace in-memory `SESSIONS`/`CHAT_HISTORY` with Redis (multi-worker safe).
- Alembic migrations; Postgres as the only supported DB in prod.
- API auth (per-business API keys) — required before any public exposure.
- Call recording opt-in + Ghana Data Protection Act note in docs.

## Week 4 — Pilot with one real business
- Pick one: salon, clinic, restaurant near campus (Royal Keita Creative's
  prospect list is a warm starting point).
- Seed its real FAQs/prices/hours; test 20+ calls; measure: booking success
  rate, average call cost, caller drop-off point.
- Price the pilot from `docs/COSTS.md`: WhatsApp-first package, voice capped.

## Week 5 — Production launch prep
- Multi-tenancy: one backend serving many businesses (subdomain or API key per
  business, isolated knowledge bases).
- Twi/Fante: evaluate Whisper fine-tuning vs. human handoff phrases; start
  collecting consented call audio for a training set.
- Billing: per-business monthly retainer + metered voice minutes.

## Later / deliberately deferred
- Twilio ConversationRelay or Media Streams for sub-second turn latency.
- pgvector retrieval when a knowledge base passes ~100 entries.
- SIP trunking direct to Ghanaian carriers (only past ~10k min/month).

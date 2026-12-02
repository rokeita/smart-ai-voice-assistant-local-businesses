# Smart AI Voice Assistant for Local Businesses

An AI receptionist for small businesses: answers phone calls, chats on WhatsApp,
books appointments, and answers FAQs from the business's own knowledge base —
in English, with hooks for Twi and other Ghanaian languages.

Built for the Ghanaian market first: WhatsApp is the primary channel (cheap),
voice calls are the premium add-on (see `docs/COSTS.md` before quoting clients).

## Live demo

The deployed demo is live: a salon receptionist you can chat with right now.
Ask it for an appointment and it books into a real calendar:

**https://smart-ai-voice-assistant-local-businesses.onrender.com/demo/**

(Hosted on Render's free tier: the first request after idle can take up to
50 seconds to wake the service.)

## What it does

- **AI phone receptionist** — Twilio answers the business line, holds a natural
  voice conversation, books appointments, takes messages.
- **WhatsApp assistant** — the same brain on WhatsApp via Meta's Cloud API.
- **Appointment booking** — syncs to Google Calendar, stored locally too.
- **Business knowledge base** — FAQs, prices, hours, services; the assistant
  answers from it (simple retrieval now, vector upgrade path documented).
- **Dashboard** — call logs, appointments, customers, knowledge editor.

## Repo layout

```
backend/    FastAPI service (voice, WhatsApp, appointments, dashboard APIs)
frontend/   React + TypeScript + Tailwind dashboard
docs/       Architecture, setup guide, roadmap, honest cost breakdown
```

## Quick start

```bash
cp .env.example .env        # fill in your keys
docker compose up --build   # backend :8000, frontend :5173, postgres :5432
```

Or run the backend alone:

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Full setup walkthrough (Twilio number, WhatsApp webhook, Google Calendar):
see [`docs/SETUP.md`](docs/SETUP.md).

## The honest economics (read before selling this)

Voice calls to Ghanaian mobiles cost roughly **$0.50/minute all-in** on Twilio
(carrier termination dominates). A 3-minute AI-handled call ≈ **$1.50–$1.75**
including AI costs. WhatsApp conversations are ~**$0.00–$0.05** each. Price
accordingly: WhatsApp-first packages, voice as the premium tier.
Details in [`docs/COSTS.md`](docs/COSTS.md).

## Status

Built for the Zyrelyx Global AI Hackathon (Dec 1-7, 2026). All core flows
are wired end to end and the web-chat demo is deployed live. Telephony/AI
providers need real API keys to go live (`.env.example` lists everything).
Roadmap for Weeks 2-5 in [`docs/ROADMAP.md`](docs/ROADMAP.md). — all core flows are wired end to end. Telephony/AI providers
need real API keys to go live (`.env.example` lists everything). Roadmap for
Weeks 2–5 in [`docs/ROADMAP.md`](docs/ROADMAP.md).

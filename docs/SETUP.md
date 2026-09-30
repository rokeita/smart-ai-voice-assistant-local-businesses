# Setup Guide

## 1. Run it locally (no keys needed)

```bash
cp .env.example .env
docker compose up --build
```

- Backend API: http://localhost:8000 (try `/healthz` and `/docs`)
- Dashboard: http://localhost:5173

Without API keys the assistant runs in **demo mode**: the dashboard works fully,
WhatsApp/voice endpoints respond, and the brain answers from the knowledge base
or takes a message. Nothing calls anything paid.

## 2. Add the AI brain (OpenAI)

1. Create an API key at platform.openai.com → add credit (pay-as-you-go).
2. `.env`: `OPENAI_API_KEY=sk-...`
3. Restart. `/healthz` should show `"openai": true`.

## 3. WhatsApp (Meta Cloud API)

You already have this pattern working from ScamCheck Ghana:

1. Meta developer app → WhatsApp → API Setup: note the phone number ID and token.
2. `.env`: `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN=<random>`.
3. Expose the backend publicly (Render free tier works — same as ScamCheck).
4. In the Meta app dashboard → WhatsApp → Configuration → webhook:
   - Callback URL: `https://<your-domain>/whatsapp/webhook`
   - Verify token: the same random string.
   - Subscribe to the `messages` field.
5. Send "hi" to the number; you should get the assistant's reply.

## 4. Voice calls (Twilio)

1. Twilio console → buy a phone number (note: Ghanaian local numbers are rarely
   available; most setups use a US/UK number and callers dial internationally,
   or a Twilio SIP trunk — check current availability).
2. Phone Numbers → your number → Voice configuration:
   - "A call comes in" → Webhook → `https://<your-domain>/voice/incoming` (POST)
   - Status callback → `https://<your-domain>/voice/status` (POST)
3. `.env`: `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER`.
4. Call the number. The AI greeting should answer.

**Read `docs/COSTS.md` first** — voice minutes to Ghana mobiles are the
expensive part of this whole project.

## 5. Google Calendar (appointments)

1. Google Cloud Console → new project → enable Calendar API.
2. Create a **service account**, download its JSON key.
3. Share the target calendar with the service account's email (Make changes to events).
4. `.env`: `GOOGLE_SERVICE_ACCOUNT_FILE=/code/service-account.json`,
   `GOOGLE_CALENDAR_ID=<calendar id or 'primary'>`.
5. Mount the file into the container (add a volume in `docker-compose.yml`).

## 6. Deploy (Render, free tier — same pattern as ScamCheck)

- **Backend**: Web Service, build `pip install -r requirements.txt` (root dir `backend`),
  start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Set all env vars in
  the Render dashboard — never commit `.env`.
- **Database**: Render Postgres free tier; set `DATABASE_URL` accordingly.
- **Frontend**: Static Site, build `npm run build`, publish `dist/`,
  env `VITE_API_URL=https://<backend-domain>`.

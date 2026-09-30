# The Honest Cost Breakdown

> Prices below were checked 29 Sep 2026 against Twilio's published pricing and
> OpenAI's pricing page. Carriers reprice — **re-check live numbers before you
> quote a client.**

## Per voice call (the expensive channel)

| Piece | Cost |
|---|---|
| Twilio Programmable Voice platform | ~$0.0085/min inbound, ~$0.014/min outbound |
| Carrier termination to Ghana mobile | ~$0.49–$0.53/min (Twilio's Ghana SIP pricing page; Programmable Voice passes destination carrier charges through similarly) |
| Whisper STT | $0.006/min of audio |
| GPT-4o-mini (the brain) | ~$0.15 / 1M input tokens — pennies per call |
| TTS (Twilio `<Say>` on calls) | included in Twilio voice |

**Realistic all-in: ~$0.55/min → a 3-minute AI-handled call ≈ $1.60.**

That is the single most important number in this project. In Ghana, where a
small business might pay GH₵50–200/month for a service, ~10 voice calls a day
would burn **~$480/month in carrier charges alone** before any margin.

## Per WhatsApp conversation (the cheap channel)

| Piece | Cost |
|---|---|
| Meta Cloud API, first 1,000 service conversations/number/month | **$0** |
| Beyond that | roughly $0.01–0.05 per conversation (varies by category) |
| GPT-4o-mini per chat | fractions of a cent |

**Realistic all-in: ~GH₵0 at small-business volumes.**

## What this means for the business model

1. **Sell WhatsApp-first.** The assistant on WhatsApp costs you almost nothing;
   that is where the margin lives.
2. **Voice is the premium tier.** Either the client brings their own Twilio
   balance, or you price voice at per-minute + margin (e.g. GH₵8–10/min) and
   cap minutes per plan.
3. **Twilio trial accounts cannot call unverified numbers** — every live demo
   needs a paid, upgraded Twilio account. Budget ~$20 to start testing.
4. **Alternative worth testing later:** Twilio ConversationRelay (managed voice
   AI, $0.07/min + telephony + tokens) removes the Gather-loop latency but does
   not remove the Ghana carrier charge.
5. **Cheapest long-term path at scale:** SIP trunking straight to a Ghanaian
   carrier + self-hosted open-source voice pipeline. Real engineering work —
   only worth it past ~10k minutes/month.

## Starter budget to go live (one business, testing phase)

| Item | One-off / monthly |
|---|---|
| Twilio number rental | ~$1–15/mo depending on country |
| Twilio test credit | ~$20 top-up |
| OpenAI credit | ~$5–10 to start |
| Render hosting (backend + Postgres) | $0 (free tier) |
| Meta WhatsApp | $0 (within free tier) |
| Domain (optional) | ~GH₵100/year |

Roughly **$30–40 to get the first business live**, then usage decides the rest.

# Subscription Killer — Find → Remind → Cancel

Hackathon project (Computer Use Agents Hackathon, London, H Company).

1. **FIND** — upload a bank statement CSV; recurring charges are detected deterministically and labelled by Claude.
2. **REMIND** — dashboard of subscriptions, £/month, next charge dates, free trials ending soon.
3. **CANCEL** — an H Company computer-use agent (`subscription-canceller`) logs into the subscription site in a cloud browser, digs out the hidden cancel flow, declines retention offers, and confirms. Our backend runs the agent loop over the H Agents API and serves the agent's custom tools (`get_subscription_context`, `ask_user`, `log_cancellation`).

## Layout

```
backend/app/     FastAPI backend + our H agent loop
frontend/        static dashboard served by the backend
mock-sites/      StreamFlix + FitGym dark-pattern demo sites (deployed publicly)
data/            sample bank statement CSV
scripts/         smoke test, H setup (agent + vault), CLI cancel runner
docs/            demo script, mentor questions
```

## Setup

```bash
cp .env.example .env          # add HAI_API_KEY (and optionally ANTHROPIC_API_KEY)
uv venv && source .venv/bin/activate
uv pip install -r backend/requirements.txt
python scripts/smoke_test.py  # verifies key, quota, a session, and a custom-tool round trip
```

Secrets live only in `.env` (gitignored).

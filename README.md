# Killswitch

**Your subscriptions, cancelled by AI agents that fight back.**

Killswitch finds every subscription you pay for, reminds you before you're charged, and sends computer-use agents to cancel them for you, through the dark patterns.

Built solo in one day for the H Company Computer Use Agents Hackathon, London, 28 Nov 2026.

- **Live demo:** https://web-production-edb89714.up.railway.app (passcode supplied with the submission; open `/?key=<passcode>` once)
- **Mock subscription sites the agents cancel on:** [StreamFlix](https://streamflix-navy-delta.vercel.app), [FitGym](https://fitgym-ecru-psi.vercel.app), [Calmly](https://calmly-sigma.vercel.app). Each has a "Reset demo" link in the footer.
- **Demo script:** [docs/demo-script.md](docs/demo-script.md)

## What it does

1. **Find.** Drop in a bank statement CSV. Recurring charges are detected deterministically by merchant, amount and cadence (weekly, monthly, quarterly, yearly), plus free-trial authorisations. On the sample statement, 228 transactions give 9 subscriptions worth £266.86 a month, with no false positives.
2. **Remind.** A receipt-style dashboard shows the monthly total, each next charge date, and a "trial ends tomorrow" alert. For a trial, one click sets up **auto-cancel the day before it renews**, as an H Schedule that runs in H's cloud.
3. **Cancel.** Press **Cancel all 3 at once**, or click **Speak** and say "cancel everything". Three H agents start in three cloud browsers in parallel. Each one:
   - logs in with credentials from an H Vault, which our app and the model never see
   - finds the hidden cancel flow
   - declines every retention offer
   - asks you before paying any fee
   - logs the site's confirmation code as proof

   You watch each browser live, with the agent's reasoning and actions. When a cancellation lands, the item gets a red stamp and the total counts down.

**Why only an agent can do this:** these companies offer no cancel API. The only interface is a UI built to stop you. Each mock site uses a different set of real-world dark patterns:

| Site | Dark patterns the agent has to beat |
|---|---|
| StreamFlix | Cancel link hidden in tiny grey text under a giant "Upgrade" button; "are you sure?" screen; required survey; 50%-off offer with a fake countdown; big "Go back" decoy on the final step |
| FitGym | No cancel option on the membership page, only Freeze or Upgrade; the real route is a FAQ answer in the footer; member-ID form; "freeze instead" offer; £15 fee with a big "request a callback" decoy |
| Calmly (free trial) | Big "switch to annual" upsell; tiny "End trial" link; guilt-trip pop-up about losing your streak; "Pause instead?" with a pause already selected; "Remind me tomorrow" decoy |

## How it uses the H Agents API

- **Custom catalog agent** `subscription-canceller` (`holo4-27b`, visual web environment 1280×800, skills `h/answering` and `h/planning`). It has written dark-pattern instructions and a JSON `answer_format`, so we get structured results: cancelled, confirmation code, offers declined, fee paid.
- **Three custom tools**, served by our backend:
  - `get_subscription_context`: account details and the user's cancellation policy (decline every offer, no fees without asking)
  - `ask_user`: a human-in-the-loop approval card in the UI, spoken aloud, with a 90-second timeout that defaults to *no*
  - `log_cancellation`: stores the site's confirmation as proof
- **Our own agent loop:** we create sessions, long-poll `GET /sessions/{id}/changes`, answer `pending_tool_calls` through `POST /tool_results` (de-duplicated, because execution is at-least-once), and stream every event to the browser over SSE. Raw HTTP, no SDK.
- **H Vault:** one item per site, matched by hostname. The agent fills logins with `list_secrets` and `fill_secret_at`, and the UI shows "value hidden".
- **Parallel sessions:** up to 3 at once, the org's concurrency limit, enforced with a semaphore so we never get a 429.
- **Schedules:** a one-shot cron schedule (`repeats: 1`) for the day before a trial ends. "Run it now" triggers it on demand. A watcher picks up real cron fires, attaches to the session H created and serves its tools. The backend runs always-on in the cloud, so this works with the laptop closed. Cancelling the subscription deletes its schedule.
- **Observations:** the screenshots in each card are the agent's own `observation_event` images. Our backend fetches them, so the API key stays server-side.
- **Agent memory** (`memory.namespace`) works, but it's off in the demo build. The agent saved and reused each site's cancel path, which cut FitGym from 21 to 18 steps but saved no time, so we left it out.

## Architecture

```
Browser (dashboard, vanilla JS)  ── SSE: steps, screenshots, approvals ──┐
   │  upload CSV / Cancel / Speak / approve fee                          │
   ▼                                                                     │
FastAPI backend (Railway, one always-on instance) ──────────────────────┘
   ├─ detect.py     recurring-charge detection on the CSV
   ├─ runner.py     H session loop: create or attach → long-poll changes → serve custom tools
   ├─ tools.py      get_subscription_context / ask_user / log_cancellation
   ├─ voice.py      ElevenLabs speech-to-text (Scribe) + text-to-speech; browser speech as fallback
   ├─ schedules     H Schedules for trial auto-cancel + a watcher for cron fires
   └─ SQLite        subscriptions, runs, tool calls (dedupe), proofs, approvals
          │
          ▼
H Agents API (agp.eu.hcompany.ai)
   agent subscription-canceller ── vault ── 3 cloud browsers ──▶ StreamFlix / FitGym / Calmly (Vercel)
```

## Results (measured on 28 Nov)

- **"Cancel all 3" in parallel:** 9 out of 9 runs succeeded, 27 cancellations in total, including 4 runs from the public cloud URL (two of them started by voice). Typical time is 100 to 117 s for all three: Calmly in about 70 s, StreamFlix in about 85 s, FitGym in about 105 s including the fee approval.
- **Fee refusal and timeout:** with no answer to the fee question, the agent correctly declined to pay and reported "not cancelled".
- **Schedules:** "Run it now" and a real cron fire both started cloud sessions that our backend served through to a confirmed cancellation.
- **Voice:** ElevenLabs Scribe transcribed "Cancel my gym, please." and "Cancel everything." exactly. The spoken fee question and results are queued, so parallel agents don't talk over each other.

## Run it locally

```bash
cp .env.example .env                    # HAI_API_KEY required; ELEVENLABS_API_KEY and DEMO_PASSCODE optional
uv venv && uv pip install -r backend/requirements.txt
.venv/bin/python scripts/smoke_test.py  # key, quota, a session, a custom-tool round trip
.venv/bin/python scripts/setup_h.py     # creates or updates the vault items and the agent (idempotent)
cd backend && ../.venv/bin/uvicorn app.main:app --port 8000
# open http://localhost:8000/?key=<DEMO_PASSCODE>, then "Use the sample statement"
```

Other scripts:

| Script | What it does |
|---|---|
| `scripts/test_mock_sites.py` | Walks all three cancel flows deterministically with Playwright, including decoy checks |
| `scripts/cancel_cli.py fitgym --approve yes` | Runs one agent cancellation in the terminal |
| `scripts/record_demo.py [--url …] [--voice cmd.wav]` | Drives the real UI end to end and records a video. `--voice` feeds Chrome a fake microphone |
| `scripts/deploy_sites.py` | Deploys the mock sites to Vercel and writes their URLs to `.env` |
| `scripts/railway_env.py`, then `npx @railway/cli up --ci` | Pushes env vars (prints key names only) and deploys the backend |

## Security

- Secrets live only in `.env` locally and in Railway environment variables. `.env` is gitignored and excluded from Docker and Railway uploads.
- Site logins live in an H Vault. The agent fills them in without the value appearing in its context, our logs or the UI.
- The live deployment is behind a passcode: the page and every `/api` route (cancel, voice, approvals, the event stream, screenshots) return 401 without it.
- Concurrency is capped at 3 sessions, and each service can only have one run at a time.

## Limitations

- The subscription sites are mocks we built. We don't cancel real accounts on stage. Supporting another site means adding it to `catalog.py` and the vault; the agent itself is generic.
- Live state (the event stream, pending approvals) is held in memory, so the backend must run as one process. It does, by design.
- Claude labelling of merchants (`ANTHROPIC_API_KEY`) is optional and isn't used in the demo build. Detection is fully deterministic.
- H's share links are JSON trajectories, not viewer pages. Each card links to H's Agent View instead, which needs a platform login.

## Repo layout

```
backend/app/   FastAPI app, H client, agent spec, runner, tools, detection, voice
frontend/      dashboard (index.html, app.js, voice.js, styles.css)
mock-sites/    streamflix/, fitgym/, calmly/ (single-file dark-pattern sites)
data/          sample_statement.csv (generated by scripts/make_statement.py)
scripts/       setup, tests, demo recorder, deploy helpers
docs/          demo-script.md
```

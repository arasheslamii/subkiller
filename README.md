# Killswitch

**Your subscriptions, cancelled by AI agents that fight back.**

Signing up takes one click. Cancelling takes a hidden link, three "are you sure?" screens, a guilt trip, a "50% off if you stay" countdown and sometimes a fee. That's on purpose. Forgotten subscriptions and free trials that quietly convert are how a lot of these businesses make money.

Killswitch finds every subscription in your bank statement, reminds you before you're charged, and sends **H Company computer-use agents** to cancel them in real cloud browsers. They log in, dig out the hidden cancel flow, turn down every retention offer, and ask you before spending a penny.

Built solo in one day for the H Company Computer Use Agents Hackathon, London, 28 Nov 2026.

| | |
|---|---|
| Live app | https://web-production-edb89714.up.railway.app (passcode supplied with the submission) |
| Demo video | `killswitch-demo.mp4` (submitted alongside; ~2 min with voiceover) |
| Sites the agents cancel on | [StreamFlix](https://streamflix-navy-delta.vercel.app), [FitGym](https://fitgym-ecru-psi.vercel.app), [Calmly](https://calmly-sigma.vercel.app) (our mock dark-pattern sites; "Reset demo" in each footer) |
| Demo script and Q&A | [docs/demo-script.md](docs/demo-script.md) |

## What it does

1. **Find.** Upload a bank statement CSV. Deterministic detection groups charges by merchant, amount and cadence (weekly, monthly, quarterly, yearly) and spots free-trial authorisations. On the sample statement, 228 transactions give **9 subscriptions, £266.86 a month**, with no false positives.
2. **Remind.** A dashboard shows the monthly total, each next charge date, and a "trial ends tomorrow" alert. One click on a trial sets up **auto-cancel the day before it renews**, as an H Schedule that fires in H's cloud.
3. **Cancel.** Press **Cancel all 3 at once**, or click **Speak** and say "cancel everything". Three agents run in three cloud browsers at the same time. You watch each one live: its screen, its reasoning, each action, and a "Logging in → Finding cancel → Declining offers → Confirmed" progress bar. A fee stops everything for your approval. Each finished cancellation gets a CANCELLED stamp with the site's confirmation code, and your monthly total counts down.

## Real computer use, not an API call

None of these companies offer a cancel API. The only way through is a UI built to stop you, which is exactly what a computer-use agent is for. Each agent:

- **Logs in from an H Vault.** It fills the email and password with `list_secrets` / `fill_secret_at`. Neither our app nor the model ever sees the password, and the UI shows "Fill from H Vault (value hidden)".
- **Navigates menus designed to hide the exit:** an avatar dropdown, settings sidebars, scrolling past upsells, and a FAQ accordion in the footer.
- **Beats each site's dark patterns:**

| Site | What the agent gets past |
|---|---|
| StreamFlix | Cancel link in tiny grey text under a giant "Upgrade now" button; "are you sure?" screen; required survey; 50%-off offer with a fake countdown; big "Go back" decoy next to the real "Finish" |
| FitGym | No cancel option on the membership page at all (only Freeze or Upgrade); the real route is a FAQ answer in the footer; member-ID form; "freeze for free instead"; £15 fee with a big "request a callback" decoy |
| Calmly (free trial) | "Switch to annual, save 40%" upsell; tiny "End trial" link; guilt-trip pop-up ("You're on a 6-day streak…"); "Pause instead?" with a pause already selected; "Remind me tomorrow" decoy |

- **Runs in parallel:** three agents in three cloud browsers at the same time, the org's concurrency limit.
- **Runs on a schedule:** H Schedules starts a cancellation by itself the day before a trial converts, with no laptop involved.

## How the H Agents API is used

- **Custom catalog agent `subscription-canceller`:** `holo4-27b`, a visual web environment at 1280×800, the vault bound to the environment, and skills `h/answering` + `h/planning`. Its instructions cover dark patterns. A JSON `answer_format` makes it return structured results: `cancelled`, `confirmation_code`, `offers_declined`, `fee_paid_gbp`.
- **Our own agent loop over the raw REST API** (no SDK, [`backend/app/runner.py`](backend/app/runner.py)):
  1. `POST /sessions` with an `Idempotency-Key` and a `start_url` override for each site.
  2. Long-poll `GET /sessions/{id}/changes?from_index&wait_for_seconds=20`.
  3. Turn each event (policy, observation screenshot, tool request, answer) into a UI step, streamed to the browser over SSE.
  4. Answer `pending_tool_calls` with `POST /sessions/{id}/tool_results`.
- **Three custom tools** that our backend runs ([`backend/app/tools.py`](backend/app/tools.py)):
  - `get_subscription_context`: account details plus the user's cancellation policy (decline every offer, no fees without approval).
  - `ask_user`: human approval. A pop-up with a countdown, read aloud by ElevenLabs. **No answer in 90 s means no.**
  - `log_cancellation`: saves the site's confirmation code and text as proof.
- **Vault:** an H-hosted vault with one item per site, matched by hostname.
- **Parallel sessions:** up to 3, enforced with an asyncio semaphore so we never trip the org limit.
- **Schedules:** a one-shot cron schedule (`repeats: 1`) for 09:00 the day before the trial ends.
  - **"Run it now"** calls `POST /schedules/{id}/trigger` and attaches to the returned session.
  - **A watcher** polls `GET /schedules/{id}/runs` and attaches to real cron fires, so our tools get served for sessions H started by itself. The backend runs always-on in the cloud.
  - **Clean-up:** cancelling a subscription, or pressing Undo, deletes the schedule.
- **Observations:** each card's live screen is the agent's own `observation_event` screenshot. Our backend fetches it, so the API key stays server-side.
- **Memory:** we tested agent memory (`memory.namespace`). The agent saves each site's cancel path and reuses it, which cut FitGym from 21 to 18 steps but saved no time. It's opt-in (`scripts/setup_h.py --memory`) and off in the demo.

## Reliability

- **Idempotent and de-duplicated:**
  - Sessions are created with an `Idempotency-Key`.
  - Tool execution is at-least-once on H's side, so each call is keyed by `(session_id, call_id)` in SQLite plus an in-flight set, and runs once.
  - `ask_user` approvals are stored too, so a repeat call can't ask twice.
  - On reconnect, the browser skips events it has already drawn, so nothing gets re-spoken.
- **Safe defaults:**
  - No answer to a fee question means *don't pay, stop*.
  - The agent may only report `cancelled=true` when the site showed a confirmation, and it must log the code.
  - Each service has at most one live run.
- **Concurrency:** capped at 3 parallel sessions, with schedule fires attached outside the cap because H has already allocated their browser.
- **Measured today:**

| Test | Result |
|---|---|
| "Cancel all 3" in parallel through the real UI | **12 out of 12 runs, 36 cancellations**, including 7 runs from the public cloud URL (2 started by voice). All three done in 100 to 122 s. |
| Fee question left unanswered | Agent declined to pay and reported "not cancelled" (correct) |
| Schedule "Run it now" (local + cloud) and a real cron fire | All three started sessions that our backend served through to a confirmed cancellation |
| Scripted checks of the mock-site flows (`scripts/test_mock_sites.py`) | All three flows plus decoy and step-skip guards pass |
| ElevenLabs speech-to-text round trip | "Cancel my gym, please." and "Cancel everything." transcribed exactly |

- **Fallbacks:**
  - Voice falls back to the button, and ElevenLabs falls back to the browser's own speech.
  - The cloud app has a local twin (`uvicorn` on :8000).
  - A recorded video covers a dead network.
  - Leftover H sessions are cleaned before each demo, so all 3 browser slots are free.

## ElevenLabs

- **Speech-to-text (Scribe):** click **Speak**, say "cancel my gym" or "cancel everything", and the transcript starts the matching agents.
- **Text-to-speech:** reads out the fee question and every result. Speech is queued, so three agents never talk over each other.

## Architecture

```
 Browser dashboard (vanilla JS)
   │  CSV upload · Cancel / Speak · approve fee · auto-cancel
   │  ◀── SSE: steps, screenshots, approvals, stamps
   ▼
 FastAPI backend: one always-on instance on Railway, behind a passcode
   ├─ detect.py    recurring-charge detection
   ├─ runner.py    our H agent loop: create or attach → long-poll /changes → serve tool calls
   ├─ tools.py     get_subscription_context · ask_user · log_cancellation
   ├─ schedules    H Schedules create / trigger / undo + cron-fire watcher
   ├─ voice.py     ElevenLabs Scribe (speech-to-text) + text-to-speech
   └─ SQLite       subscriptions · runs · tool calls (dedupe) · approvals · proofs · schedules
   │
   ▼  raw REST, Bearer HAI_API_KEY
 H Agents API (agp.eu.hcompany.ai)
   agent subscription-canceller ─ H Vault ─ 3 cloud browsers ──▶ StreamFlix · FitGym · Calmly (Vercel)
```

## From hackathon to real use

- **Real statements:** replace CSV upload with Open Banking (AISP) account feeds for continuous detection, and scan receipt emails to catch trials before the first charge.
- **More sites:** a site is a catalog entry (URL, plan, merchant pattern) plus a vault item. The agent and its dark-pattern policy are generic. We'd use H agent memory and Schedules' completion probes to learn and verify each new site's flow.
- **Trust:** keep the human approval step for anything involving money, and store the confirmation code and session trace as evidence if a merchant keeps charging.

## Run it locally

```bash
cp .env.example .env                    # HAI_API_KEY required; ELEVENLABS_API_KEY, DEMO_PASSCODE optional
uv venv && uv pip install -r backend/requirements.txt
.venv/bin/python scripts/smoke_test.py  # key, quota, a session, a custom-tool round trip
.venv/bin/python scripts/setup_h.py     # creates or updates the vault items and the agent (idempotent)
cd backend && ../.venv/bin/uvicorn app.main:app --port 8000
# open http://localhost:8000/?key=<DEMO_PASSCODE>  →  "Use the sample statement"  →  "Cancel all 3 at once"
```

| Script | Purpose |
|---|---|
| `scripts/test_mock_sites.py [urls…]` | Walks all three cancel flows with Playwright, including decoy and guard checks |
| `scripts/cancel_cli.py fitgym --approve yes` | One agent cancellation in the terminal |
| `scripts/record_demo.py [--url …] [--voice cmd.wav]` | Drives the real UI end to end, records video, reports console errors |
| `scripts/deploy_sites.py` | Deploys the mock sites to Vercel and writes their URLs to `.env` |
| `scripts/railway_env.py`, then `npx @railway/cli up --ci` | Pushes env vars (key names only) and deploys the backend |

## Security

- Secrets live only in `.env` (gitignored, never committed; the history was checked) and in Railway variables.
- Site logins live in an H Vault, filled in without being exposed to the model, our logs or the UI.
- The live app is behind a passcode: the page and every `/api` route (cancel, voice, approvals, events, screenshots) return 401 without it.

## Limitations

- The subscription sites are mocks we built, because we can't cancel real accounts on stage.
- Live state (event stream, pending approvals) is held in memory, so the backend runs as one process by design.
- H share links are JSON trajectories, so cards link to H's Agent View, which needs a platform login.
- Merchant labelling by Claude is optional (`ANTHROPIC_API_KEY`) and isn't used in the demo build.

## Repo layout

```
backend/app/   FastAPI app, H client, agent spec, runner, tools, detection, voice
frontend/      dashboard (index.html, app.js, voice.js, styles.css)
mock-sites/    streamflix/, fitgym/, calmly/  (single-file dark-pattern sites)
data/          sample_statement.csv  (from scripts/make_statement.py)
scripts/       setup, tests, demo recorder, deploy helpers
docs/          demo-script.md
```

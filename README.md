# Killswitch

**Your subscriptions, cancelled by AI agents that fight back.**

Signing up takes one click. Cancelling takes a hidden link, three "are you sure?" screens, a guilt trip, a "50% off if you stay" countdown and sometimes a fee. That's on purpose. Forgotten subscriptions and free trials that quietly convert are how a lot of these businesses make money.

Killswitch finds every subscription in your bank statement, reminds you before you're charged, and sends **H Company computer-use agents** to cancel them in real cloud browsers. They log in, dig out the hidden cancel flow, turn down every retention offer, and ask you before spending a penny.

Built solo in one day for the H Company Computer Use Agents Hackathon, London, 28 Nov 2026.

| | |
|---|---|
| Live app | See [Try it live](#try-it-live) below |
| Demo video | `killswitch-demo.mp4` (submitted alongside; ~2 min with voiceover) |
| Sites the agents cancel on | [StreamFlix](https://streamflix-navy-delta.vercel.app), [FitGym](https://fitgym-ecru-psi.vercel.app), [Calmly](https://calmly-sigma.vercel.app) (our mock dark-pattern sites; "Reset demo" in each footer) |
| Demo script and Q&A | [docs/demo-script.md](docs/demo-script.md) |

## Try it live

**Live demo:** https://web-production-edb89714.up.railway.app/?key=unsub-7635

Hackathon demo. Opens directly, no passcode prompt. Please press **Reset** before starting.

**How to use it:** press **Use the sample statement**, then either click **Speak** and say *"Cancel everything"* (or *"Cancel my gym"*), or just click **Cancel all 3 at once**. Three AI agents log in, find the hidden cancel pages and turn down every offer for you. The only thing you do is approve the £15 FitGym fee when it asks.

## Try with your own fake statement

On the live demo, press **Reset**, then **Upload statement CSV** (or drag a file onto the page). Killswitch finds the subscriptions in it, and any it can cancel get a **Cancel** button.

**CSV format:** three columns, `Date,Description,Amount`, one transaction per row. (The snippet shows the format only; a real file needs at least two charges per merchant, so cover two or three months.)

```csv
Date,Description,Amount
2026-11-01,FITGYM MEMBERSHIP,-34.99
2026-11-05,STREAMFLIX.COM,-10.99
2026-11-24,CALMLY TRIAL,0.00
2026-11-27,SALARY ACME LTD,3420.00
```

- **Amount:** negative means money spent, positive means money in (salary and pensions are never counted as subscriptions).
- **Date:** `YYYY-MM-DD` or `DD/MM/YYYY`.
- **Detection:** a merchant needs at least 2 charges of a similar amount at a regular interval (weekly, monthly, quarterly or yearly).
- **Free trials:** a £0.00 row whose description contains `TRIAL` (add `7D` for a 7-day trial; the default is 14 days).
- **Agent-cancellable:** StreamFlix, FitGym and Calmly charges are matched to our demo sites.

**Five ready-made statements** (three months each, all fictional). Download one and upload it:

| Statement | Who | Detected |
|---|---|---|
| [statement_family_patel.csv](data/samples/statement_family_patel.csv) | NHS-salary family: Netflix, Disney+, Sky, NOW TV, YouTube Family, a weekly Gousto box, FitGym and a Calmly trial ending this week | 10 subscriptions, £359.88/mo; agent cancels FitGym + Calmly |
| [statement_freelancer_sofia.csv](data/samples/statement_freelancer_sofia.csv) | Freelance designer paying for her tool stack: Canva, Figma, Notion, Adobe, Dropbox, LinkedIn Premium, plus StreamFlix and a Calmly trial | 9 subscriptions, £123.91/mo; agent cancels StreamFlix + Calmly |
| [statement_retired_george.csv](data/samples/statement_retired_george.csv) | Retiree on the state pension: National Trust, the Telegraph, Saga Magazine, BritBox, weekly milk delivery, FitGym, StreamFlix | 8 subscriptions, £113.92/mo; agent cancels FitGym + StreamFlix |
| [statement_student_maya.csv](data/samples/statement_student_maya.csv) | Student on a maintenance loan: student Spotify and Prime, Chegg, 99p iCloud, StreamFlix and a Calmly trial | 6 subscriptions, £48.40/mo; agent cancels StreamFlix + Calmly |
| [statement_young_pro_james.csv](data/samples/statement_young_pro_james.csv) | Young professional: weekly HelloFresh, FitGym, ChatGPT Plus, Strava, Audible, Xbox Game Pass, Netflix, StreamFlix | 9 subscriptions, £244.89/mo; agent cancels FitGym + StreamFlix |

## How we use our sponsors' tech

### H Company Agents API: the agents that do the cancelling

| What | How we use it | Where |
|---|---|---|
| **Custom registered agent** `subscription-canceller` | Our own catalog agent: `holo4-27b`, a visual web environment (1280×800), skills `h/answering` + `h/planning`, dark-pattern instructions and the user's policy. Created or updated idempotently with `POST /agents` or `PUT /agents/{name}`. | [`agent_spec.py` → `agent_spec()`](backend/app/agent_spec.py#L70), [`INSTRUCTIONS`](backend/app/agent_spec.py#L4); [`h_client.py` → `upsert_agent()`](backend/app/h_client.py#L61); [`scripts/setup_h.py` → `main()`](scripts/setup_h.py#L15) |
| **Our own agent loop over the raw REST API** (no SDK) | Create the session (`POST /sessions` with an `Idempotency-Key` and a per-site `start_url` override), long-poll `GET /sessions/{id}/changes`, turn every event into a live UI step over SSE, and stop on completion | [`runner.py` → `run_cancellation()`](backend/app/runner.py#L42), [`session_body()`](backend/app/runner.py#L29); [`h_client.py` → `create_session()`](backend/app/h_client.py#L25), [`changes()`](backend/app/h_client.py#L32); [`events.py` → `normalize()`](backend/app/events.py) |
| **Tool results with dedupe** | Each `pending_tool_calls` entry is answered with `POST /sessions/{id}/tool_results`. H delivers calls at least once, so each `(session_id, call_id)` runs exactly once: an in-flight set plus a SQLite record | [`runner.py` → `_serve_tool()`](backend/app/runner.py#L112); [`h_client.py` → `post_tool_result()`](backend/app/h_client.py#L37); [`store.py` → `get_tool_result()` / `save_tool_result()`](backend/app/store.py#L65) |
| **3 custom tools** | `get_subscription_context` (account and cancellation policy), `ask_user` (human approval for any fee: a pop-up plus spoken question; no answer in 90 s means *no*; answers stored so a repeat call never asks twice), `log_cancellation` (saves the site's confirmation as proof) | Schemas: [`agent_spec.py` → `TOOLS`](backend/app/agent_spec.py#L18). Code: [`tools.py` → `ToolBox.get_subscription_context()`](backend/app/tools.py#L25), [`ask_user()`](backend/app/tools.py#L42), [`log_cancellation()`](backend/app/tools.py#L56). UI side: [`main.py` → `ask_user_ui()`](backend/app/main.py#L125), [`answer_approval()`](backend/app/main.py#L146) |
| **H Vault for logins** | One vault item per site, matched by hostname and bound to the agent's web environment. The agent fills logins with `list_secrets` / `fill_secret_at`, so passwords never reach our app at runtime, our logs or the model. The UI shows "Fill from H Vault (value hidden)". | [`scripts/setup_h.py` → `main()`](scripts/setup_h.py#L15); [`h_client.py` → `create_vault()`, `create_vault_item()`](backend/app/h_client.py#L68); [`agent_spec.py` (`vault_id` on the environment)](backend/app/agent_spec.py#L77) |
| **`answer_format` structured output** | A JSON Schema forces a typed final answer: `cancelled`, `confirmation_code`, `confirmation_text`, `offers_declined`, `fee_paid_gbp`, `summary`. The dashboard draws the result card and stamp straight from it. | [`agent_spec.py` → `ANSWER_FORMAT`](backend/app/agent_spec.py#L48) |
| **H Schedules: auto-cancel before a trial ends** | A one-shot cron schedule (`repeats: 1`) for 09:00 the day before the trial ends. "Run it now" uses `POST /schedules/{id}/trigger` and attaches to the returned session. A watcher polls `GET /schedules/{id}/runs` to serve our tools for real cron fires. Cancelling or pressing Undo deletes the schedule. | [`main.py` → `schedule_create()`](backend/app/main.py#L241), [`schedule_run_now()`](backend/app/main.py#L262), [`schedule_delete()`](backend/app/main.py#L275), [`_watch_schedules()`](backend/app/main.py#L280), [`_fire_time()`](backend/app/main.py#L200); [`h_client.py` → `create_schedule()`, `schedule_runs()`, `trigger_schedule()`](backend/app/h_client.py#L89) |
| **3 parallel cloud browsers** | "Cancel all 3" starts three sessions at once, capped at the org's concurrency of 3 with a semaphore, plus one live run per site | [`main.py` → `_sem`](backend/app/main.py#L156), [`_start()`](backend/app/main.py#L184), [`_run()`](backend/app/main.py#L170) |
| **Live observations + Agent View links** | Each card's live screen is the agent's own `observation_event` screenshot. Our backend fetches it, so the key stays server-side. Every card links to the session's H Agent View. | [`main.py` → `shot()`](backend/app/main.py#L441); [`runner.py` (`agent_view_url`)](backend/app/runner.py#L62); [`frontend/app.js`](frontend/app.js#L249) |
| *Tested, off in demo:* agent memory | `memory.namespace`: the agent saves each site's cancel path and reuses it (FitGym went from 21 to 18 steps, no time saved) | [`agent_spec.py` → `MEMORY_INSTRUCTIONS`](backend/app/agent_spec.py#L63); `scripts/setup_h.py --memory` |

### ElevenLabs: talk to it, and it talks back

| What | How we use it | Where |
|---|---|---|
| **Speech-to-Text (Scribe)** | Click **Speak** and say "cancel my gym" or "cancel everything". The browser records audio, our backend sends it to ElevenLabs Scribe, and the transcript is parsed into a command that starts the matching agents. | [`voice.py` → `transcribe()`](backend/app/voice.py#L39), [`parse_command()`](backend/app/voice.py#L23); [`main.py` → `voice_listen()`](backend/app/main.py#L419), [`_voice_act()`](backend/app/main.py#L402); [`frontend/voice.js` → `listenEleven()`](frontend/voice.js#L37) |
| **Text-to-Speech** | Reads aloud the agent's fee question and every result ("FitGym is cancelled"). Lines are **queued**, so three parallel agents never talk over each other. Events replayed after a page reload are never spoken again. | [`voice.py` → `tts()`](backend/app/voice.py#L48); [`main.py` → `voice_say()`](backend/app/main.py#L430); [`frontend/voice.js` → `speak` queue / `sayEleven()`](frontend/voice.js#L17); callers [`showApproval()`](frontend/app.js#L177), [`finish()`](frontend/app.js#L146) |
| **Fallback to browser speech** | Without an ElevenLabs key, or if a request fails, the browser's Web Speech API listens and speaks instead, so the voice button always works | [`frontend/voice.js` → `listenBrowser()`](frontend/voice.js#L54), [`sayBrowser()`](frontend/voice.js#L11) |
| **Demo video voiceover** | The submission video's narration is generated with ElevenLabs text-to-speech, timed to the recorded run | [`scripts/make_voiceover.py`](scripts/make_voiceover.py) |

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

## Roadmap: from hackathon to real use

- **Real statements:** replace CSV upload with Open Banking (AISP) account feeds for continuous detection, and scan receipt emails to catch trials before the first charge.
- **More sites:** a site is a catalog entry (URL, plan, merchant pattern) plus a vault item. The agent and its dark-pattern policy are generic. We'd use H agent memory and Schedules' completion probes to learn and verify each new site's flow.
- **Trust:** keep the human approval step for anything involving money, and store the confirmation code and session trace as evidence if a merchant keeps charging.
- **Next: incident.io.** Agent failures and timeouts automatically open an incident, with the session's Agent View link and last screenshot attached, so a broken site flow gets triaged like any production outage.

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

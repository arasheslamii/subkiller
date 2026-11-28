# Killswitch: demo script

Live URL: https://web-production-edb89714.up.railway.app. The passcode is in `.env` as `DEMO_PASSCODE`. Open `<url>/?key=<passcode>` once and the browser remembers it for 7 days.

Videos:
- `scripts/out/killswitch-demo.mp4`: the submission video, 1:54, 1080p, with ElevenLabs voiceover.
- `scripts/out/demo-final.mp4`: the silent backup of the same run.

Timings measured across 12 parallel "Cancel all 3" runs today, all successful:

| Moment after you start the agents | Typical time |
|---|---|
| Cloud browsers booted, agents logging in via H Vault | 25 to 40 s |
| Calmly cancelled | 63 to 75 s |
| FitGym fee pop-up appears | 80 to 100 s |
| StreamFlix cancelled | 80 to 100 s |
| FitGym cancelled, all three done | 100 to 122 s |

## 10 minutes before you go on

1. Open the live URL with `?key=…` in Chrome, full screen. At 1200 to 1500 px wide the three agent cards sit in one row.
2. Keep **only this one tab** open on the cloud URL. Every tab shares the same data, so a Reset anywhere clears the receipt for everyone.
3. Press **Reset**. The receipt should say "Drop in a bank statement".
4. Click **Speak** once and allow the microphone, then click again. This sets the permission now, not on stage.
5. Volume up: ElevenLabs speaks the fee question and the results.
6. Make sure nothing else is using H browser slots: localhost must not be running cancellations. Ask Claude to clean up leftover sessions, which leaves 3 of 3 slots free.
7. Have `scripts/out/killswitch-demo.mp4` open and paused in a second window.

## The 2-minute flow

Start the agents early (around 0:20) and explain FIND and REMIND while the cloud browsers boot.

| Time | You do | You say |
|---|---|---|
| 0:00 | Nothing yet | "Companies make cancelling hard on purpose: hidden links, guilt trips, 'are you sure?', fees. Killswitch fights back. It finds your subscriptions, reminds you before you're charged, and sends AI agents to cancel them." |
| 0:10 | Click **Use the sample statement** | "Three months of bank transactions. Nine subscriptions, £266.86 a month, and a free trial that converts tomorrow." |
| 0:20 | Click **Speak** and say **"Cancel everything."** (noisy room: press **Cancel all 3 at once**) | (The agent replies "Cancelling everything the agent can reach.") |
| 0:25 | Point at the receipt | "While the browsers boot: this is the reminder. Next charge dates, the trial alert, and 'Auto-cancel before the trial ends', which is an H Schedule that cancels the day before renewal even with this laptop closed. The ones marked Manual are sites the agent doesn't support yet." |
| 0:55 | Point at the cards | Pick from the lines below, matching what's on screen. |
| ~1:45 | Fee pop-up appears and is spoken | "The one thing an agent shouldn't decide alone is money. FitGym wants £15, so the agent stopped and asked me. If I don't answer, it won't pay." Click the green **"Yes, accept the £15…"** button. |
| ~2:00 | Stamps and confetti; total drops to £210.89, "Saved £55.97/mo" | "Three dark-pattern sites, cancelled in parallel in about two minutes. Every offer declined, every confirmation code saved. All on H's Agents API: our own agent, custom tools, the vault, parallel cloud browsers and Schedules." |

Narration lines for 0:55 to 1:45:

- Green "Fill from H Vault (value hidden)": "They log in from H's vault. The password never reaches our app or the model."
- Calmly sad-face pop-up: "Calmly guilt-trips you about your streak and pre-selects 'pause instead'. The agent picks the tiny 'end my trial anyway'."
- StreamFlix offer page: "StreamFlix hides cancel under a giant Upgrade button, then a 50%-off countdown. Declined."
- FitGym help page: "FitGym doesn't put cancel on the membership page at all. It's in a FAQ in the footer, and the agent found it."
- Progress chips ticking over: "Each card shows where the agent is: logging in, finding cancel, declining offers, confirmed."
- First stamp (Calmly, around 1:10): "First one down. That code is the site's own confirmation, saved as proof."

## If something goes wrong

| What you see | What to do |
|---|---|
| Voice doesn't catch it | Press **Cancel all 3 at once**. Don't retry voice on stage. |
| A card stays on "Waiting for a free browser" | Another session holds an H slot. Narrate the other cards; after 30 s with none started, play the video. |
| A card ends red ("couldn't finish") or amber ("Not cancelled") | "Real websites fight back. Here's the trace." Click **Agent View**, or press **Cancel** on that row again. The others still land. |
| Fee pop-up timed out | "No answer means it won't pay. That's the safe default." Press **Cancel** on FitGym to rerun it if there's time. |
| Live URL down | Run `cd backend && ../.venv/bin/uvicorn app.main:app --port 8000`, then open `http://localhost:8000/?key=<passcode>`. |
| A mock site is down | Run `.venv/bin/python scripts/deploy_sites.py` then `.venv/bin/python scripts/setup_h.py` (about 1 minute). |
| No internet | Play `scripts/out/killswitch-demo.mp4`. |
| Old run still showing | Press **Reset**. |

## Q&A: crisp answers

**Why mock sites?**
We can't cancel real accounts live on stage, and real sites change daily. Each mock packs the dark patterns real services use: hidden links, guilt trips, fake countdowns, pre-selected "pause", decoy buttons, fees. The agent isn't scripted for them. It gets one generic policy and finds its own way. Adding a real site is a catalog entry plus a vault item.

**Is it really computer use?**
Yes. Each card is a fresh H cloud browser driven by `holo4-27b` from screenshots: it clicks, types, scrolls and reads. The images on the cards are the agent's own observations. Nothing calls a site API, and none of these sites has a cancel API.

**How reliable is it?**
12 out of 12 parallel "Cancel all 3" runs today, so 36 cancellations, with 7 of those runs on the public cloud URL. A typical run is 100 to 120 s for all three. We run our own agent loop over the raw API with:
- idempotent session creation
- de-duplicated tool calls (H delivers them at least once)
- a 3-session cap
- "one live run per site"

The agent may only claim success with the site's confirmation code.

**What stops it doing something bad?**
- A written policy, delivered through our `get_subscription_context` tool: decline every offer, never pay without asking.
- Any fee goes to `ask_user`, a human approval pop-up, and no answer in 90 s means *no*.
- Passwords live in H's vault, never in our app, our logs or the model's context.
- The live app is passcode-protected on every API route.

**What does it cost?**
- **Per cancellation:** 12 to 23 agent steps, roughly 165k to 350k input tokens (about two thirds served from cache) and 2k to 4k output tokens on `holo4-27b`. That's under 2 minutes of cloud browser time.
- **Platform cost:** the backend is one small always-on container.
- **Detection:** deterministic, so it costs nothing.

**How does it scale?**
- Sessions are independent, so parallelism is limited only by the H org's concurrency (3 on our plan). The backend queues the rest with a semaphore.
- Schedules spread cancellations over time, because each trial fires the day before it converts.
- Supporting more sites is configuration, not code.

**Why voice?**
"Cancel my gym" is the natural way to ask. Hearing the fee question means you can approve without watching the screen. ElevenLabs Scribe handles speech-to-text, ElevenLabs reads the questions and results aloud, and the browser's own speech is the fallback.

**What's next?**
- Open Banking feeds instead of CSV upload, and email scanning to catch trials before the first charge.
- More real sites, using H agent memory to remember each site's cancel path. We tested it: the step count dropped and the timing stayed the same.
- Schedules' completion probes to verify every cancellation.
- Keeping the confirmation code and session trace as evidence if a merchant keeps charging.

**What did you build versus what H provides?**
- **H provides** the model, the cloud browsers, the vault, sessions and schedules.
- **We built:**
  - the agent spec and dark-pattern policy, plus the three custom tools
  - our agent loop that serves those tools, and the schedule watcher
  - subscription detection, the dashboard, voice and the passcode gate
  - three dark-pattern sites and the test and recording tooling

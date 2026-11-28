# Killswitch: demo script

Live URL: https://web-production-edb89714.up.railway.app. The passcode is in `.env` as `DEMO_PASSCODE`. Open `<url>/?key=<passcode>` once and the browser remembers it for 7 days.

Measured timings from the test runs today (9 parallel "Cancel all 3" runs, cloud and local):

| Moment after you start the agents | Typical time |
|---|---|
| Cloud browsers booted, agents logging in via H Vault | 25 to 40 s |
| Calmly cancelled | 63 to 75 s |
| FitGym asks about the £15 fee | 80 to 95 s |
| StreamFlix cancelled | 80 to 100 s |
| FitGym cancelled, all three done | 100 to 117 s |

## 10 minutes before you go on

1. Open the live URL with `?key=…` in Chrome, full screen. At 1440 px the new desk shows two cards per row, so Calmly sits below the fold. Try zooming out (80–90%) during rehearsal to get all three on screen, or scroll down to it when it lands its stamp.
2. Press **Reset**. The receipt should say "Drop in a bank statement".
3. Click **Speak** once and allow the microphone, then click it again to stop. This sets the permission now, not on stage.
4. Turn the laptop volume up. The agent speaks the fee question and the results through ElevenLabs.
5. Make sure the local backend is **not** running cancellations. Cloud and local share the 3-browser H limit, so only one of them should run agents during the demo.
6. Open the backup video `scripts/out/demo-final.mp4` in a second window and leave it paused.
7. Optional: in a terminal, run `cd backend && ../.venv/bin/uvicorn app.main:app --port 8000` so localhost is ready as a backup.

## The 2-minute pitch

The trick is to start the agents early (around 0:20) and explain FIND and REMIND while the cloud browsers boot.

**0:00 to 0:10: hook** (nothing clicked yet)

> "Signing up takes one click. Cancelling takes a hidden link, three 'are you sure?' screens, a guilt trip and a fee. Killswitch finds every subscription you pay for, reminds you before you're charged, and sends computer-use agents to cancel them for you."

**0:10: FIND.** Click **Use the sample statement**.

> "This is three months of a real-looking bank statement: 228 transactions. We found nine recurring charges, £266.86 a month, and a free trial that converts tomorrow."

**0:20: CANCEL.** Click **Speak** and say clearly: **"Cancel everything."**

The bubble shows the transcript, and the agent says "Cancelling everything the agent can reach." Three cards appear on the right.

If the room is noisy, press **Cancel all 3 at once** instead and don't mention voice.

**0:25 to 0:55: REMIND, while the browsers boot.** Point at the receipt.

> "While those start: the receipt is the reminder. Next charge dates, the trial alert, and for trials you can tell the agent to cancel automatically the day before it renews. That's an H Schedule, so it runs in the cloud even when this laptop is closed. The six greyed-out ones are marked Manual: we only put a Cancel button where an agent can actually do it."

**0:55 to 1:40: narrate the agents.** Pick whichever lines match what's on screen.

- Green "Fill from H Vault (value hidden)" line: "They log in from H's vault. The password never touches our app or the model."
- Calmly shows the sad-face pop-up: "Calmly guilt-trips you about your streak and offers to pause instead. The agent picks the tiny 'end my trial anyway'."
- StreamFlix offer page: "StreamFlix hides the cancel link under a giant Upgrade button, then throws a 50%-off offer with a countdown. Declined."
- FitGym: "FitGym doesn't put cancel on the membership page at all. It's in a FAQ answer in the footer. The agent found it."
- Calmly gets its red stamp first (around 1:05 to 1:15 in the pitch): "First one down. The stamp shows the confirmation code the site gave us, saved as proof."

**About 1:45: the money question.** You'll hear it spoken, and a pop-up covers the screen with a countdown ring: *"FitGym agent needs your decision. FitGym requires a £15.00 early termination fee…"*

> "Here's the one thing an agent shouldn't decide alone: money. Our policy says no fees without asking me, so it stopped and asked."

Click the green **"Yes, accept the £15.00 fee…"** button. The agent writes the wording itself; approve options are green and refuse options red. You have 90 seconds (the ring counts down). If nobody answers, the agent does **not** pay and stops. That's the safe default, so say so if it happens.

**About 2:00: payoff.** Each card's step chips tick through to Confirmed and a big CANCELLED stamp slams onto its browser. When the last one lands, confetti, and the total counts down from £266.86 to £210.89 with "Saved £55.97/mo".

> "Three dark-pattern sites, cancelled in parallel in about two minutes, every retention offer declined, proof saved, and you're £55.97 a month better off. All of it runs on the H Agents API: our own agent with custom tools, the vault for logins, three cloud browsers at once, and Schedules for the trial."

## If something goes wrong

| What you see | What to do |
|---|---|
| Voice bubble says "Didn't catch that", or nothing happens | Press **Cancel all 3 at once**. Don't retry voice on stage. |
| A card sits on "Waiting for a free browser" | Something else holds an H browser slot, probably localhost or a stray run. Carry on narrating the other two cards. If none have started after 30 s, switch to the backup video. |
| One card ends red ("The agent couldn't finish") or amber ("Not cancelled") | "Real websites fight back. Here's the trace." Click **Agent View** on that card, or press **Cancel** on that row again. The other two still land. |
| You missed the fee question (pop-up timed out, amber result "Not cancelled") | "It didn't get an answer, so it refused to pay. That's the safe default." Press **Cancel** on FitGym to rerun it if there's time. |
| Live URL won't load, or shows errors | Switch to localhost: `cd backend && ../.venv/bin/uvicorn app.main:app --port 8000`, then open `http://localhost:8000/?key=<passcode>`. Same app, same agents. |
| A mock site is down | The sites are on Vercel. Run `.venv/bin/python scripts/deploy_sites.py` then `.venv/bin/python scripts/setup_h.py` (about 1 minute). |
| No internet at all | Play `scripts/out/demo-final.mp4` and narrate the same lines over it. |
| Page shows an old run | Press **Reset**. It clears runs, stamps and schedules. |

## Likely judge questions

- **"Is this real computer use?"** Yes. Each card is a fresh cloud browser driven by H's `holo4-27b` agent, seeing screenshots and clicking. The live screenshots on the card are the agent's own observations from the H API. The sites are our mock dark-pattern sites, because we can't cancel real accounts on stage.
- **"Why not just call an API?"** These companies don't offer a cancel API. That's the point. The only interface is a UI designed to stop you, which is exactly what only a computer-use agent can get through.
- **"How do you stop it doing something dumb?"** A written policy is passed through our `get_subscription_context` tool. Any fee goes through `ask_user` to a human, with a 90-second timeout that defaults to *no*. The agent can only claim success with a confirmation code from the site, logged through `log_cancellation`.
- **"What did you build vs. what's H?"** H provides the agent model, the cloud browsers, the vault, schedules and sessions. We built the custom agent spec and policy, the three custom tools, our own agent loop that serves them (long-polling `changes`, posting `tool_results`), subscription detection, the dashboard, the voice layer and the mock sites.
- **"Memory?"** We tried H agent memory: the agent saves each site's cancel path and reuses it. It cut steps from 21 to 18 but saved no time, so it's off in the demo build.

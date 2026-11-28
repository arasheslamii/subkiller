"""Turn a recorded demo run into the submission video: title card, ElevenLabs voiceover timed to the run,
the slow middle sped up (labelled on screen), end card, 1080p H.264.

Usage: .venv/bin/python scripts/make_voiceover.py VIDEO --click 9.2 --calmly 71 --approve 95 --done 112 [--out killswitch-demo.mp4]
  --click   seconds into VIDEO when "Cancel all" was pressed
  --calmly / --approve / --done   seconds after the click: Calmly cancelled / fee approved / all finished
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument("video")
ap.add_argument("--click", type=float, required=True)
ap.add_argument("--calmly", type=float, required=True)
ap.add_argument("--approve", type=float, required=True)
ap.add_argument("--done", type=float, required=True)
ap.add_argument("--speed", type=float, default=1.6)
ap.add_argument("--out", default=str(ROOT / "scripts" / "out" / "killswitch-demo.mp4"))
ap.add_argument("--voice", default="JBFqnCBsd6RMkjVDRZzb")
args = ap.parse_args()

KEY = dotenv_values(ROOT / ".env").get("ELEVENLABS_API_KEY")
TMP = Path(tempfile.mkdtemp(prefix="ksvo-", dir=ROOT / "scripts" / "out"))
TITLE, W, H, FPS = 4.0, 1920, 1080, 30
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def dur(path) -> float:
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]))


def ff(*a):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *map(str, a)], check=True)


# ---------- cards ----------
CARD = """<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Geist:wght@500;700;800&display=swap" rel="stylesheet"><style>
html,body{margin:0;width:1920px;height:1080px;background:radial-gradient(1200px 700px at 50% 35%,#0f2a1f,#08090c 70%);color:#fff;
font-family:Geist,system-ui,sans-serif;display:grid;place-items:center;text-align:center}
.mark{width:140px;height:140px;border-radius:34px;background:#22E58A;display:grid;place-items:center;margin:0 auto 40px;box-shadow:0 0 90px rgba(34,229,138,.45)}
h1{font-size:150px;font-weight:800;letter-spacing:-.04em;margin:0}
p{font-size:46px;color:#B9C2CF;margin:18px 0 0;font-weight:500}
small{display:block;margin-top:70px;font-size:34px;color:#7CF5C0;font-weight:500}</style></head><body><div>
<div class="mark"><svg viewBox="0 0 24 24" width="76" height="76" fill="none" stroke="#06120c" stroke-width="2.6" stroke-linecap="round"><path d="M12 3v8"/><path d="M6.3 6.8a8 8 0 1 0 11.4 0"/></svg></div>
<h1>Killswitch</h1><p>Your subscriptions, cancelled by AI agents that fight back.</p>__EXTRA__</div></body></html>"""
from playwright.sync_api import sync_playwright  # noqa: E402

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    pg = b.new_page(viewport={"width": W, "height": H})
    for name, extra in [("title", ""), ("end", "<small>Built on H Company Agents API + ElevenLabs</small>")]:
        pg.set_content(CARD.replace("__EXTRA__", extra), wait_until="networkidle")
        pg.screenshot(path=str(TMP / f"{name}.png"))
    b.close()

# ---------- timeline (input video time -> output time) ----------
C = args.click
s1, s2, k = C + 6, C + args.approve - 6 - 3, args.speed  # speed up from just after the click until just before the fee pop-up
src_len = dur(args.video)
main_len = s1 + (s2 - s1) / k + (src_len - s2)


def at(t_in: float) -> float:
    if t_in <= s1:
        t = t_in
    elif t_in <= s2:
        t = s1 + (t_in - s1) / k
    else:
        t = s1 + (s2 - s1) / k + (t_in - s2)
    return TITLE + t


LINES = [
    (0.6, "Companies make cancelling hard on purpose. Killswitch fights back."),
    (at(1.0), "Drop in a bank statement. Killswitch finds nine subscriptions, two hundred and sixty-six pounds a month, and a free trial that renews tomorrow."),
    (at(C + 0.5), "One click sends three AI agents, each driving its own real cloud browser, on H Company's Agents API."),
    (at(C + 26), "They sign in with passwords from H's vault. The model never sees them."),
    (at(C + 38), "Then they hunt for the exit. StreamFlix hides cancel under a giant upgrade button. FitGym buries it in a help page. Calmly guilt-trips you, and pre-selects pause instead."),
    (at(C + 58), "Every retention offer gets declined. The half-price deal. The free freeze. Remind me tomorrow."),
    (at(C + args.calmly + 0.5), "Calmly, cancelled. The confirmation code is saved as proof."),
    (at(C + args.approve - 6 + 0.3), "One thing an agent shouldn't decide alone is money. FitGym wants a fifteen pound fee, so the agent stops and asks me. If I don't answer, it won't pay."),
    (at(C + args.done + 0.5), "All three cancelled, in parallel, in about two minutes. Fifty-six pounds a month, back in my pocket."),
    (None, "And for free trials, Killswitch can schedule an agent to cancel the day before you're charged."),
    ("end", "Killswitch. Built on H Company's Agents API, and ElevenLabs."),
]

clips = []
with httpx.Client(timeout=60) as c:
    for i, (_, text) in enumerate(LINES):
        r = c.post(f"https://api.elevenlabs.io/v1/text-to-speech/{args.voice}", headers={"xi-api-key": KEY},
                   params={"output_format": "mp3_44100_128"},
                   json={"text": text, "model_id": "eleven_multilingual_v2", "voice_settings": {"stability": 0.5, "similarity_boost": 0.8}})
        r.raise_for_status()
        f = TMP / f"vo{i:02d}.mp3"; f.write_bytes(r.content); clips.append((f, dur(f)))

placed, cursor = [], 0.0
end_start = None
for i, ((want, text), (f, d)) in enumerate(zip(LINES, clips)):
    if want == "end":
        end_start = max(TITLE + main_len, cursor + 0.4)
        want = end_start + 0.5
    elif want is None:
        want = cursor + 0.4
    start = max(want, cursor + 0.25)
    if start - want > 0.8:
        print(f"  note: line {i} starts {start - want:.1f}s late: {text[:50]}…")
    placed.append((f, start, d)); cursor = start + d
end_len = max(5.0, cursor + 1.2 - end_start)
total = end_start + end_len
print(f"main {main_len:.1f}s, end card {end_len:.1f}s, total {total:.1f}s")
for f, s, d in placed:
    print(f"  {s:6.1f}-{s + d:6.1f}  {f.name}")

# ---------- video ----------
pad = f"scale=-2:{H},pad={W}:{H}:(ow-iw)/2:0:color=0x0B0D10,fps={FPS},format=yuv420p"
label = (f"drawtext=fontfile={FONT}:text='1.6x speed':x=w-tw-36:y=h-th-28:fontsize=30:fontcolor=white@0.85:"
         f"box=1:boxcolor=black@0.55:boxborderw=12")
vf = (f"[0:v]trim=0:{s1},setpts=PTS-STARTPTS,{pad}[a];"
      f"[0:v]trim={s1}:{s2},setpts=(PTS-STARTPTS)/{k},{pad},{label}[b];"
      f"[0:v]trim={s2},setpts=PTS-STARTPTS,{pad}[c];"
      f"[1:v]{pad.replace('scale=-2:1080,', 'scale=1920:1080,')}[t];[2:v]{pad.replace('scale=-2:1080,', 'scale=1920:1080,')}[e];"
      f"[t][a][b][c][e]concat=n=5:v=1:a=0[v]")
aud_in, mix = [], []
for i, (f, s, d) in enumerate(placed):
    aud_in += ["-i", f]
    mix.append(f"[{3 + i}:a]adelay={int(s * 1000)}|{int(s * 1000)},aformat=channel_layouts=stereo[a{i}]")
af = ";".join(mix) + ";" + "".join(f"[a{i}]" for i in range(len(placed))) + f"amix=inputs={len(placed)}:normalize=0,apad,atrim=0:{total}[au]"
out = Path(args.out)
ff("-i", args.video, "-loop", 1, "-t", TITLE, "-i", TMP / "title.png", "-loop", 1, "-t", end_len, "-i", TMP / "end.png", *aud_in,
   "-filter_complex", vf + ";" + af, "-map", "[v]", "-map", "[au]", "-c:v", "libx264", "-preset", "medium", "-crf", 21,
   "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-t", total, out)
print("wrote", out, f"{out.stat().st_size / 1e6:.1f} MB", f"{dur(out):.1f}s")
print(json.dumps({"tmp": str(TMP)}))

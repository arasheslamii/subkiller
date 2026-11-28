"""Record a backup demo video of the full flow through the real UI (needs the backend on :8000).

Reset -> sample statement -> "Cancel all" (3 agents in parallel) -> approve the FitGym fee -> stamps.
Writes scripts/out/demo-<time>.webm (and .mp4 if ffmpeg exists).

Usage: .venv/bin/python scripts/record_demo.py [--approve-after 5] [--url http://localhost:8000/]
"""
import argparse
import shutil
import subprocess
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "scripts" / "out"

ap = argparse.ArgumentParser()
ap.add_argument("--url", default="http://localhost:8000/")
ap.add_argument("--approve-after", type=float, default=5.0, help="seconds to leave the approval card on screen")
ap.add_argument("--max-wait", type=int, default=420)
ap.add_argument("--key", help="demo passcode (default: DEMO_PASSCODE from .env)")
ap.add_argument("--voice", help="WAV file fed to Chrome as the microphone; start the runs by voice instead of the button")
args = ap.parse_args()
if not args.key:
    from dotenv import dotenv_values
    args.key = dotenv_values(ROOT / ".env").get("DEMO_PASSCODE")

OUT.mkdir(parents=True, exist_ok=True)
stamp = time.strftime("%H%M")
with sync_playwright() as p:
    flags = ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
             f"--use-file-for-fake-audio-capture={Path(args.voice).resolve()}", "--autoplay-policy=no-user-gesture-required"] if args.voice else []
    b = p.chromium.launch(channel="chrome", args=flags)
    ctx = b.new_context(viewport={"width": 1440, "height": 900}, record_video_dir=str(OUT / "video_tmp"),
                        record_video_size={"width": 1440, "height": 900})
    pg = ctx.new_page()
    said, errs = [], []
    pg.on("pageerror", lambda e: errs.append(f"pageerror: {e}"))
    pg.on("console", lambda m: m.type == "error" and errs.append(f"console: {m.text} @ {m.location.get('url', '')}"))
    pg.on("response", lambda r: "/api/voice/" in r.url and said.append(f"{r.request.method} {r.url.split('/api/voice/')[1][:70]} -> {r.status}"))
    pg.goto(args.url + (f"?key={args.key}" if args.key else ""))
    time.sleep(1)
    pg.click("#btn-reset")
    time.sleep(2.5)
    pg.click("#btn-sample")
    time.sleep(4)
    if args.voice:
        pg.click("#btn-voice"); time.sleep(4.5); pg.click("#btn-voice")  # record, then send to ElevenLabs STT
        pg.wait_for_selector("#voice-bubble:not([hidden])", timeout=30000)
        print("voice bubble:", pg.inner_text("#voice-bubble").replace("\n", " | "))
    else:
        pg.click("#btn-cancel-all")
    time.sleep(1); pg.evaluate("window.scrollTo(0, 0)")
    t0, approved_at, seen, ever_live = time.time(), None, None, False
    while time.time() - t0 < args.max_wait:
        btn = pg.query_selector(".approval:not([hidden]) .approval-opts .btn:not([disabled])")
        if btn and not seen:
            seen = time.time()
        if btn and seen and time.time() - seen >= args.approve_after:
            pg.evaluate("window.scrollTo(0, 0)"); time.sleep(0.3)
            btn.click(); approved_at = time.time(); seen = None
            print(f"approved fee at {approved_at - t0:.0f}s")
        live = pg.query_selector_all(".run.live")
        ever_live = ever_live or bool(live)
        if ever_live and not live:  # only stop once our runs actually started and then all ended
            break
        time.sleep(1)
    print(f"all runs finished after {time.time() - t0:.0f}s:",
          [c.inner_text().split("\n")[0] for c in pg.query_selector_all(".run-title")])
    time.sleep(6)  # hold on the stamps / savings
    pg.evaluate("window.scrollTo(0, 0)")
    time.sleep(2)
    print("console errors:", errs or "none")
    if said:
        print("voice calls:", *said, sep="\n  ")
    video = pg.video.path()
    ctx.close(); b.close()

dst = OUT / f"demo-{stamp}.webm"
shutil.move(video, dst)
shutil.rmtree(OUT / "video_tmp", ignore_errors=True)
print("video:", dst)
if shutil.which("ffmpeg"):
    mp4 = dst.with_suffix(".mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(dst), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23", str(mp4)])
    print("video:", mp4)

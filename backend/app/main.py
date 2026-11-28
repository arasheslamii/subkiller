"""Subscription Killer backend: FIND (CSV) → REMIND (dashboard API) → CANCEL (our H agent loop, live over SSE)."""
import asyncio
import hashlib
import hmac
import json
import time
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import catalog, config, detect, store, voice
from .h_client import HClient
from .runner import run_cancellation, session_body

LONDON = ZoneInfo("Europe/London")
from .tools import ToolBox

FRONTEND = config.ROOT / "frontend"
app = FastAPI(title="Subscription Killer")
app.mount("/static", StaticFiles(directory=FRONTEND), name="static")

# ---------------- passcode gate (page + every /api route) ----------------
COOKIE = "sk_pass"


def _token() -> str:
    return hashlib.sha256(("subkiller:" + config.DEMO_PASSCODE).encode()).hexdigest()


def _ok_key(k: str | None) -> bool:
    return bool(k) and hmac.compare_digest(k.strip(), config.DEMO_PASSCODE)


def _authed(request: Request) -> bool:
    if not config.DEMO_PASSCODE:
        return True
    c = request.cookies.get(COOKIE)
    return (bool(c) and hmac.compare_digest(c, _token())) or _ok_key(request.headers.get("x-demo-key"))


def _with_cookie(resp: Response, request: Request) -> Response:
    resp.set_cookie(COOKIE, _token(), max_age=7 * 86400, httponly=True, samesite="lax",
                    secure=request.headers.get("x-forwarded-proto", request.url.scheme) == "https")
    return resp


GATE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Killswitch</title><style>
body{margin:0;min-height:100vh;display:grid;place-items:center;background:#E4E8EE;color:#1B2440;font-family:system-ui,sans-serif}
form{background:#FCFCFA;padding:28px;border-radius:14px;width:min(340px,calc(100vw - 32px));box-shadow:0 18px 40px -24px rgba(27,36,64,.45)}
h1{margin:0 0 6px;font-size:22px}p{margin:0 0 16px;color:#4A5470;font-size:14px}
input{width:100%;box-sizing:border-box;padding:12px;border:1.5px solid #B9C1D0;border-radius:10px;font-size:16px}
button{margin-top:12px;width:100%;padding:12px;border:0;border-radius:10px;background:#1B2440;color:#fff;font-size:16px;font-weight:600;cursor:pointer}
.err{color:#C8102E;font-size:14px;margin-top:10px}</style></head><body>
<form method="post" action="/unlock"><h1>Killswitch</h1><p>Your subscriptions, cancelled by AI agents that fight back.</p><p>Enter the demo passcode.</p>
<input name="key" type="password" autocomplete="current-password" aria-label="Passcode" autofocus required>
<button type="submit">Open the demo</button>__ERR__</form></body></html>"""


@app.middleware("http")
async def gate(request: Request, call_next):
    path = request.url.path
    if config.DEMO_PASSCODE and not path.startswith("/static/") and path != "/unlock":
        if path == "/" and _ok_key(request.query_params.get("key")):
            return _with_cookie(RedirectResponse("/", status_code=303), request)
        if not _authed(request):
            if path.startswith("/api/"):
                return JSONResponse({"detail": "Passcode required"}, status_code=401)
            return HTMLResponse(GATE.replace("__ERR__", ""), status_code=401)
    return await call_next(request)


@app.post("/unlock")
async def unlock(request: Request):
    form = await request.form()
    if not _ok_key(str(form.get("key") or "")):
        return HTMLResponse(GATE.replace("__ERR__", '<div class="err">That passcode is not right.</div>'), status_code=401)
    return _with_cookie(RedirectResponse("/", status_code=303), request)

# ---------------- live event bus (SSE) ----------------
_subscribers: set[asyncio.Queue] = set()
_history: list[dict] = []  # replay for late/reconnecting clients


async def publish(evt: dict):
    evt = {"t": time.time(), **evt}
    _history.append(evt)
    del _history[:-2000]
    for q in list(_subscribers):
        q.put_nowait(evt)


@app.get("/api/events")
async def sse(request: Request, replay: int = 1):
    q: asyncio.Queue = asyncio.Queue()
    _subscribers.add(q)

    async def gen():
        try:
            if replay:
                for e in list(_history):
                    yield f"data: {json.dumps(e)}\n\n"
            while not await request.is_disconnected():
                try:
                    e = await asyncio.wait_for(q.get(), timeout=15)
                    yield f"data: {json.dumps(e)}\n\n"
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            _subscribers.discard(q)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ---------------- ask_user approvals (human in the loop) ----------------
_pending: dict[tuple[str, str], asyncio.Future] = {}


async def ask_user_ui(session_id: str, call_id: str, question: str, options: list) -> str:
    fut = asyncio.get_running_loop().create_future()
    _pending[(session_id, call_id)] = fut
    run = store.rows("SELECT id, service_key FROM runs WHERE session_id=?", session_id)
    await publish({"kind": "approval_request", "session_id": session_id, "call_id": call_id, "question": question,
                   "options": options, "run_id": run[0]["id"] if run else None, "service": run[0]["service_key"] if run else None,
                   "timeout_s": config.ASK_USER_TIMEOUT_S})
    try:
        return await asyncio.wait_for(fut, timeout=config.ASK_USER_TIMEOUT_S)
    except asyncio.TimeoutError:
        await publish({"kind": "approval_resolved", "session_id": session_id, "call_id": call_id, "answer": None, "by": "timeout"})
        raise TimeoutError
    finally:
        _pending.pop((session_id, call_id), None)


class Approval(BaseModel):
    answer: str


@app.post("/api/approvals/{session_id}/{call_id}")
async def answer_approval(session_id: str, call_id: str, body: Approval):
    fut = _pending.get((session_id, call_id))
    if not fut or fut.done():
        raise HTTPException(404, "No pending question")
    fut.set_result(body.answer)
    await publish({"kind": "approval_resolved", "session_id": session_id, "call_id": call_id, "answer": body.answer, "by": "user"})
    return {"ok": True}


# ---------------- cancellations ----------------
_sem = asyncio.Semaphore(config.MAX_PARALLEL)
_active: dict[str, str] = {}  # service_key -> run_id
h = HClient()


def _on_cancelled(key: str, proof: dict):
    loop = asyncio.get_event_loop()
    loop.create_task(publish({"kind": "subscription_cancelled", "service": key, **proof}))
    loop.create_task(_drop_schedule(key))  # nothing left to auto-cancel


toolbox = ToolBox(ask_user_ui, on_cancelled=_on_cancelled)


async def _run(key: str, run_id: str, session_id: str | None = None, origin: str = "manual"):
    try:
        await publish({"kind": "queued", "run_id": run_id, "service": key, "origin": origin})
        if session_id:  # H already created the session (schedule fire): serve it now, it holds a browser slot already
            await run_cancellation(key, h, toolbox, publish, run_id=run_id, session_id=session_id, origin=origin)
        else:
            async with _sem:
                await run_cancellation(key, h, toolbox, publish, run_id=run_id)
    except Exception as ex:
        await publish({"kind": "done", "run_id": run_id, "service": key, "status": "failed", "error": str(ex)[:500]})
    finally:
        _active.pop(key, None)


def _start(key: str) -> str:
    if key in _active:
        return _active[key]
    if not catalog.SERVICES[key]["base_url"]():
        raise HTTPException(400, f"No public URL configured for {key}")
    run_id = uuid.uuid4().hex[:12]
    _active[key] = run_id
    asyncio.get_event_loop().create_task(_run(key, run_id))
    return run_id


# ---------------- auto-cancel before a trial ends (H Schedules) ----------------
_attach_lock = asyncio.Lock()
_attached: set[str] = set()


def _fire_time(trial_ends: str | None) -> datetime:
    """09:00 London the day before the trial ends; if that's already gone, the next 5-minute slot 15+ min out."""
    now = datetime.now(LONDON)
    want = None
    if trial_ends:
        d = date.fromisoformat(trial_ends) - timedelta(days=1)
        want = datetime(d.year, d.month, d.day, 9, 0, tzinfo=LONDON)
    if not want or want < now + timedelta(minutes=10):
        soon = now + timedelta(minutes=15)
        want = soon.replace(second=0, microsecond=0) + timedelta(minutes=(5 - soon.minute % 5) % 5)
    return want


def _attach(key: str, session_id: str, origin: str) -> str:
    _attached.add(session_id)
    run_id = uuid.uuid4().hex[:12]
    _active.setdefault(key, run_id)
    asyncio.get_event_loop().create_task(_run(key, run_id, session_id=session_id, origin=origin))
    return run_id


async def _drop_schedule(key: str):
    row = store.rows("SELECT schedule_id FROM schedules WHERE service_key=?", key)
    if not row:
        return
    try:
        await h.delete_schedule(row[0]["schedule_id"])
    except Exception:
        pass
    store.execute("DELETE FROM schedules WHERE service_key=?", key)
    await publish({"kind": "subscriptions_updated"})


def _sub_for(sub_id: str) -> dict:
    sub = store.rows("SELECT * FROM subscriptions WHERE id=? OR service_key=?", sub_id, sub_id)
    if not sub or not sub[0]["service_key"]:
        raise HTTPException(400, "This subscription isn't supported by the agent yet")
    return sub[0]


@app.post("/api/schedule/{sub_id}")
async def schedule_create(sub_id: str):
    sub = _sub_for(sub_id)
    key = sub["service_key"]
    existing = store.rows("SELECT * FROM schedules WHERE service_key=?", key)
    if existing:
        return existing[0]
    fire = _fire_time(sub["trial_ends"])
    sched = await h.create_schedule({
        "name": f"subscription-killer: auto-cancel {catalog.SERVICES[key]['name']}",
        "description": f"Cancel before the free trial converts (ends {sub['trial_ends'] or 'n/a'})",
        "timing": {"type": "cron", "expression": f"{fire.minute} {fire.hour} {fire.day} {fire.month} *", "timezone": "Europe/London"},
        "repeats": 1,
        "session_request": session_body(key),
    })
    store.execute("INSERT OR REPLACE INTO schedules (service_key, schedule_id, fire_at, created) VALUES (?,?,?,?)",
                  key, sched["id"], fire.isoformat(), time.time())
    await publish({"kind": "subscriptions_updated"})
    return {"service_key": key, "schedule_id": sched["id"], "fire_at": fire.isoformat(), "next_run_times": sched.get("next_run_times")}


@app.post("/api/schedule/{sub_id}/run")
async def schedule_run_now(sub_id: str):
    key = _sub_for(sub_id)["service_key"]
    row = store.rows("SELECT schedule_id FROM schedules WHERE service_key=?", key)
    if not row:
        raise HTTPException(404, "No auto-cancel scheduled for this subscription")
    async with _attach_lock:
        fired = await h.trigger_schedule(row[0]["schedule_id"])
        if fired.get("status") != "created" or not fired.get("session_id"):
            raise HTTPException(409, f"H didn't start a session: {fired.get('status')} {fired.get('error') or ''}".strip())
        return {"run_id": _attach(key, fired["session_id"], "schedule"), "session_id": fired["session_id"], "service": key}


@app.delete("/api/schedule/{sub_id}")
async def schedule_delete(sub_id: str):
    await _drop_schedule(_sub_for(sub_id)["service_key"])
    return {"ok": True}


async def _watch_schedules():
    """Real cron fires happen inside H; pick up their sessions and serve our custom tools for them."""
    while True:
        await asyncio.sleep(30)
        try:
            for row in store.rows("SELECT * FROM schedules"):
                for r in await h.schedule_runs(row["schedule_id"]):
                    sid = r.get("session_id")
                    if r.get("status") != "created" or not sid:
                        continue
                    async with _attach_lock:
                        if sid in _attached or store.rows("SELECT 1 FROM runs WHERE session_id=?", sid):
                            continue
                        _attach(row["service_key"], sid, "schedule")
        except Exception as ex:
            print("schedule watcher:", ex)


@app.post("/api/cancel/{sub_id}")
async def cancel(sub_id: str):
    sub = store.rows("SELECT * FROM subscriptions WHERE id=? OR service_key=?", sub_id, sub_id)
    key = sub[0]["service_key"] if sub else (sub_id if sub_id in catalog.SERVICES else None)
    if not key:
        raise HTTPException(400, "This subscription isn't supported by the agent yet")
    return {"run_id": _start(key), "service": key}


@app.post("/api/cancel-all")
async def cancel_all():
    subs = store.rows("SELECT service_key FROM subscriptions WHERE service_key IS NOT NULL AND status='active'")
    return {"runs": [{"service": s["service_key"], "run_id": _start(s["service_key"])} for s in subs]}


# ---------------- FIND / REMIND ----------------
def _save_subs(subs: list[dict]):
    with store.db() as c:
        c.execute("DELETE FROM subscriptions")
        cancelled = {r["service_key"] for r in c.execute("SELECT service_key FROM cancellations").fetchall()}
        for s in subs:
            status = "cancelled" if s.get("service_key") in cancelled else "active"
            c.execute("INSERT INTO subscriptions (id, merchant, name, category, amount_gbp, frequency, monthly_gbp, last_charge, "
                      "next_charge, is_trial, trial_ends, service_key, status, data) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (s["id"], s["merchant"], s["name"], s["category"], s["amount_gbp"], s["frequency"], s["monthly_gbp"],
                       s["last_charge"], s["next_charge"], int(s["is_trial"]), s["trial_ends"], s.get("service_key"), status, json.dumps(s)))


async def _ingest(text: str):
    try:
        txs = detect.parse_csv(text)
    except ValueError as ex:
        raise HTTPException(400, str(ex))
    subs = detect.detect(txs)
    subs, labeller = await asyncio.to_thread(detect.enrich_with_claude, subs)
    _save_subs(subs)
    await publish({"kind": "subscriptions_updated"})
    return {"transactions": len(txs), "labeller": labeller, **_dashboard()}


@app.post("/api/statement")
async def upload_statement(file: UploadFile):
    return await _ingest((await file.read()).decode("utf-8", errors="replace"))


@app.post("/api/statement/sample")
async def sample_statement():
    return await _ingest((config.DATA_DIR / "sample_statement.csv").read_text())


def _dashboard():
    subs = []
    for r in store.rows("SELECT * FROM subscriptions"):
        d = json.loads(r["data"])
        d["status"] = r["status"]
        proof = store.rows("SELECT * FROM cancellations WHERE service_key=?", r["service_key"]) if r["service_key"] else []
        d["proof"] = proof[0] if proof and r["status"] == "cancelled" else None
        d["active_run"] = _active.get(r["service_key"]) if r["service_key"] else None
        sch = store.rows("SELECT fire_at FROM schedules WHERE service_key=?", r["service_key"]) if r["service_key"] else []
        d["auto_cancel_at"] = sch[0]["fire_at"] if sch and r["status"] == "active" else None
        subs.append(d)
    subs.sort(key=lambda s: (s["status"] == "cancelled", not s["is_trial"], s["next_charge"]))
    active = [s for s in subs if s["status"] == "active"]
    saved = [s for s in subs if s["status"] == "cancelled"]
    return {"subscriptions": subs,
            "total_monthly_gbp": round(sum(s["monthly_gbp"] for s in active), 2),
            "saved_monthly_gbp": round(sum(s["monthly_gbp"] for s in saved), 2),
            "trials_ending_soon": [s["name"] for s in active if s["is_trial"] and s["days_to_next"] <= 7]}


@app.get("/api/subscriptions")
async def subscriptions():
    return _dashboard()


@app.get("/api/runs")
async def runs():
    return store.rows("SELECT * FROM runs ORDER BY started DESC LIMIT 50")


@app.get("/api/config")
async def cfg():
    return {"services": {k: {"name": v["name"], "url": v["base_url"]()} for k, v in catalog.SERVICES.items()},
            "max_parallel": config.MAX_PARALLEL, "agent": config.H_AGENT_NAME, "model": config.H_MODEL,
            "llm_labelling": bool(config.ANTHROPIC_API_KEY), "voice": bool(config.ELEVENLABS_API_KEY),
            "now": time.time()}


@app.post("/api/reset")
async def reset():
    for row in store.rows("SELECT service_key FROM schedules"):
        await _drop_schedule(row["service_key"])
    store.execute("DELETE FROM cancellations")
    store.execute("DELETE FROM subscriptions")
    _history.clear()
    await publish({"kind": "subscriptions_updated"})
    return _dashboard()


# ---------------- voice (ElevenLabs if configured, else the browser does STT/TTS) ----------------
class VoiceText(BaseModel):
    text: str


def _voice_act(text: str) -> dict:
    cmd = voice.parse_command(text)
    if cmd["action"] == "cancel":
        cmd["run_id"] = _start(cmd["service"])
    elif cmd["action"] == "cancel_all":
        subs = store.rows("SELECT service_key FROM subscriptions WHERE service_key IS NOT NULL AND status='active'")
        keys = [s["service_key"] for s in subs] or list(catalog.SERVICES)
        cmd["runs"] = [{"service": k, "run_id": _start(k)} for k in keys]
    return {"text": text, **cmd}


@app.post("/api/voice/command")
async def voice_command(body: VoiceText):
    return _voice_act(body.text)


@app.post("/api/voice/listen")
async def voice_listen(file: UploadFile):
    if not config.ELEVENLABS_API_KEY:
        raise HTTPException(400, "ElevenLabs is not configured")
    try:
        text = await voice.transcribe(await file.read(), file.filename or "speech.webm", file.content_type)
    except Exception as ex:
        raise HTTPException(502, f"Speech-to-text failed: {str(ex)[:200]}")
    return _voice_act(text)


@app.get("/api/voice/say")
async def voice_say(text: str):
    if not config.ELEVENLABS_API_KEY:
        raise HTTPException(400, "ElevenLabs is not configured")
    try:
        return Response(await voice.tts(text), media_type="audio/mpeg", headers={"Cache-Control": "max-age=3600"})
    except Exception as ex:
        raise HTTPException(502, f"Text-to-speech failed: {str(ex)[:200]}")


# ---------------- screenshots (key stays server-side) ----------------
@app.get("/api/shot")
async def shot(src: str):
    if not src.startswith(config.H_BASE_URL.split("/api/")[0] + "/"):
        raise HTTPException(400, "bad src")
    r = await h.http.get(src, follow_redirects=False)
    if r.status_code in (301, 302, 303, 307) and r.headers.get("location"):
        return RedirectResponse(r.headers["location"], status_code=302)
    raise HTTPException(502, f"screenshot fetch failed: {r.status_code}")


@app.get("/")
async def index():
    return FileResponse(FRONTEND / "index.html")


@app.on_event("startup")
async def _startup():
    store.init()
    asyncio.get_event_loop().create_task(_watch_schedules())

"""Our agent loop on top of the H Agents API: create session → long-poll changes → serve custom tools."""
import asyncio
import json
import time
import uuid
from typing import Awaitable, Callable

from . import catalog, config, events, store
from .h_client import HClient
from .tools import ToolBox

TERMINAL = {"completed", "failed", "timed_out", "interrupted"}
Emit = Callable[[dict], Awaitable[None] | None]


def task_message(key: str) -> str:
    s = catalog.SERVICES[key]
    if s.get("is_trial"):
        return (f"End my {s['name']} free trial ({s['plan']}) before it converts to £{s['price_gbp']}/month. "
                f"The website is open at the login page. I authorise the cancellation. "
                f"Follow my cancellation policy from get_subscription_context, decline every retention offer "
                f"(including pausing or reminders), and finish with log_cancellation and your final answer.")
    return (f"Cancel my {s['name']} subscription ({s['plan']}, £{s['price_gbp']}/month). "
            f"The website is open at the login page. I authorise the cancellation. "
            f"Follow my cancellation policy from get_subscription_context, decline every retention offer, "
            f"and finish with log_cancellation and your final answer.")


def session_body(key: str) -> dict:
    """Create-session body; also the session_request template for H schedules."""
    return {
        "agent": config.H_AGENT_NAME,
        "messages": task_message(key),
        "overrides": {"agent.environments[kind=web].start_url": catalog.start_url(key)},
        "max_steps": 45,
        "max_time_s": 480,
        "timezone": "Europe/London",
        "group_id": "subscription-killer",
    }


async def run_cancellation(key: str, h: HClient, toolbox: ToolBox, emit: Emit,
                           run_id: str | None = None, max_wall_s: int = 600,
                           session_id: str | None = None, origin: str = "manual") -> dict:
    """Start a cancellation session (or attach to one H already created, e.g. a schedule fire) and serve it."""
    run_id = run_id or uuid.uuid4().hex[:12]

    async def send(step: dict):
        step = {"run_id": run_id, "service": key, **step}
        r = emit(step)
        if asyncio.iscoroutine(r):
            await r

    t0 = time.time()
    if session_id:
        s = await h.get_session(session_id)
    else:
        s = await h.create_session(session_body(key), idempotency_key=f"run-{run_id}")
    sid = s["id"]
    store.execute("INSERT OR REPLACE INTO runs (id, service_key, session_id, status, started, agent_view_url) VALUES (?,?,?,?,?,?)",
                  run_id, key, sid, s["status"]["status"], t0, s.get("agent_view_url"))
    await send({"kind": "session", "session_id": sid, "agent_view_url": s.get("agent_view_url"), "status": s["status"]["status"], "origin": origin})

    idx, status, answer, completed_evt = 0, s["status"]["status"], None, False
    error, outcome = None, None
    while time.time() - t0 < max_wall_s:
        c = await h.changes(sid, idx, wait=20)
        if c is None:  # 204: nothing new
            if status in TERMINAL or (answer is not None and completed_evt):
                break
            continue
        status = c["status"]
        answer = c.get("answer") if c.get("answer") is not None else answer
        error, outcome = c.get("error") or error, c.get("outcome") or outcome
        new = c.get("new_events") or []
        first = c.get("first_index") if c.get("first_index") is not None else idx
        idx = first + len(new)
        for e in new:
            if e.get("type") == "AgentCompletionEvent":
                completed_evt = True
            for step in events.normalize(e):
                await send(step)

        for call in c.get("pending_tool_calls") or []:
            await _serve_tool(h, toolbox, sid, call, send)

        if (status in TERMINAL and not new) or (answer is not None and completed_evt):
            break

    finished = time.time()
    if isinstance(answer, str):
        try:
            answer = json.loads(answer)
        except ValueError:
            pass
    result = {"run_id": run_id, "service": key, "session_id": sid, "status": status, "answer": answer,
              "outcome": outcome, "error": error, "seconds": round(finished - t0)}
    try:
        result["share_url"] = await h.share_session(sid)
    except Exception as ex:  # non-fatal
        result["share_url"] = None
        result["share_error"] = str(ex)[:200]
    store.execute("UPDATE runs SET status=?, finished=?, answer=?, error=?, share_url=? WHERE id=?",
                  status, finished, json.dumps(answer), error, result["share_url"], run_id)
    await send({"kind": "done", **result})
    return result


_inflight: set[tuple[str, str]] = set()


async def _serve_tool(h: HClient, toolbox: ToolBox, sid: str, call: dict, send):
    cid = call.get("id") or f"{call['tool_name']}:{json.dumps(call.get('args'), sort_keys=True)}"
    if (sid, cid) in _inflight:
        return
    cached = store.get_tool_result(sid, cid)
    if cached is not None:
        # already answered; a call can stay listed until the agent reports again — re-post only if still pending is harmless
        return
    _inflight.add((sid, cid))
    try:
        await send({"kind": "tool_call", "tool": call["tool_name"], "args": call.get("args"), "call_id": cid})
        try:
            result = await toolbox.dispatch(sid, call)
            store.save_tool_result(sid, cid, call["tool_name"], call.get("args"), result)
            await h.post_tool_result(sid, call, result=result)
            await send({"kind": "tool_result", "tool": call["tool_name"], "result": result, "call_id": cid})
        except Exception as ex:
            await h.post_tool_result(sid, call, error=f"{type(ex).__name__}: {ex}")
            await send({"kind": "error", "text": f"tool {call['tool_name']} failed: {ex}", "recoverable": True})
    finally:
        _inflight.discard((sid, cid))

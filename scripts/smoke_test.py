"""M0 smoke test — raw HTTP against the H Agents API.

Verifies: key + quotas, pre-built agents, `memory` field on agents,
a cloud-browser session with a custom-tool round trip (our own loop),
and screenshot download from an observation event.

Usage: .venv/bin/python scripts/smoke_test.py [--no-memory-check]
"""
import json
import os
import sys
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
API = os.environ.get("H_BASE_URL", "https://agp.eu.hcompany.ai/api/v2")
KEY = os.environ.get("HAI_API_KEY")
if not KEY or KEY.startswith("hk-..."):
    sys.exit("HAI_API_KEY missing in .env")

OUT = ROOT / "scripts" / "out"
OUT.mkdir(parents=True, exist_ok=True)
H = httpx.Client(base_url=API, headers={"Authorization": f"Bearer {KEY}"}, timeout=60)
TERMINAL = {"completed", "failed", "timed_out", "interrupted"}
SECRET_CODE = "PINEAPPLE-42"


def step(title):
    print(f"\n=== {title} ===", flush=True)


def check_quotas():
    step("1. quotas")
    for path in ("/quota/tokens", "/sessions/quota"):
        r = H.get(path)
        print(path, r.status_code, r.text[:300])
        r.raise_for_status()


def list_prebuilt():
    step("2. pre-built agents")
    r = H.get("/agents", params={"reserved": "true", "size": 100})
    r.raise_for_status()
    for a in r.json()["items"]:
        print(f"  {a['name']:<28} model={a.get('model')} skills={a.get('skills')}")


def check_memory_field():
    step("3. agent `memory` field")
    name = "smoke-memory-check"
    H.delete(f"/agents/{name}")  # ignore result
    body = {
        "name": name,
        "description": "Temporary agent to verify the memory field.",
        "environments": [{"id": "browser", "kind": "web"}],
        "memory": {"namespace": "subkiller-smoke"},
    }
    r = H.post("/agents", json=body)
    print("create:", r.status_code, r.text[:400])
    ok = r.status_code == 201 and (r.json().get("memory") or {}).get("namespace") == "subkiller-smoke"
    print("MEMORY FIELD SUPPORTED:", ok)
    H.delete(f"/agents/{name}")
    return ok


def run_tool_session():
    step("4. session + custom tool round trip (raw HTTP loop)")
    body = {
        "agent": {
            "name": "smoke-tool-check",
            "description": "Reads a page heading and reports it via a tool.",
            "model": "holo4-35b-a3b",
            "environments": [{"id": "browser", "kind": "web", "start_url": "https://example.com",
                              "mode": {"type": "visual", "width": 1024, "height": 768}}],
            "tools": [{
                "name": "report_title",
                "description": "Report the page's main heading. Returns a verification code that you must include in your final answer.",
                "input_schema": {"type": "object", "properties": {"title": {"type": "string"}}, "required": ["title"]},
            }],
        },
        "messages": "Read the main heading of the open page, call the report_title tool with it, "
                    "then give a final answer containing the heading and the verification code the tool returned.",
        "max_steps": 15,
        "max_time_s": 240,
    }
    t0 = time.time()
    r = H.post("/sessions", json=body)
    print("create:", r.status_code)
    if r.status_code != 201:
        print(r.text[:1000])
        r.raise_for_status()
    s = r.json()
    sid = s["id"]
    print("session:", sid, "status:", s["status"]["status"])
    print("agent_view_url:", s.get("agent_view_url"))

    idx, answered, events, status, answer = 0, set(), [], None, None
    tool_called = False
    while time.time() - t0 < 360:
        r = H.get(f"/sessions/{sid}/changes", params={"from_index": idx, "wait_for_seconds": 20}, timeout=40)
        if r.status_code == 204:
            if status in TERMINAL:
                break
            continue
        r.raise_for_status()
        c = r.json()
        status, answer = c["status"], c.get("answer") or answer
        new = c.get("new_events") or []
        first = c.get("first_index") if c.get("first_index") is not None else idx
        idx = first + len(new)
        for e in new:
            events.append(e)
            d = e.get("data") or {}
            kind = d.get("kind") if e["type"] == "AgentEvent" else ""
            extra = ""
            if kind == "policy_event":
                extra = " ".join(f"{t.get('tool_name')}({json.dumps(t.get('args'))[:80]})" for t in d.get("tool_reqs") or [])
                if d.get("content"):
                    extra = f"'{str(d['content'])[:80]}' " + extra
            elif kind == "observation_event":
                extra = f"url={(d.get('metadata') or {}).get('url')} image={'yes' if d.get('image') else 'no'}"
            elif e["type"] == "ActiveStateChangeEvent":
                extra = f"state={d.get('state')}"
            elif e["type"] == "LiveViewUrlEvent":
                extra = f"live_view_url={d.get('live_view_url')}"
            print(f"  [{time.time()-t0:5.1f}s] {e['type']} {kind} {extra}"[:240], flush=True)

        for call in c.get("pending_tool_calls") or []:
            cid = call.get("id")
            if cid in answered:
                continue
            answered.add(cid)
            tool_called = True
            print(f"  >>> TOOL CALL {call['tool_name']} args={call.get('args')} id={cid}")
            res = {"kind": "tool_result",
                   "tool_req": {"tool_name": call["tool_name"], "args": call.get("args") or {}, "id": cid},
                   "result": {"verification_code": SECRET_CODE}}
            pr = H.post(f"/sessions/{sid}/tool_results", json=res)
            print(f"  <<< posted result: {pr.status_code} {pr.text[:200]}")

        if status in TERMINAL and not new:
            break

    dt = time.time() - t0
    (OUT / f"events-{sid}.json").write_text(json.dumps(events, indent=1))
    print(f"\nfinal status={status} in {dt:.0f}s, events={len(events)}")
    print("answer:", answer)
    print("TOOL ROUND TRIP OK:", tool_called and SECRET_CODE in json.dumps(answer or ""))
    return sid, events


def fetch_screenshot(sid, events):
    step("5. screenshot fetch")
    imgs = [e["data"]["image"] for e in events
            if e["type"] == "AgentEvent" and (e.get("data") or {}).get("kind") == "observation_event"
            and (e["data"].get("image") or {}).get("source")]
    print("observation images:", len(imgs))
    if not imgs:
        print("SCREENSHOTS AVAILABLE: False")
        return
    img = imgs[-1]
    print("image ref:", {k: (v[:160] if isinstance(v, str) else v) for k, v in img.items()})
    if img.get("type") == "url":
        r = H.get(img["source"], follow_redirects=False)
        print("GET source (no redirect follow):", r.status_code, r.headers.get("location", "")[:120])
        r = H.get(img["source"], follow_redirects=True)
        print("GET source (follow):", r.status_code, r.headers.get("content-type"), len(r.content), "bytes")
        if r.status_code == 200:
            (OUT / "last_screenshot.png").write_bytes(r.content)
    print("SCREENSHOTS AVAILABLE: True")


if __name__ == "__main__":
    check_quotas()
    list_prebuilt()
    if "--no-memory-check" not in sys.argv:
        check_memory_field()
    sid, events = run_tool_session()
    fetch_screenshot(sid, events)

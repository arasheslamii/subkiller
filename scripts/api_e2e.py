"""API-level e2e: SSE listener + cancel + answer approval via HTTP. Usage: api_e2e.py <service> [yes|no]"""
import json, sys, threading, time
import httpx
B = "http://localhost:8000"
svc, ans = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "yes")
done = threading.Event(); kinds = {}
def listen():
    with httpx.stream("GET", f"{B}/api/events?replay=0", timeout=None) as r:
        for line in r.iter_lines():
            if not line.startswith("data: "): continue
            e = json.loads(line[6:]); k = e.get("kind"); kinds[k] = kinds.get(k, 0) + 1
            if k == "approval_request":
                opt = next((o for o in e["options"] if o.lower().startswith(ans)), e["options"][0])
                print("APPROVAL:", e["question"][:100], "->", opt, flush=True)
                print("  post:", httpx.post(f"{B}/api/approvals/{e['session_id']}/{e['call_id']}", json={"answer": opt}).status_code, flush=True)
            elif k in ("action", "subscription_cancelled", "session", "done", "error", "approval_resolved"):
                print(f"[{k}]", json.dumps({x: v for x, v in e.items() if x in ('label','text','confirmation_code','status','seconds','share_url','agent_view_url','answer','error','by')})[:220], flush=True)
            if k == "done": done.set(); return
threading.Thread(target=listen, daemon=True).start(); time.sleep(1)
print("start:", httpx.post(f"{B}/api/cancel/{svc}").json())
done.wait(600)
d = httpx.get(f"{B}/api/subscriptions").json()
print("event kinds:", kinds)
print("dashboard:", d["total_monthly_gbp"], "saved:", d["saved_monthly_gbp"], [(s["name"], s["status"], (s["proof"] or {}).get("confirmation_code")) for s in d["subscriptions"] if s.get("service_key")])

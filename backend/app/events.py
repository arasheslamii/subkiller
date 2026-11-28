"""Turn raw H session events into compact UI steps."""
import json

ACTION_LABELS = {
    "go_to_web": "🌐 Open", "go_back_web": "↩️ Back", "refresh_web": "🔄 Refresh", "switch_tab_web": "🗂 Switch tab",
    "click_web": "🖱 Click", "write": "⌨️ Type", "select_option": "☑️ Select", "move_mouse_web": "🖱 Hover",
    "press_keys_web": "⌨️ Keys", "scroll_web": "🧭 Scroll", "ctrl_f_web": "🔎 Find", "wait_web": "⏳ Wait",
    "list_secrets": "🔐 Check H Vault", "fill_secret_at": "🔒 Fill from H Vault",
    "get_subscription_context": "🧰 Tool: get_subscription_context", "ask_user": "🙋 Tool: ask_user",
    "log_cancellation": "🧾 Tool: log_cancellation", "answer": "✅ Final answer",
}


def _args_text(name, args):
    if not args:
        return ""
    if name == "fill_secret_at":
        return f"{args.get('field') or args.get('secret') or args.get('name') or ''} (value hidden)"
    if name == "write":
        return f"“{str(args.get('text') or args.get('content') or '')[:60]}”"
    if name == "go_to_web":
        return str(args.get("url", ""))
    if name == "answer":
        return ""
    for k in ("element", "target", "description", "query", "direction", "option", "keys"):
        if args.get(k):
            return str(args[k])[:80]
    return json.dumps(args)[:100]


def normalize(e: dict) -> list[dict]:
    """Return 0..n UI steps for one raw event."""
    t, d, ts = e.get("type"), e.get("data") or {}, e.get("timestamp")
    out = []
    if t == "AgentEvent":
        k = d.get("kind")
        if k == "policy_event":
            thought = (d.get("content") or "").strip() or (d.get("reasoning_content") or "").strip()
            if thought:
                out.append({"kind": "think", "text": thought[:400]})
            for req in d.get("tool_reqs") or []:
                n = req.get("tool_name")
                out.append({"kind": "action", "tool": n, "label": ACTION_LABELS.get(n, n), "text": _args_text(n, req.get("args") or {})})
        elif k == "observation_event":
            md, img = d.get("metadata") or {}, d.get("image") or {}
            out.append({"kind": "observe", "url": md.get("url"), "title": md.get("title"),
                        "image": img.get("source") if img.get("type") == "url" else None})
        elif k == "answer_event":
            out.append({"kind": "answer", "answer": d.get("answer"), "outcome": d.get("outcome")})
        elif k == "error_event":
            out.append({"kind": "error", "text": str(d.get("error"))[:300], "recoverable": True})
    elif t == "ActiveStateChangeEvent":
        out.append({"kind": "state", "text": d.get("state")})
    elif t == "AgentErrorEvent":
        out.append({"kind": "error", "text": str(d.get("error"))[:300], "recoverable": False})
    elif t == "AgentStartedEvent":
        out.append({"kind": "state", "text": "agent started"})
    elif t == "LiveViewUrlEvent":
        out.append({"kind": "liveview", "url": d.get("live_view_url")})
    elif t == "MetricsUpdateEvent":
        m = d.get("metrics") or {}
        out.append({"kind": "metrics", "steps": m.get("steps"), "cost": m.get("total_cost")})
    for s in out:
        s["ts"] = ts
    return out

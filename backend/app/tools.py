"""Custom tools served to the H agent. All idempotent (H delivers at-least-once)."""
import time
from typing import Awaitable, Callable

from . import catalog, config, store

AskUserFn = Callable[[str, str, str, list], Awaitable[str]]  # (session_id, call_id, question, options) -> answer


class ToolBox:
    def __init__(self, ask_user_fn: AskUserFn, on_cancelled: Callable[[str, dict], None] | None = None):
        self.ask_user_fn = ask_user_fn
        self.on_cancelled = on_cancelled

    async def dispatch(self, session_id: str, call: dict):
        name, args, cid = call["tool_name"], call.get("args") or {}, call.get("id")
        if name == "get_subscription_context":
            return self.get_subscription_context(**args)
        if name == "ask_user":
            return await self.ask_user(session_id, cid, **args)
        if name == "log_cancellation":
            return self.log_cancellation(session_id, **args)
        raise ValueError(f"Unknown tool {name}")

    def get_subscription_context(self, service: str):
        key = catalog.find_service(service)
        if not key:
            return {"error": f"No subscription found for '{service}'", "known_services": [s["name"] for s in catalog.SERVICES.values()]}
        s = catalog.SERVICES[key]
        ctx = {
            "service": s["name"],
            "website": catalog.start_url(key),
            "account_email": s["account_email"],
            "plan": s["plan"],
            "price_gbp_per_month": s["price_gbp"],
            "user_policy": catalog.USER_POLICY,
        }
        if not config.USE_VAULT:  # fallback when the vault isn't bound
            ctx["password"] = s["password"]
        return ctx

    async def ask_user(self, session_id: str, call_id: str, question: str, options: list | None = None):
        options = options or ["Yes", "No"]
        prev = store.rows("SELECT answer, answered_by FROM approvals WHERE session_id=? AND call_id=?", session_id, call_id)
        if prev and prev[0]["answer"]:
            return {"answer": prev[0]["answer"], "answered_by": prev[0]["answered_by"]}
        store.execute("INSERT OR IGNORE INTO approvals (session_id, call_id, question, options, created) VALUES (?,?,?,?,?)",
                      session_id, call_id, question, "|".join(options), time.time())
        try:
            answer, by = await self.ask_user_fn(session_id, call_id, question, options), "user"
        except TimeoutError:
            answer, by = "No — the user did not respond in time. Do not pay; stop without cancelling.", "timeout_default"
        store.execute("UPDATE approvals SET answer=?, answered_by=? WHERE session_id=? AND call_id=?", answer, by, session_id, call_id)
        return {"answer": answer, "answered_by": by}

    def log_cancellation(self, session_id: str, service: str, confirmation_code: str, confirmation_text: str = "", fee_paid_gbp: float = 0):
        key = catalog.find_service(service) or service.lower()
        store.record_cancellation(key, confirmation_code, confirmation_text, fee_paid_gbp, session_id)
        if self.on_cancelled:
            self.on_cancelled(key, {"confirmation_code": confirmation_code, "confirmation_text": confirmation_text, "fee_paid_gbp": fee_paid_gbp})
        return {"status": "recorded", "service": key, "confirmation_code": confirmation_code}

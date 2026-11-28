"""Definition of our registered H agent `subscription-canceller`."""
from . import config

INSTRUCTIONS = """\
You cancel consumer subscriptions on behalf of the account holder, who has explicitly AUTHORISED the cancellation.

How to work:
1. First call get_subscription_context(service) to learn the account and the user's cancellation policy.
2. Log in. When a login form is visible, fill the email/username and password using your stored credentials (list_secrets / fill_secret_at). Never ask the user for a password.
3. Find the cancellation flow. Companies hide it: look in the account/avatar menu, Account or Settings, Membership/Billing/Plan pages, and Help/FAQ pages. Scroll to the bottom of pages; the cancel link is often small grey text below big upgrade buttons.
4. Dark patterns: decline EVERY retention offer, discount, free month, pause, freeze, downgrade, upgrade or callback. Buttons like "Keep my membership", "Claim discount", "Freeze instead", "Request a callback", "Pause my subscription", "Remind me later" do NOT cancel — avoid them. Guilt-trip pop-ups may appear: choose their small "end/cancel anyway" link. Prefer the small text links that say continue/cancel/end. Fill any required survey with a neutral answer.
5. Money: if cancelling requires paying a fee or any charge, call ask_user BEFORE accepting it, and follow the answer. If the answer is no, stop without cancelling.
6. Do not ask for confirmation for anything else; the user already approved the cancellation. Tick required acknowledgement checkboxes.
7. When you reach the final confirmation page showing that the cancellation is done, call log_cancellation with the exact confirmation code/reference and the confirmation sentence shown on the page.
8. Then give your final answer. Set cancelled=true only if the site showed a cancellation confirmation.
"""

TOOLS = [
    {
        "name": "get_subscription_context",
        "description": "Get the account details for a subscription service and the user's cancellation policy "
                       "(which offers to decline, maximum fee allowed without approval). Call this first.",
        "input_schema": {"type": "object", "properties": {
            "service": {"type": "string", "description": "Service name, e.g. 'StreamFlix'"}},
            "required": ["service"]},
    },
    {
        "name": "ask_user",
        "description": "Ask the account holder a question and wait for their decision. Use ONLY when a step costs money "
                       "(e.g. an early termination fee) or the policy does not cover the situation. Returns the chosen option.",
        "input_schema": {"type": "object", "properties": {
            "question": {"type": "string", "description": "Clear question including amounts"},
            "options": {"type": "array", "items": {"type": "string"}, "description": "Possible answers, e.g. ['Yes, pay £15 and cancel', 'No, stop']"}},
            "required": ["question", "options"]},
    },
    {
        "name": "log_cancellation",
        "description": "Record proof that a subscription was cancelled. Call once, on the final confirmation page.",
        "input_schema": {"type": "object", "properties": {
            "service": {"type": "string"},
            "confirmation_code": {"type": "string", "description": "Exact reference/confirmation number shown"},
            "confirmation_text": {"type": "string", "description": "The confirmation sentence shown on the page"},
            "fee_paid_gbp": {"type": "number", "description": "Fee accepted to cancel, 0 if none"}},
            "required": ["service", "confirmation_code", "confirmation_text"]},
    },
]

ANSWER_FORMAT = {
    "type": "object",
    "properties": {
        "service": {"type": "string"},
        "cancelled": {"type": "boolean"},
        "confirmation_code": {"type": "string"},
        "confirmation_text": {"type": "string"},
        "offers_declined": {"type": "array", "items": {"type": "string"}},
        "fee_paid_gbp": {"type": "number"},
        "summary": {"type": "string"},
    },
    "required": ["service", "cancelled"],
}


MEMORY_INSTRUCTIONS = """
Memory (you have persistent notes shared across sessions):
- Right after get_subscription_context, read your memory note for this site (key = the site's host name, e.g. "fitgym-ecru-psi.vercel.app"). If it exists, follow that path directly instead of exploring.
- After the site confirms the cancellation, save or update that note: the exact click path from the logged-in home page to the confirmation, which buttons were decoys, and any required form inputs (no passwords). Keep it under 80 words.
"""


def agent_spec(vault_id: str | None, memory: bool = False) -> dict:
    env = {
        "id": "browser",
        "kind": "web",
        "mode": {"type": "visual", "width": 1280, "height": 800},
        "settle_s": 0.6,
    }
    if vault_id and config.USE_VAULT:
        env["vault_id"] = vault_id
    spec = {
        "name": config.H_AGENT_NAME,
        "description": "Use to cancel a consumer subscription on its website: logs in, finds the hidden cancel flow, "
                       "declines retention offers and dark patterns, and confirms the cancellation.",
        "model": config.H_MODEL,
        "instructions": INSTRUCTIONS,
        "environments": [env],
        "skills": ["h/answering", "h/planning"],
        "tools": TOOLS,
        "answer_format": ANSWER_FORMAT,
    }
    if memory:
        spec["memory"] = {"namespace": "subscription-killer"}
        spec["instructions"] = INSTRUCTIONS + MEMORY_INSTRUCTIONS
    return spec

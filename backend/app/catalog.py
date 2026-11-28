"""Services the agent can cancel. Demo accounts on fictional mock sites (not real secrets)."""
from . import config

USER_POLICY = {
    "decline_all_retention_offers": True,
    "accept_discounts": False,
    "accept_pause_or_freeze": False,
    "accept_upgrades": False,
    "request_callback_instead": False,
    "max_fee_without_approval_gbp": 0,
    "note": "If any fee or charge is required to cancel, call ask_user before accepting it.",
}

SERVICES = {
    "streamflix": {
        "name": "StreamFlix",
        "base_url": lambda: config.STREAMFLIX_URL,
        "start_path": "/#/login",
        "account_email": "alex.morgan@example.com",
        "password": "Stream!2024",  # mock site demo login; also stored in the H vault
        "plan": "Standard (HD)",
        "price_gbp": 10.99,
        "merchant_patterns": ["STREAMFLIX"],
    },
    "fitgym": {
        "name": "FitGym",
        "base_url": lambda: config.FITGYM_URL,
        "start_path": "/#/login",
        "account_email": "alex.morgan@example.com",
        "password": "Gym!2024",
        "plan": "Flex Monthly",
        "price_gbp": 34.99,
        "merchant_patterns": ["FITGYM"],
    },
    "calmly": {
        "name": "Calmly",
        "base_url": lambda: config.CALMLY_URL,
        "start_path": "/#/login",
        "account_email": "alex.morgan@example.com",
        "password": "Calm!2024",
        "plan": "Premium (free trial)",
        "price_gbp": 9.99,
        "is_trial": True,
        "merchant_patterns": ["CALMLY"],
    },
}


def start_url(key: str) -> str:
    s = SERVICES[key]
    return s["base_url"]() + s["start_path"]


def find_service(name: str) -> str | None:
    n = (name or "").lower().replace(" ", "")
    for key, s in SERVICES.items():
        if key in n or s["name"].lower() in n:
            return key
    return None

import json
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

HAI_API_KEY = os.environ.get("HAI_API_KEY", "")
H_BASE_URL = os.environ.get("H_BASE_URL", "https://agp.eu.hcompany.ai/api/v2").rstrip("/")
H_AGENT_NAME = os.environ.get("H_AGENT_NAME", "subscription-canceller")
H_MODEL = os.environ.get("H_MODEL", "holo4-27b")

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")
ELEVENLABS_API_KEY = os.environ.get("ELEVENLABS_API_KEY", "")

STREAMFLIX_URL = os.environ.get("STREAMFLIX_URL", "").rstrip("/")
FITGYM_URL = os.environ.get("FITGYM_URL", "").rstrip("/")
CALMLY_URL = os.environ.get("CALMLY_URL", "").rstrip("/")

DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "subkiller.sqlite"
H_STATE_PATH = DATA_DIR / "h_state.json"  # ids created by scripts/setup_h.py (not secret)

MAX_PARALLEL = int(os.environ.get("MAX_PARALLEL", "3"))
ASK_USER_TIMEOUT_S = int(os.environ.get("ASK_USER_TIMEOUT_S", "90"))
USE_VAULT = os.environ.get("USE_VAULT", "1") == "1"
DEMO_PASSCODE = os.environ.get("DEMO_PASSCODE", "")  # empty = no gate


def h_state() -> dict:
    try:
        return json.loads(H_STATE_PATH.read_text())
    except FileNotFoundError:
        return {}


def save_h_state(patch: dict) -> dict:
    st = h_state() | patch
    H_STATE_PATH.write_text(json.dumps(st, indent=2))
    return st

"""Copy runtime keys from local .env into the linked Railway service's variables.
Prints key names only, never values. Run from the repo root after `railway link`.

Usage: .venv/bin/python scripts/railway_env.py
"""
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
KEYS = ["HAI_API_KEY", "H_BASE_URL", "H_AGENT_NAME", "H_MODEL", "ANTHROPIC_API_KEY", "ANTHROPIC_MODEL",
        "ELEVENLABS_API_KEY", "ELEVENLABS_VOICE_ID", "STREAMFLIX_URL", "FITGYM_URL", "CALMLY_URL",
        "MAX_PARALLEL", "ASK_USER_TIMEOUT_S", "USE_VAULT", "DEMO_PASSCODE"]

env = dotenv_values(ROOT / ".env")
pairs = [f"{k}={env[k]}" for k in KEYS if env.get(k)]
args = ["npx", "--yes", "@railway/cli@latest", "variables", "--skip-deploys"]
for p in pairs:
    args += ["--set", p]
r = subprocess.run(args, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
if r.returncode:
    # stderr could echo a value back; show only the first line, with values masked
    first = (r.stderr.strip().splitlines() or ["unknown error"])[0]
    for p in pairs:
        first = first.replace(p.split("=", 1)[1], "***")
    sys.exit(f"railway variables failed: {first}")
print("set:", ", ".join(p.split("=", 1)[0] for p in pairs))

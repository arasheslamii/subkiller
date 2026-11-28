"""Deploy every mock site to Vercel production and write the stable alias URLs into .env.
Needs `npx vercel login` done once. Never prints .env contents.

Usage: .venv/bin/python scripts/deploy_sites.py [site ...]
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITES = {"streamflix": "STREAMFLIX_URL", "fitgym": "FITGYM_URL", "calmly": "CALMLY_URL"}


def deploy(site: str) -> str:
    p = subprocess.run(["npx", "--yes", "vercel@latest", "deploy", "--prod", "--yes"], cwd=ROOT / "mock-sites" / site,
                       capture_output=True, text=True, timeout=300)
    out = p.stdout + "\n" + p.stderr
    if p.returncode:
        sys.exit(f"{site}: deploy failed\n{out[-1500:]}")
    alias = re.findall(r"Aliased:?\s+(https://[^\s\[]+)", out)
    if alias:
        return alias[-1].rstrip("/")
    # fall back to the project's production alias via inspect
    url = re.findall(r"https://[a-z0-9-]+\.vercel\.app", out)
    ins = subprocess.run(["npx", "--yes", "vercel@latest", "inspect", url[-1]], cwd=ROOT / "mock-sites" / site,
                         capture_output=True, text=True, timeout=120)
    aliases = [u for u in re.findall(r"https://[a-z0-9.-]+\.vercel\.app", ins.stdout + ins.stderr) if u != url[-1]]
    return min(aliases, key=len) if aliases else url[-1]


def set_env(key: str, value: str):
    env = ROOT / ".env"
    lines = env.read_text().splitlines() if env.exists() else []
    lines = [l for l in lines if not l.startswith(key + "=")] + [f"{key}={value}"]
    env.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    for site in sys.argv[1:] or SITES:
        url = deploy(site)
        set_env(SITES[site], url)
        print(f"{site}: {url}")

"""FIND: detect recurring charges in a bank statement CSV.

Deterministic core (grouping + interval analysis) so the demo never depends on an LLM;
Claude only labels (display name, category) — with a local fallback dictionary.
"""
import csv
import hashlib
import io
import json
import re
import statistics
from datetime import date, datetime, timedelta

from . import catalog, config

NOISE = r"\b(LTD|LIMITED|LONDON|GB|UK|DD|CARD PAYMENT|PAYMENT|PURCHASE|DIRECT DEBIT|S/MKT|CH)\b"

KNOWN = {  # fallback labels when no LLM key
    "STREAMFLIX": ("StreamFlix", "Streaming"), "FITGYM": ("FitGym", "Fitness"), "SPOTIFY": ("Spotify Premium", "Music"),
    "AMAZON PRIME": ("Amazon Prime", "Shopping"), "ICLOUD": ("iCloud+ Storage", "Cloud storage"),
    "XBOX GAME PASS": ("Xbox Game Pass", "Gaming"), "ADOBE": ("Adobe Creative Cloud", "Software"),
    "HELLOFRESH": ("HelloFresh", "Meal kits"), "CALMLY": ("Calmly", "Wellness app"),
}
EXCLUDE = ("RENT", "COUNCIL TAX", "SALARY", "ENERGY", "WATER")  # recurring but not "subscriptions"


def _parse_date(s: str) -> date:
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d %b %Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(s.strip(), fmt).date()
        except ValueError:
            pass
    raise ValueError(f"unparseable date {s!r}")


def parse_csv(text: str) -> list[dict]:
    rdr = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    cols = {c.lower().strip(): c for c in rdr.fieldnames or []}
    pick = lambda *names: next((cols[n] for n in names if n in cols), None)  # noqa: E731
    dc, desc = pick("date", "transaction date", "posted date"), pick("description", "merchant", "details", "narrative", "name")
    amt, debit, credit = pick("amount", "value"), pick("debit", "paid out", "money out"), pick("credit", "paid in", "money in")
    if not dc or not desc or not (amt or debit):
        raise ValueError(f"CSV needs date/description/amount columns, got {rdr.fieldnames}")
    txs = []
    for r in rdr:
        try:
            if amt:
                a = float(str(r[amt]).replace("£", "").replace(",", "") or 0)
            else:
                a = -float(str(r[debit] or 0).replace("£", "").replace(",", "") or 0) + float(str(r.get(credit) or 0).replace("£", "").replace(",", "") or 0)
            txs.append({"date": _parse_date(r[dc]), "desc": r[desc].strip(), "amount": a})
        except (ValueError, KeyError):
            continue
    return txs


def merchant_key(desc: str) -> str:
    s = desc.upper()
    s = re.sub(r"\*[A-Z0-9]{4,}$", "*", s)        # AMAZON PRIME*2K3LP0 -> AMAZON PRIME*
    s = re.sub(r"\bP[0-9A-Z]{6}\b", "", s)        # SPOTIFY P2D7F1A
    s = re.sub(r"\b\d{3,}\b", "", s)               # store numbers
    s = re.sub(r"FREE TRIAL.*$", "", s)
    s = re.sub(NOISE, "", s)
    s = re.sub(r"\.COM\b", "", s)
    s = re.sub(r"[^A-Z0-9/.* ]", " ", s).replace("*", " ")
    return re.sub(r"\s+", " ", s).strip()


def _freq(days: float):
    for name, lo, hi, per_month in (("weekly", 6, 8, 52 / 12), ("monthly", 26, 35, 1), ("quarterly", 84, 98, 1 / 3), ("annual", 350, 380, 1 / 12)):
        if lo <= days <= hi:
            return name, per_month
    return None, None


def _label(key: str):
    for k, v in KNOWN.items():
        if k in key:
            return v
    return key.title(), "Other"


def detect(txs: list[dict], today: date | None = None) -> list[dict]:
    today = today or date.today()
    groups: dict[str, list] = {}
    for t in txs:
        if t["amount"] <= 0:
            groups.setdefault(merchant_key(t["desc"]), []).append(t)
    subs = []
    for key, g in groups.items():
        if any(x in key for x in EXCLUDE):
            continue
        g.sort(key=lambda t: t["date"])
        trial = next((t for t in g if "TRIAL" in t["desc"].upper()), None)
        if trial:
            m = re.search(r"(\d+)\s*D", trial["desc"].upper().split("TRIAL", 1)[1])
            ends = trial["date"] + timedelta(days=int(m.group(1)) if m else 14)
            name, cat = _label(key)
            subs.append({"merchant": key, "name": name, "category": cat, "amount_gbp": 9.99, "frequency": "monthly",
                         "monthly_gbp": 9.99, "last_charge": trial["date"].isoformat(), "next_charge": ends.isoformat(),
                         "is_trial": True, "trial_ends": ends.isoformat(), "charges": 0, "raw_example": trial["desc"]})
            continue
        if len(g) < 2:
            continue
        amounts = [-t["amount"] for t in g]
        if max(amounts) > 1.15 * min(amounts):  # variable spend (groceries, Amazon purchases)
            continue
        gaps = [(b["date"] - a["date"]).days for a, b in zip(g, g[1:])]
        med = statistics.median(gaps)
        freq, per_month = _freq(med)
        if not freq or any(not (0.6 * med <= x <= 1.4 * med) for x in gaps):
            continue
        last = g[-1]["date"]
        nxt = last + timedelta(days=round(med) if freq != "monthly" else 0)
        if freq == "monthly":
            mth = last.month % 12 + 1
            nxt = last.replace(year=last.year + (last.month == 12), month=mth, day=min(g[0]["date"].day, 28))
        while nxt <= today:
            nxt += timedelta(days=round(med))
        amt = round(statistics.median(amounts), 2)
        name, cat = _label(key)
        subs.append({"merchant": key, "name": name, "category": cat, "amount_gbp": amt, "frequency": freq,
                     "monthly_gbp": round(amt * per_month, 2), "last_charge": last.isoformat(), "next_charge": nxt.isoformat(),
                     "is_trial": False, "trial_ends": None, "charges": len(g), "raw_example": g[-1]["desc"]})
    for s in subs:
        s["service_key"] = next((k for k, v in catalog.SERVICES.items() if any(p in s["merchant"] for p in v["merchant_patterns"])), None)
        s["agent_cancellable"] = s["service_key"] is not None
        s["id"] = hashlib.sha1(s["merchant"].encode()).hexdigest()[:10]
        s["days_to_next"] = (date.fromisoformat(s["next_charge"]) - today).days
    subs.sort(key=lambda s: (not s["is_trial"], s["next_charge"]))
    return subs


# --- optional Claude labelling (cached)
_CACHE = config.DATA_DIR / "llm_labels.json"


def enrich_with_claude(subs: list[dict]) -> tuple[list[dict], str]:
    if not config.ANTHROPIC_API_KEY or not subs:
        return subs, "deterministic"
    merchants = sorted({s["merchant"] + " | " + s["raw_example"] for s in subs})
    h = hashlib.sha1("\n".join(merchants).encode()).hexdigest()
    cache = json.loads(_CACHE.read_text()) if _CACHE.exists() else {}
    labels = cache.get(h)
    if labels is None:
        try:
            import anthropic
            client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
            prompt = ("These are recurring charges found on a UK bank statement (normalised merchant | raw description). "
                      "For each, return a JSON object keyed by the normalised merchant with fields: "
                      "name (consumer-friendly service name), category (2-3 words), cancel_tip (one short sentence on how such "
                      "services usually hide cancellation). Return ONLY JSON.\n\n" + "\n".join(merchants))
            msg = client.messages.create(model=config.ANTHROPIC_MODEL, max_tokens=1500, messages=[{"role": "user", "content": prompt}])
            text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
            labels = json.loads(text[text.find("{"): text.rfind("}") + 1])
            cache[h] = labels
            _CACHE.write_text(json.dumps(cache, indent=1))
        except Exception as ex:  # never block the demo on the LLM
            print("claude labelling failed:", ex)
            return subs, "deterministic (claude failed)"
    for s in subs:
        lab = labels.get(s["merchant"]) or {}
        s["name"] = lab.get("name") or s["name"]
        s["category"] = lab.get("category") or s["category"]
        s["cancel_tip"] = lab.get("cancel_tip")
    return subs, "claude"

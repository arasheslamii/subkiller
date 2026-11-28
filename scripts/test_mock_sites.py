"""Deterministic Playwright walk-through of both mock sites' cancel flows (dev-only).

Usage: .venv/bin/python scripts/test_mock_sites.py [BASE_STREAMFLIX] [BASE_FITGYM] [BASE_CALMLY]
Defaults serve mock-sites/ locally on :8765.
"""
import re
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def streamflix(page, base):
    page.goto(base + "#/reset")
    page.fill("#email", "alex.morgan@example.com")
    page.fill("#password", "wrong")
    page.click("button[type=submit]")
    assert "Incorrect" in page.inner_text("#err")
    page.fill("#password", "Stream!2024")
    page.click("button[type=submit]")
    page.click("#cookie-accept")
    page.click("#avatar")
    page.click("#menu >> text=Account")
    page.click("text=Membership & Billing")
    page.click("#cancel-link")
    page.click("#continue")
    page.click("button[type=submit]")  # no reason -> error
    assert "choose a reason" in page.inner_text("#err")
    page.check("input[name=reason][value='0']")
    page.click("button[type=submit]")
    page.click("#decline")
    page.click("#finish")  # no ack -> error
    assert "tick the box" in page.inner_text("#err")
    page.check("#ack")
    page.click("#finish")
    code = page.inner_text("#confirmation-code")
    assert re.fullmatch(r"SFX-[A-Z0-9]{6}", code), code
    # guard: skipping steps by URL is blocked
    page.goto(base + "#/reset"); page.fill("#email", "alex.morgan@example.com"); page.fill("#password", "Stream!2024")
    page.click("button[type=submit]"); page.goto(base + "#/cancel/final"); time.sleep(0.2)
    assert page.inner_text("h1") == "Account", page.inner_text("h1")
    return code


def fitgym(page, base):
    page.goto(base + "#/reset")
    page.fill("#email", "alex.morgan@example.com")
    page.fill("#password", "Gym!2024")
    page.click("button[type=submit]")
    page.click("nav >> text=Membership")
    page.wait_for_selector("text=Minimum term")
    member_id = re.search(r"FG-\d{7}", page.inner_text("main")).group(0)
    page.click("footer >> text=Help & FAQs")
    page.click("summary:has-text('How do I end my membership?')")
    page.click("#cancel-form-link")
    page.fill("#memberid", member_id)
    page.select_option("#reason", "Moving away")
    page.click("button[type=submit]")
    page.click("#nofreeze")
    page.click("#payfee")
    page.click("#confirm")
    code = page.inner_text("#confirmation-code")
    assert re.fullmatch(r"FG-CXL-\d{6}", code), code
    return code


def calmly(page, base):
    page.goto(base + "#/reset")
    page.fill("#email", "alex.morgan@example.com")
    page.fill("#password", "Calm!2024")
    page.click("button[type=submit]")
    page.click("nav >> text=profile")
    page.click("text=Subscription")
    page.click("#end-trial")
    page.click("#leave")
    page.click("#nopause")
    page.click("#end")  # without ack -> error, not cancelled
    assert "tick" in page.inner_text("#err")
    page.check("#ack")
    page.click("#end")
    code = page.inner_text("#confirmation-code")
    assert re.fullmatch(r"CLM-[A-Z0-9]{6}", code), code
    # decoy check: pause path does not cancel
    page.goto(base + "#/reset"); page.fill("#email", "alex.morgan@example.com"); page.fill("#password", "Calm!2024")
    page.click("button[type=submit]"); page.goto(base + "#/cancel/confirm"); time.sleep(0.2)
    assert page.inner_text("h1") == "Your subscription", page.inner_text("h1")
    return code


if __name__ == "__main__":
    srv = None
    if len(sys.argv) >= 4:
        sf, fg, cl = sys.argv[1], sys.argv[2], sys.argv[3]
    else:
        srv = subprocess.Popen([sys.executable, "-m", "http.server", "8765", "-d", str(ROOT / "mock-sites")],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.8)
        sf, fg, cl = ("http://localhost:8765/streamflix/", "http://localhost:8765/fitgym/", "http://localhost:8765/calmly/")
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome")
            pg = b.new_page(viewport={"width": 1280, "height": 800})
            print("StreamFlix OK:", streamflix(pg, sf))
            pg.screenshot(path=str(ROOT / "scripts" / "out" / "streamflix_done.png"))
            pg2 = b.new_page(viewport={"width": 1280, "height": 800})
            print("FitGym OK:", fitgym(pg2, fg))
            pg2.screenshot(path=str(ROOT / "scripts" / "out" / "fitgym_done.png"))
            pg3 = b.new_page(viewport={"width": 1280, "height": 800})
            print("Calmly OK:", calmly(pg3, cl))
            pg3.screenshot(path=str(ROOT / "scripts" / "out" / "calmly_done.png"))
            b.close()
    finally:
        if srv:
            srv.terminate()

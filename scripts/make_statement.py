"""Generate data/sample_statement.csv — 3 months of a realistic UK current account (seeded, reproducible)."""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

random.seed(7)
START, END = date(2026, 9, 1), date(2026, 11, 27)
OUT = Path(__file__).resolve().parents[1] / "data" / "sample_statement.csv"

rows = []


def add(d, desc, amt):
    if START <= d <= END:
        rows.append((d, desc, round(amt, 2)))


def monthly(day, desc, amt, jitter_desc=None):
    for m in (9, 10, 11):
        d = date(2026, m, day)
        if d.weekday() >= 5:  # card/DD posts next business day
            d += timedelta(days=7 - d.weekday())
        add(d, desc if not jitter_desc else f"{desc}{random.choice(jitter_desc)}", -amt)


# --- subscriptions
monthly(5, "STREAMFLIX.COM LONDON GB", 10.99)
monthly(1, "FITGYM SHOREDITCH DD", 34.99)
monthly(12, "SPOTIFY P", 11.99, jitter_desc=["2D7F1A", "9QK3LM", "B71XZC"])
monthly(17, "AMAZON PRIME*", 8.99, jitter_desc=["2K3LP0", "7HD91Q", "R5TT2M"])
monthly(22, "APPLE.COM/BILL ICLOUD", 2.99)
monthly(9, "MICROSOFT*XBOX GAME PASS", 10.99)
monthly(26, "ADOBE *CREATIVE CLOUD", 19.97)
d = date(2026, 9, 5)
while d <= END:  # weekly meal kit, Saturdays
    add(d, "HELLOFRESH UK", -35.99)
    d += timedelta(days=7)
add(date(2026, 11, 22), "CALMLY APP FREE TRIAL 7D", 0.00)  # trial auth, converts to £9.99/mo

# --- income & fixed
for m in (9, 10, 11):
    add(date(2026, m, 25), "ACME ANALYTICS LTD SALARY", 3150.00)
    add(date(2026, m, 1), "SO PROPERTY LETTINGS RENT", -1450.00)
    add(date(2026, m, 15), "OCTOPUS ENERGY DD", -78.40 + random.uniform(-6, 6))
    add(date(2026, m, 20), "THAMES WATER DD", -36.12)
    add(date(2026, m, 3), "COUNCIL TAX LB HACKNEY", -142.00)

# --- day-to-day noise
shops = [("TESCO STORES {n}", 8, 65), ("SAINSBURYS S/MKT", 6, 48), ("PRET A MANGER", 3.2, 11), ("TFL TRAVEL CH", 2.8, 9.6),
         ("UBER *TRIP", 7, 28), ("DELIVEROO", 14, 38), ("BOOTS {n}", 3, 22), ("AMAZON.CO.UK*{r}", 6, 89),
         ("COSTA COFFEE {n}", 2.9, 7.5), ("WAITROSE {n}", 12, 70), ("JUST EAT", 15, 32), ("CINEWORLD", 9, 24)]
d = START
while d <= END:
    for _ in range(random.choice([1, 2, 2, 3])):
        name, lo, hi = random.choice(shops)
        name = name.format(n=random.randint(1000, 9999), r="".join(random.choices("ABCDEFGHJKLMNPQRSTUVWXYZ0123456789", k=6)))
        add(d, name, -random.uniform(lo, hi))
    d += timedelta(days=1)
add(date(2026, 10, 11), "AMAZON PRIME VIDEO RENTAL", -3.49)  # near-duplicate one-off
add(date(2026, 10, 30), "REFUND AMAZON.CO.UK", 24.99)

rows.sort(key=lambda r: (r[0], r[1]))
bal = 3610.55
with OUT.open("w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Date", "Description", "Amount", "Balance"])
    for d, desc, amt in rows:
        bal += amt
        w.writerow([d.strftime("%d/%m/%Y"), desc, f"{amt:.2f}", f"{bal:.2f}"])
print(f"wrote {len(rows)} rows to {OUT}")

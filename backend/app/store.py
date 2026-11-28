"""SQLite persistence: subscriptions, cancellation runs, tool-call dedupe, proofs."""
import json
import sqlite3
import time
from contextlib import contextmanager

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS subscriptions (
  id TEXT PRIMARY KEY, merchant TEXT, name TEXT, category TEXT, amount_gbp REAL, frequency TEXT,
  monthly_gbp REAL, last_charge TEXT, next_charge TEXT, is_trial INTEGER, trial_ends TEXT,
  service_key TEXT, status TEXT DEFAULT 'active', data TEXT
);
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY, service_key TEXT, session_id TEXT, status TEXT, started REAL, finished REAL,
  agent_view_url TEXT, share_url TEXT, answer TEXT, error TEXT
);
CREATE TABLE IF NOT EXISTS tool_calls (
  session_id TEXT, call_id TEXT, tool_name TEXT, args TEXT, result TEXT, created REAL,
  PRIMARY KEY (session_id, call_id)
);
CREATE TABLE IF NOT EXISTS cancellations (
  service_key TEXT PRIMARY KEY, confirmation_code TEXT, confirmation_text TEXT, fee_paid_gbp REAL,
  session_id TEXT, created REAL
);
CREATE TABLE IF NOT EXISTS schedules (
  service_key TEXT PRIMARY KEY, schedule_id TEXT, fire_at TEXT, created REAL
);
CREATE TABLE IF NOT EXISTS approvals (
  session_id TEXT, call_id TEXT, question TEXT, options TEXT, answer TEXT, answered_by TEXT, created REAL,
  PRIMARY KEY (session_id, call_id)
);
"""


@contextmanager
def db():
    con = sqlite3.connect(config.DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()


def init():
    config.DATA_DIR.mkdir(exist_ok=True)
    with db() as c:
        c.executescript(SCHEMA)


def rows(sql, *a):
    with db() as c:
        return [dict(r) for r in c.execute(sql, a).fetchall()]


def execute(sql, *a):
    with db() as c:
        c.execute(sql, a)


# --- tool-call dedupe (at-least-once delivery)
def get_tool_result(session_id, call_id):
    r = rows("SELECT result FROM tool_calls WHERE session_id=? AND call_id=?", session_id, call_id)
    return json.loads(r[0]["result"]) if r else None


def save_tool_result(session_id, call_id, tool_name, args, result):
    execute("INSERT OR REPLACE INTO tool_calls VALUES (?,?,?,?,?,?)",
            session_id, call_id, tool_name, json.dumps(args), json.dumps(result), time.time())


# --- cancellations
def record_cancellation(service_key, code, text, fee, session_id):
    execute("INSERT OR REPLACE INTO cancellations VALUES (?,?,?,?,?,?)",
            service_key, code, text, fee or 0, session_id, time.time())
    execute("UPDATE subscriptions SET status='cancelled' WHERE service_key=?", service_key)

"""Listens for Stripe events after the move and keeps Harbourline's own records in step.

- Checks every event's signature, so nobody can fake a "payment succeeded" message
- Records each event id once, because Stripe can send the same event more than once
- invoice.paid: marks the invoice paid in Harbourline's ledger
- invoice.payment_failed: opens a task for the support team, with the old system's customer id, so the first
  failed Stripe charge for a migrated customer gets a human follow-up instead of only automatic retries
- customer.subscription.updated / deleted: keeps the plan and status in step

Run locally: STRIPE_WEBHOOK_SECRET=whsec_... flask --app src/webhooks.py run
"""
from pathlib import Path
import json
import os
import sqlite3
import stripe
from flask import Flask, request

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = """
CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, type TEXT, received_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS invoices (id TEXT PRIMARY KEY, customer TEXT, legacy_id TEXT, amount_paid INTEGER, status TEXT);
CREATE TABLE IF NOT EXISTS support_tasks (invoice TEXT PRIMARY KEY, customer TEXT, legacy_id TEXT, reason TEXT);
CREATE TABLE IF NOT EXISTS subscriptions (id TEXT PRIMARY KEY, customer TEXT, legacy_id TEXT, status TEXT);
"""


def create_app(secret=None, db_path=None):
    app = Flask(__name__)
    secret = secret or os.environ.get("STRIPE_WEBHOOK_SECRET", "")
    db_path = str(db_path or ROOT / "results" / "ledger.sqlite")
    with sqlite3.connect(db_path) as con:
        con.executescript(SCHEMA)

    @app.post("/stripe/webhooks")
    def receive():
        try:
            event = stripe.Webhook.construct_event(request.get_data(), request.headers.get("Stripe-Signature"), secret)
        except (ValueError, stripe.SignatureVerificationError):
            return {"error": "invalid signature"}, 400
        with sqlite3.connect(db_path) as con:
            if con.execute("SELECT 1 FROM events WHERE id = ?", (event.id,)).fetchone():
                return {"status": "already processed"}, 200
            handle(con, event.type, json.loads(request.get_data())["data"]["object"])
            con.execute("INSERT INTO events (id, type) VALUES (?, ?)", (event.id, event.type))
        return {"status": "ok"}, 200

    return app


def handle(con, kind, obj):
    legacy = (obj.get("metadata") or {}).get("legacy_id") or \
        (((obj.get("subscription_details") or {}).get("metadata")) or {}).get("legacy_id")
    if kind == "invoice.paid":
        con.execute("INSERT OR REPLACE INTO invoices VALUES (?, ?, ?, ?, 'paid')",
                    (obj["id"], obj.get("customer"), legacy, obj.get("amount_paid", 0)))
    elif kind == "invoice.payment_failed":
        con.execute("INSERT OR REPLACE INTO invoices VALUES (?, ?, ?, ?, 'failed')",
                    (obj["id"], obj.get("customer"), legacy, 0))
        con.execute("INSERT OR IGNORE INTO support_tasks VALUES (?, ?, ?, ?)",
                    (obj["id"], obj.get("customer"), legacy, "first failed charge after move: call before retries run out"))
    elif kind in ("customer.subscription.updated", "customer.subscription.deleted"):
        con.execute("INSERT OR REPLACE INTO subscriptions VALUES (?, ?, ?, ?)",
                    (obj["id"], obj.get("customer"), legacy, obj.get("status")))


app = create_app() if os.environ.get("STRIPE_WEBHOOK_SECRET") else None

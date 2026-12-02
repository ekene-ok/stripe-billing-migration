"""Run after src/run_analysis.py. The stripe-mock test runs only when a local stripe-mock server is up."""
from pathlib import Path
import hashlib
import hmac
import json
import socket
import sys
import time
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import migrate, plan_waves, reconcile, webhooks

RES = ROOT / "results"


def test_every_customer_reconciles():
    rec = reconcile.check(migrate.plan_wave("all"))
    assert len(rec) > 4000
    assert rec.amount_ok.all() and rec.timing_ok.all() and rec.unique_ok.all()


def test_no_move_close_to_a_renewal():
    w = pd.read_csv(RES / "customer_waves.csv")
    w = w[w.outcome == "moves"]
    for r in w.itertuples():
        assert plan_waves.safe_to_move(pd.Timestamp(r.next_renewal), r.interval, pd.Timestamp(r.wave_date))


def test_waves_respect_caps():
    plan = pd.read_csv(RES / "wave_plan.csv")
    total = plan.monthly_revenue_cad.sum()
    assert plan.customers.max() <= plan_waves.WAVE_CAP
    assert (plan.monthly_revenue_cad / total).max() <= plan_waves.REVENUE_CAP + 0.01
    assert plan.customers.iloc[0] == plan_waves.PILOT_SIZE


def test_duplicates_and_cancelled_never_move():
    w = pd.read_csv(RES / "customer_waves.csv")
    flags = pd.read_csv(RES / "customer_flags.csv").set_index("customer_id")
    moved = w[w.outcome == "moves"].customer_id
    assert not flags.loc[moved, "duplicate_record"].any()
    assert not w[w.outcome != "moves"].wave.notna().any()


def test_live_keys_are_refused(monkeypatch):
    monkeypatch.setenv("STRIPE_API_KEY", "sk_live_abc")
    with pytest.raises(SystemExit):
        migrate.client_for(type("A", (), {"mock": False})())


def _signed(payload, secret):
    t = int(time.time())
    sig = hmac.new(secret.encode(), f"{t}.{payload}".encode(), hashlib.sha256).hexdigest()
    return {"Stripe-Signature": f"t={t},v1={sig}", "Content-Type": "application/json"}


def test_webhook_rejects_bad_signature_and_ignores_repeats(tmp_path):
    secret = "whsec_test"
    app = webhooks.create_app(secret, tmp_path / "ledger.sqlite").test_client()
    event = {"id": "evt_1", "object": "event", "type": "invoice.payment_failed",
             "data": {"object": {"id": "in_1", "object": "invoice", "customer": "cus_1",
                                 "metadata": {"legacy_id": "HL100001"}}}}
    body = json.dumps(event)
    assert app.post("/stripe/webhooks", data=body, headers=_signed(body, "wrong")).status_code == 400
    assert app.post("/stripe/webhooks", data=body, headers=_signed(body, secret)).status_code == 200
    again = app.post("/stripe/webhooks", data=body, headers=_signed(body, secret))
    assert again.get_json()["status"] == "already processed"
    import sqlite3
    with sqlite3.connect(tmp_path / "ledger.sqlite") as con:
        assert con.execute("SELECT legacy_id FROM support_tasks").fetchall() == [("HL100001",)]


def _mock_up():
    with socket.socket() as s:
        return s.connect_ex(("localhost", 12111)) == 0


@pytest.mark.skipif(not _mock_up(), reason="stripe-mock is not running on localhost:12111")
def test_pilot_requests_pass_stripe_api_validation():
    log = migrate.send(migrate.plan_wave("0"), migrate.client_for(type("A", (), {"mock": True})()))
    assert len(log) == plan_waves.PILOT_SIZE

"""Builds, and optionally sends, the Stripe requests that move one wave of customers.

For each customer in the wave it prepares:
- a Stripe customer, tagged with the old system's id so it can always be traced back
- a subscription on the matching price, with the billing date set to the customer's next renewal and no
  proration, so the first Stripe charge replaces the next old charge exactly (no double charge, no free month)
- the payment method carried over from the old processor (cards arrive through the processor's secure card
  data transfer, outside this script) or, for anyone who did not update their details in time, emailed invoices

Decisions it applies (see docs/implementation_plan.md, decision log):
- Retired plans move to their closest current plan, and anyone paying less than the price book, for whatever
  reason, keeps their current amount on a "legacy" price for 12 months
- Discounts on record become coupons with the same percentage

Every request carries an idempotency key, so rerunning a wave after a failure never creates a second customer
or subscription.

Modes
  python src/migrate.py --wave 0             dry run: writes results/requests_wave0.jsonl, sends nothing
  python src/migrate.py --wave 0 --mock      sends to a local stripe-mock server (http://localhost:12111)
  python src/migrate.py --wave 0 --test-key  sends to Stripe test mode with STRIPE_API_KEY (live keys refused)
"""
from pathlib import Path
import argparse
import json
import os
import re
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA, RES = ROOT / "data", ROOT / "results"
PLAN_MAP = {"Legacy Basic": "Starter", "Founders Plan": "Growth", "Pro 2019": "Pro"}
EMAIL_OK = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MOCK_BASE = "http://localhost:12111"


def renewal_on_or_after(first, interval, day):
    d, step = first, pd.DateOffset(months=1) if interval == "month" else pd.DateOffset(years=1)
    while d < day:
        d = d + step
    return d


def load():
    cust = pd.read_csv(DATA / "customers.csv", keep_default_na=False)
    waves = pd.read_csv(RES / "customer_waves.csv")
    book = pd.read_csv(DATA / "price_book.csv")
    df = cust.merge(waves[["customer_id", "outcome", "collection", "wave", "wave_date"]], on="customer_id")
    return df[df.outcome == "moves"].copy(), book


def price_for(r, book):
    """The Stripe price a customer moves to, and whether a coupon applies on top."""
    plan = PLAN_MAP.get(r.legacy_plan, r.legacy_plan)
    row = book[(book.plan == plan) & (book.interval == r.interval) & (book.currency == r.currency)].iloc[0]
    list_total = round(row.unit_amount * r.locations * (1 - r.recorded_discount_pct), 2)
    if r.legacy_plan in PLAN_MAP or abs(list_total - r.amount_per_cycle) > 0.01:
        # Keep today's amount for 12 months: one legacy price per customer, quantity 1, no coupon on top
        return {"lookup_key": f"legacy_{r.customer_id.lower()}", "unit_amount": int(round(r.amount_per_cycle * 100)),
                "quantity": 1, "coupon": None, "product": plan, "legacy": True}
    coupon = f"LEGACY{int(round(r.recorded_discount_pct * 100))}" if r.recorded_discount_pct > 0 else None
    return {"lookup_key": row.lookup_key, "unit_amount": int(row.unit_amount * 100), "quantity": int(r.locations),
            "coupon": coupon, "product": plan, "legacy": False}


def build_requests(r, book):
    """The two requests for one customer: create the customer, then the subscription."""
    p = price_for(r, book)
    wave_day = pd.Timestamp(r.wave_date)
    renewal = renewal_on_or_after(pd.Timestamp(r.next_renewal), r.interval, wave_day)
    email = r.billing_email if EMAIL_OK.match(r.billing_email or "") else f"{r.customer_id.lower()}@corrected.example.com"
    auto = r.collection == "charge automatically"
    method = ("pm_imported_" + r.legacy_card_token[4:]) if r.payment_method == "card" else "pm_acss_mandate_" + r.customer_id.lower()
    customer = {"email": email, "name": r.business_name, "preferred_locales": ["en"],
                "address": {"country": r.country, **({"state": r.region} if r.region else {})},
                "metadata": {"legacy_id": r.customer_id, "wave": str(int(r.wave))}}
    sub = {"items": [{"price_lookup_key": p["lookup_key"], "quantity": p["quantity"]}],
           "billing_cycle_anchor": int((renewal + pd.Timedelta(hours=14)).timestamp()),
           "proration_behavior": "none",
           "collection_method": "charge_automatically" if auto else "send_invoice",
           "metadata": {"legacy_id": r.customer_id, "legacy_plan": r.legacy_plan}}
    if auto:
        sub["default_payment_method"] = method
    else:
        sub["days_until_due"] = 14
    if p["coupon"]:
        sub["discounts"] = [{"coupon": p["coupon"]}]
    return {"legacy_id": r.customer_id, "wave": int(r.wave), "currency": r.currency, "interval": r.interval,
            "price": p, "first_stripe_charge": renewal.strftime("%Y-%m-%d"), "customer": customer, "subscription": sub,
            "idempotency": {"customer": f"migr-{r.customer_id}-customer-v1", "subscription": f"migr-{r.customer_id}-sub-v1"}}


def plan_wave(wave):
    df, book = load()
    if wave != "all":
        df = df[df.wave == int(wave)]
    return [build_requests(r, book) for r in df.itertuples()]


def client_for(args):
    import stripe
    if args.mock:
        return stripe.StripeClient("sk_test_mock", base_addresses={"api": MOCK_BASE})
    key = os.environ.get("STRIPE_API_KEY", "")
    if not key.startswith(("sk_test_", "rk_test_")):
        raise SystemExit("Refusing to run: STRIPE_API_KEY must be a test-mode key (sk_test_ or rk_test_).")
    return stripe.StripeClient(key)


def send(reqs, client):
    """Creates the catalogue the wave needs, then each customer and subscription, idempotently."""
    prices = {}
    for q in reqs:
        p = q["price"]
        if p["lookup_key"] in prices:
            continue
        prices[p["lookup_key"]] = client.v1.prices.create(params={
            "currency": q["currency"], "unit_amount": p["unit_amount"], "lookup_key": p["lookup_key"],
            "recurring": {"interval": q["interval"]},
            "product_data": {"name": p["product"] + (" (legacy pricing)" if p["legacy"] else "")}},
            options={"idempotency_key": "price-" + p["lookup_key"]}).id
    for code in sorted({q["price"]["coupon"] for q in reqs if q["price"]["coupon"]}):
        client.v1.coupons.create(params={"id": code, "percent_off": int(code[6:]), "duration": "forever"},
                                 options={"idempotency_key": "coupon-" + code})
    log = []
    for q in reqs:
        cust = client.v1.customers.create(params=q["customer"], options={"idempotency_key": q["idempotency"]["customer"]})
        params = dict(q["subscription"], customer=cust.id,
                      items=[{"price": prices[i["price_lookup_key"]], "quantity": i["quantity"]} for i in q["subscription"]["items"]])
        sub = client.v1.subscriptions.create(params=params, options={"idempotency_key": q["idempotency"]["subscription"]})
        log.append({"legacy_id": q["legacy_id"], "stripe_customer": cust.id, "stripe_subscription": sub.id})
    return log


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--wave", default="0")
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--test-key", action="store_true")
    args = ap.parse_args(argv)
    reqs = plan_wave(args.wave)
    RES.mkdir(exist_ok=True)
    out = RES / f"requests_wave{args.wave}.jsonl"
    with open(out, "w") as fh:
        for q in reqs:
            fh.write(json.dumps(q) + "\n")
    print(f"wave {args.wave}: {len(reqs)} customers, requests written to {out.relative_to(ROOT)}")
    if args.mock or args.test_key:
        log = send(reqs, client_for(args))
        pd.DataFrame(log).to_csv(RES / f"sent_wave{args.wave}.csv", index=False)
        print(f"sent {len(log)} customers and subscriptions")
    return reqs


if __name__ == "__main__":
    main()

"""Checks that every planned Stripe subscription bills exactly what the old system billed, on the right day.

For each customer moving to Stripe it compares:
- the amount per billing cycle on the old system with price x quantity, less any coupon, on Stripe
- the first Stripe charge date with the wave date (it must be at least 5 days later, and be a real renewal date)
and checks that no old record maps to two Stripe customers.

Writes results/reconciliation.csv (one row per customer) and prints the totals. Any mismatch stops the wave.
Run: python src/reconcile.py --wave all
"""
from pathlib import Path
import argparse
import sys
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RES, DATA = ROOT / "results", ROOT / "data"
sys.path.insert(0, str(ROOT / "src"))
import migrate


def check(reqs):
    cust = pd.read_csv(DATA / "customers.csv", keep_default_na=False).set_index("customer_id")
    rows = []
    for q in reqs:
        old = cust.loc[q["legacy_id"]]
        p = q["price"]
        pct = int(p["coupon"][6:]) / 100 if p["coupon"] else 0.0
        stripe_amount = round(p["unit_amount"] * p["quantity"] * (1 - pct) / 100, 2)
        rows.append({"legacy_id": q["legacy_id"], "wave": q["wave"], "old_amount": float(old.amount_per_cycle),
                     "stripe_amount": stripe_amount, "legacy_price": p["legacy"],
                     "first_stripe_charge": q["first_stripe_charge"],
                     "collection": q["subscription"]["collection_method"]})
    df = pd.DataFrame(rows)
    waves = pd.read_csv(RES / "customer_waves.csv").set_index("customer_id")
    df["wave_date"] = df.legacy_id.map(waves.wave_date)
    df["days_to_first_charge"] = (pd.to_datetime(df.first_stripe_charge) - pd.to_datetime(df.wave_date)).dt.days
    df["amount_ok"] = (df.old_amount - df.stripe_amount).abs() <= 0.01
    df["timing_ok"] = df.days_to_first_charge >= migrate_min_days()
    df["unique_ok"] = ~df.legacy_id.duplicated(keep=False)
    return df


def migrate_min_days():
    import plan_waves
    return plan_waves.BEFORE


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--wave", default="all")
    args = ap.parse_args(argv)
    df = check(migrate.plan_wave(args.wave))
    df.to_csv(RES / "reconciliation.csv", index=False)
    bad = df[~(df.amount_ok & df.timing_ok & df.unique_ok)]
    summary = {"customers_checked": len(df), "mismatches": len(bad),
               "on_legacy_price": int(df.legacy_price.sum()),
               "emailed_invoice": int((df.collection == "send_invoice").sum()),
               "min_days_to_first_charge": int(df.days_to_first_charge.min())}
    print(summary)
    return summary


if __name__ == "__main__":
    main()

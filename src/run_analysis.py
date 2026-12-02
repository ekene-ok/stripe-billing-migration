"""Runs the readiness audit and the wave plan in order, then writes the headline numbers.

1. src/generate_data.py   made-up billing records (if missing)
2. sql/*.sql              readiness flags, summary, blockers and hidden discounts
3. src/plan_waves.py      weekly waves that respect every customer's renewal date
4. src/migrate.py         Stripe requests for the pilot wave (dry run: written to results/, nothing sent)
5. src/reconcile.py       checks every planned Stripe subscription bills what the old system billed

Run: python src/run_analysis.py
"""
from pathlib import Path
import sys
import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA, SQL, RES = ROOT / "data", ROOT / "sql", ROOT / "results"
sys.path.insert(0, str(ROOT / "src"))
import generate_data, plan_waves, migrate, reconcile


def main():
    RES.mkdir(exist_ok=True)
    if not (DATA / "customers.csv").exists():
        generate_data.main()
    con = duckdb.connect()
    for t in ("customers", "price_book"):
        con.execute(f"CREATE TABLE {t} AS SELECT * FROM read_csv_auto('{DATA / (t + '.csv')}')")
    out = {}
    for f in sorted(SQL.glob("*.sql")):
        stem = f.stem.split("_", 1)[1]
        df = con.execute(f.read_text()).df()
        df.to_csv(RES / f"{stem}.csv", index=False)
        con.register(stem, df)
        out[stem] = df
    flags, plan = plan_waves.main(pd.read_csv(RES / "customer_flags.csv"))
    migrate.main(["--wave", "0"])
    rec = reconcile.main(["--wave", "all"])

    s = out["readiness_summary"].set_index("readiness")
    moving = flags[flags.outcome == "moves"]
    head = {
        "customer_records": int(s.customers.sum()),
        "ready_as_is_share": float(s.loc["ready as is", "share_of_customers"]),
        "harbourline_fixes_share": float(s.loc["Harbourline fixes", "share_of_customers"]),
        "customer_must_act_share": float(s.loc["customer must act", "share_of_customers"]),
        "past_due_share": float(s.loc["wait: past due on old system", "share_of_customers"]),
        "monthly_revenue_cad": float(s.monthly_revenue_cad.sum()),
        "hidden_discount_customers": int(out["hidden_discounts"].customers[0]),
        "hidden_discount_monthly_cad": float(out["hidden_discounts"].monthly_increase_cad_if_dropped[0]),
        "customers_moving": int(len(moving)),
        "waves_including_pilot": int(plan.wave.nunique()),
        "last_wave": plan.wave_date.iloc[-1],
        "emailed_invoice_customers": int((moving.collection == "emailed invoice").sum()),
        "duplicates_merged": int((flags.outcome == "merged into the original record").sum()),
        "cancelled_past_due": int((flags.outcome == "cancelled on the old system").sum()),
        "reconcile_mismatches": int(rec["mismatches"]),
    }
    pd.Series(head).to_csv(RES / "headline_numbers.csv", header=["value"])
    print(pd.Series(head).to_string())


if __name__ == "__main__":
    main()

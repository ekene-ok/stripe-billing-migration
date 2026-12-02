"""Charts for the README. Run after src/run_analysis.py. CHART_THEME=dark writes the dark versions."""
from pathlib import Path
import sys
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import brand_style as b

RES, OUT = ROOT / "results", ROOT / "charts"
HL = b.PROJECT["stripe-billing-migration"]
SRC = "made-up Harbourline billing records, 4,284 customer records"
OWNER = {"Harbourline": "Harbourline fixes", "Customer": "customer must act", "Wait": "wait for payment"}


def main():
    OUT.mkdir(exist_ok=True)
    s = pd.read_csv(RES / "readiness_summary.csv").set_index("readiness")
    ready = s.loc["ready as is", "share_of_customers"]

    # 1. Readiness: what stops the rest
    bl = pd.read_csv(RES / "blockers.csv")
    fig, ax = b.chart(height=6.2, label_in=3.4)
    b.titles(fig, f"About {ready:.0%} of customers can move to Stripe as they are",
             "Customer records affected by each problem; a record can have more than one")
    b.hbar(ax, list(bl.blocker), list(bl.customers), {0}, lambda v: f"{v:,.0f}", HL,
           sublabels=[OWNER[o] for o in bl.owner], room=0.55)
    b.note_after(ax, f"{bl.customers[0]:,.0f}", "keep their price for a year")
    b.credit(fig, SRC)
    b.save(fig, OUT / "01_readiness.png")

    # 2. Wave plan: steady pace, no wave over the revenue cap
    w = pd.read_csv(RES / "wave_plan.csv")
    share = w.monthly_revenue_cad / w.monthly_revenue_cad.sum()
    dates = pd.to_datetime(w.wave_date)
    labels = ["Pilot\n" + dates[0].strftime("%b %-d")] + [d.strftime("%b %-d") for d in dates[1:]]
    at_cap = {i for i, v in enumerate(share) if v >= 0.14}
    fig, ax = b.chart(height=5.2, label_in=0.0, xaxis=True)
    b.titles(fig, f"All customers move by {dates.iloc[-1].strftime('%B %-d')}, at most 15% of revenue per wave",
             f"Share of monthly revenue moved to Stripe in each weekly wave, {w.customers.sum():,} customers in all")
    b.vbar(ax, labels, list(share), at_cap, lambda v: "<1%" if v < 0.005 else f"{v:.0%}", HL, ymax=0.17)
    b.credit(fig, SRC)
    b.save(fig, OUT / "02_wave_plan.png")

    # 3. Readiness by revenue (technical section)
    order = ["ready as is", "Harbourline fixes", "customer must act", "wait: past due on old system"]
    names = ["Ready as is", "Harbourline fixes the record", "Customer must act", "Past due: wait for payment"]
    fig, ax = b.chart(height=4.2, label_in=2.6)
    b.titles(fig, "Ready customers hold about two thirds of monthly revenue",
             "Share of monthly revenue in each readiness group")
    b.hbar(ax, names, [s.loc[o, "share_of_revenue"] for o in order], {0}, lambda v: f"{v:.0%}", HL)
    b.credit(fig, SRC)
    b.save(fig, OUT / "03_readiness_by_revenue.png")


if __name__ == "__main__":
    main()

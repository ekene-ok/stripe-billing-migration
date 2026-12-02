"""Plans the move to Stripe in weekly waves, so no customer is charged twice or missed.

Rules
- A pilot of 50 ready customers moves first (1 Feb 2027). Each has a renewal 5 to 12 days later, so the first
  real Stripe charges land before the go/no-go meeting on 15 Feb
- Never move a customer within 5 days before a renewal, or within 2 days after one (the old charge must settle).
  Their first Stripe charge is simply their next renewal, so nobody pays twice or gets a free month
- At most 700 customers a wave, the most the support team can answer questions for in a week, and at most 15%
  of monthly revenue, so one bad wave can never put a large share of revenue at risk
- Ready customers can move from 15 Feb. Records Harbourline fixes (duplicates merged, retired plans mapped,
  hidden discounts decided, addresses filled) can move from 1 Mar
- Customers who must act (new card, valid email, bank debit mandate) move once they respond. Response times are
  an assumption: a median of 2 weeks from outreach on 1 Feb. Anyone who has not responded by 5 Apr moves on
  emailed invoices instead of automatic charges, so the old system can still close on time
- Past-due accounts finish collections on the old system first. Assumed 60% pay within 4 weeks and then move;
  the rest are cancelled on the old system and never moved
- Within a wave, smaller accounts go first; the largest accounts move last, with their account manager

Writes results/customer_waves.csv and results/wave_plan.csv. Run after the SQL step (src/run_analysis.py).
"""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
SEED = 7
PILOT_DATE, GO_LIVE, FIX_READY, OUTREACH, INVOICE_FALLBACK = (pd.Timestamp(d) for d in
    ("2027-02-01", "2027-02-15", "2027-03-01", "2027-02-01", "2027-04-05"))
PILOT_SIZE, WAVE_CAP, REVENUE_CAP, BEFORE, AFTER = 50, 700, 0.15, 5, 2
MEDIAN_RESPONSE_DAYS, PAST_DUE_RECOVERY, RECOVERY_DAYS = 14, 0.60, 28


def renewal_on_or_after(first, interval, day):
    """The renewal date on or after `day`, rolling a known renewal forward by months or years."""
    d, step = first, pd.DateOffset(months=1) if interval == "month" else pd.DateOffset(years=1)
    while d < day:
        d = d + step
    return d


def safe_to_move(first, interval, day):
    nxt = renewal_on_or_after(first, interval, day)
    prev = nxt - (pd.DateOffset(months=1) if interval == "month" else pd.DateOffset(years=1))
    return (nxt - day).days >= BEFORE and (day - prev).days >= AFTER


def main(flags=None):
    rng = np.random.default_rng(SEED)
    f = flags if flags is not None else pd.read_csv(RES / "customer_flags.csv")
    f = f.copy()
    f["next_renewal"] = pd.to_datetime(f.next_renewal)
    f["collection"] = "charge automatically"
    f["eligible_from"] = pd.NaT
    f["outcome"] = "moves"

    dup = f.duplicate_record.astype(bool)
    f.loc[dup, "outcome"] = "merged into the original record"
    grp = f.readiness
    f.loc[~dup & (grp == "ready as is"), "eligible_from"] = GO_LIVE
    f.loc[~dup & (grp == "Harbourline fixes"), "eligible_from"] = FIX_READY

    act = ~dup & (grp == "customer must act")
    days = rng.exponential(MEDIAN_RESPONSE_DAYS / np.log(2), act.sum())
    responded = OUTREACH + pd.to_timedelta(np.ceil(days), unit="D")
    late = responded > INVOICE_FALLBACK
    f.loc[act, "eligible_from"] = np.where(late, INVOICE_FALLBACK, np.maximum(responded, FIX_READY))
    f.loc[f.index[act][late], "collection"] = "emailed invoice"

    due = ~dup & (grp == "wait: past due on old system")
    pays = rng.random(due.sum()) < PAST_DUE_RECOVERY
    paid_on = OUTREACH + pd.to_timedelta(rng.integers(1, RECOVERY_DAYS + 1, due.sum()), unit="D")
    f.loc[f.index[due][pays], "eligible_from"] = np.maximum(paid_on[pays], FIX_READY)
    f.loc[f.index[due][~pays], "outcome"] = "cancelled on the old system"

    # Pilot: ready monthly customers renewing 5 to 12 days after the pilot date
    f["wave_date"] = pd.NaT
    cand = f[(~dup) & (grp == "ready as is") & (f.interval == "month")].copy()
    gap = cand.apply(lambda r: (renewal_on_or_after(r.next_renewal, r.interval, PILOT_DATE) - PILOT_DATE).days, axis=1)
    cand = cand[(gap >= BEFORE) & (gap <= 12)]
    pilot = cand.sample(PILOT_SIZE, random_state=SEED).index
    f.loc[pilot, "wave_date"] = PILOT_DATE

    waiting = f[(f.outcome == "moves") & f.wave_date.isna()].sort_values("mrr_cad").index.tolist()
    cap_rev = REVENUE_CAP * f.loc[f.outcome == "moves", "mrr_cad"].sum()
    day = GO_LIVE
    while waiting:
        moved, rev = [], 0.0
        for i in waiting:
            if len(moved) >= WAVE_CAP:
                break
            r = f.loc[i]
            if rev + r.mrr_cad > cap_rev and moved:
                continue
            if r.eligible_from <= day and safe_to_move(r.next_renewal, r.interval, day):
                moved.append(i)
                rev += r.mrr_cad
        f.loc[moved, "wave_date"] = day
        waiting = [i for i in waiting if i not in set(moved)]
        day += pd.Timedelta(days=7)

    f["wave"] = f.wave_date.rank(method="dense").astype("Int64") - 1
    cols = ["customer_id", "readiness", "outcome", "collection", "wave", "wave_date", "mrr_cad", "interval",
            "next_renewal"]
    f[cols].to_csv(RES / "customer_waves.csv", index=False)

    moving = f[f.outcome == "moves"]
    plan = (moving.groupby(["wave", "wave_date"])
            .agg(customers=("customer_id", "size"), monthly_revenue_cad=("mrr_cad", "sum"),
                 emailed_invoice=("collection", lambda s: (s == "emailed invoice").sum()))
            .reset_index())
    plan["monthly_revenue_cad"] = plan.monthly_revenue_cad.round()
    plan["share_of_revenue_moved"] = (plan.monthly_revenue_cad.cumsum() / moving.mrr_cad.sum()).round(3)
    plan["wave_date"] = plan.wave_date.dt.strftime("%Y-%m-%d")
    plan.to_csv(RES / "wave_plan.csv", index=False)
    print(plan.to_string(index=False))
    print(f.outcome.value_counts().to_string())
    return f, plan


if __name__ == "__main__":
    main()

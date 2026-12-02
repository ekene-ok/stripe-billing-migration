"""Made-up billing records for Harbourline, a fictional appointment-booking software company.

Harbourline bills about 4,200 businesses (clinics, salons, studios) in Canada and the US through an old payment
processor and a homegrown invoicing tool. Before moving them to Stripe, the records carry the problems real
billing data usually has. Each one is planted at a known rate so the readiness audit can be checked:

- duplicate customer records (same business, two rows)
- missing or invalid billing email
- card that expires before the next renewal
- price charged differs from the price book with no discount on record ("hidden discount")
- retired plan name with no current equivalent
- account already past due on the old system
- billing address missing the province or state needed for sales tax
- Canadian bank debit customers, who must agree to a new debit mandate with Stripe

Writes data/customers.csv and data/price_book.csv. Run: python src/generate_data.py
"""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SEED = 2026
N = 4_200
TODAY = pd.Timestamp("2026-12-02")

PLANS = {"Starter": 49, "Growth": 129, "Pro": 299}            # monthly list price per location
ANNUAL_MONTHS = 10                                             # annual plans pay for 10 months, get 12
RETIRED = ["Legacy Basic", "Founders Plan", "Pro 2019"]
RATES = {"duplicate": 0.02, "bad_email": 0.03, "card_expires": 0.06, "hidden_discount": 0.09,
         "retired_plan": 0.04, "past_due": 0.05, "address_incomplete": 0.07, "bank_debit_ca": 0.10}


def main():
    rng = np.random.default_rng(SEED)
    DATA.mkdir(exist_ok=True)
    n = N
    country = rng.choice(["CA", "US"], n, p=[0.45, 0.55])
    plan = rng.choice(list(PLANS), n, p=[0.5, 0.35, 0.15])
    interval = rng.choice(["month", "year"], n, p=[0.78, 0.22])
    locations = np.clip(rng.geometric(0.55, n), 1, 12)
    list_monthly = np.array([PLANS[p] for p in plan]) * locations

    retired = rng.random(n) < RATES["retired_plan"]
    legacy_plan = np.where(retired, rng.choice(RETIRED, n), plan)

    # Recorded discounts (in the old system) and hidden ones (charged lower, nothing on record)
    recorded = np.where(rng.random(n) < 0.12, rng.choice([0.10, 0.15, 0.20], n), 0.0)
    hidden = (rng.random(n) < RATES["hidden_discount"]) & (recorded == 0)
    hidden_pct = np.where(hidden, rng.choice([0.05, 0.10, 0.25, 0.30], n), 0.0)
    charged_monthly = np.round(list_monthly * (1 - recorded) * (1 - hidden_pct), 2)
    amount_per_cycle = np.where(interval == "year", charged_monthly * ANNUAL_MONTHS, charged_monthly)
    mrr = np.where(interval == "year", amount_per_cycle / 12, amount_per_cycle).round(2)

    # Next renewal: monthly within 30 days, annual within the year
    next_renewal = TODAY + pd.to_timedelta(np.where(interval == "month", rng.integers(1, 31, n), rng.integers(1, 366, n)), unit="D")

    bank_debit = (country == "CA") & (rng.random(n) < RATES["bank_debit_ca"])
    method = np.where(bank_debit, "bank_debit", "card")
    expires_soon = (method == "card") & (rng.random(n) < RATES["card_expires"])
    # Card expiry: month end; for the planted ones, before the first renewal after the move window
    exp = np.where(expires_soon, rng.integers(0, 3, n), rng.integers(4, 48, n))
    card_expiry = [(TODAY + pd.DateOffset(months=int(m))).strftime("%Y-%m") if mt == "card" else ""
                   for m, mt in zip(exp, method)]

    names = [f"{a} {b}" for a, b in zip(rng.choice(["Maple", "Harbour", "Cedar", "Summit", "Willow", "Granite", "Lakeside",
                                                   "Northern", "Bright", "Riverbend", "Oakridge", "Bayview"], n),
                                        rng.choice(["Dental", "Physio", "Salon", "Yoga Studio", "Barbers", "Clinic", "Spa",
                                                   "Vet Care", "Fitness", "Tutoring", "Massage", "Optometry"], n))]
    cid = [f"HL{100000 + i}" for i in range(n)]
    email = [f"billing{i}@example.com" for i in range(n)]
    bad = rng.random(n) < RATES["bad_email"]
    email = [rng.choice(["", "billing@", "frontdesk.example.com"]) if b else e for e, b in zip(email, bad)]
    region_ok = rng.random(n) >= RATES["address_incomplete"]
    province = np.where(country == "CA", rng.choice(["ON", "BC", "AB", "QC", "NS", "MB"], n), rng.choice(["NY", "CA", "TX", "FL", "WA", "IL"], n))
    status = np.where(rng.random(n) < RATES["past_due"], "past_due", "active")

    df = pd.DataFrame({
        "customer_id": cid, "business_name": names, "billing_email": email, "country": country,
        "currency": np.where(country == "CA", "cad", "usd"), "region": np.where(region_ok, province, ""),
        "legacy_plan": legacy_plan, "interval": interval, "locations": locations,
        "recorded_discount_pct": recorded, "amount_per_cycle": amount_per_cycle.round(2), "mrr": mrr,
        "next_renewal": next_renewal.strftime("%Y-%m-%d"), "payment_method": method, "card_expiry": card_expiry,
        "status": status, "legacy_card_token": [f"lgc_{rng.integers(10**9, 10**10)}" if m == "card" else "" for m in method],
    })
    # Duplicates: a second row for the same business with a new id and the same email
    dup = df.sample(frac=RATES["duplicate"], random_state=SEED).copy()
    dup["customer_id"] = [f"HL{900000 + i}" for i in range(len(dup))]
    df = pd.concat([df, dup], ignore_index=True)
    df.to_csv(DATA / "customers.csv", index=False)

    book = pd.DataFrame([{"plan": p, "interval": iv, "currency": c,
                          "unit_amount": PLANS[p] * (ANNUAL_MONTHS if iv == "year" else 1),
                          "lookup_key": f"{p.lower()}_{iv}_{c}"}
                         for p in PLANS for iv in ("month", "year") for c in ("cad", "usd")])
    book.to_csv(DATA / "price_book.csv", index=False)
    print(f"{len(df):,} customer rows, {df.mrr.sum():,.0f} in monthly recurring revenue")


if __name__ == "__main__":
    main()

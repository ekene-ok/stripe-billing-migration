# How do you move 4,200 paying customers to Stripe without a missed or double charge?

**In one line:** about 65% of customers can move as they are. Fixing the rest first and moving in small weekly waves gets everyone across in 11 weeks, with every planned charge matching the old one to the cent.

Harbourline is a made-up company that sells booking software to about 4,200 clinics, salons and studios in Canada and the US. It bills about $1.0M CAD a month through an old payment system. This project plans the move to Stripe the way an implementation team would: check the records, decide what to fix, plan the order, and prove nothing changes for the customer. The data is made up, with common billing problems planted at known rates. The integration code runs against Stripe's own test tools.

## What I found

- **Two in three customers are ready to move as they are.** Of the rest, 17% have record problems the company can fix. Another 13% must do something themselves, and 5% are behind on payments
- **The biggest problem is hidden discounts.** 361 customers pay less than the price list, with no discount on record. Charging list price during the move would add $15.6K a month, but it would mix two changes and invite cancellations. They keep their price for a year
- **Timing prevents double charges.** Each customer's first Stripe charge lands on their usual renewal date. Nobody moves within 5 days before a renewal, so no one pays twice or gets a free month
- **Small waves limit the damage.** A 50-customer pilot goes first. After that, no wave moves more than 700 customers or 15% of revenue

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="charts/01_readiness_dark.png">
  <img alt="About 65% of customers can move to Stripe as they are" src="charts/01_readiness.png">
</picture>

**How to read it:** each bar counts customers with one problem. The small grey line under each says who has to fix it.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="charts/02_wave_plan_dark.png">
  <img alt="All customers move by April 19, at most 15% of revenue per wave" src="charts/02_wave_plan.png">
</picture>

**How to read it:** each bar is one weekly move. The largest accounts go last, so the later bars hit the 15% limit with fewer customers.

## What I'd do

1. **Run the pilot on 1 February** with 50 ready customers whose renewals fall within two weeks. Go ahead only if their first charges work
2. **Fix records and contact customers in parallel,** so both groups are ready by March
3. **Treat billing as live after the last wave.** Watch first-charge failures and early cancellations for 90 days

## Why it matters

Billing errors cost trust fast. One double charge across 4,000 customers fills the support queue for a week.

## Words used here

- **Renewal:** the date a customer is charged for their next month or year
- **Wave:** a group of customers moved on the same day
- **Pilot:** a small first wave that tests the process before everyone else moves

<details>
<summary><b>The full analysis: method, detail and how to run it</b> (for technical readers)</summary>

### Method

1. `src/generate_data.py` makes 4,284 billing records (including 84 duplicates) with eight problems planted at known rates
2. `sql/01_customer_flags.sql` flags each problem per record in DuckDB and assigns a readiness group; `02` to `04` summarise them
3. `src/plan_waves.py` schedules weekly waves under the rules in its header: renewal window, wave and revenue caps, fix and response dates
4. `src/migrate.py` builds the Stripe requests for each customer: customer, subscription on the right price, `billing_cycle_anchor` on the next renewal with `proration_behavior: none`, coupon or legacy price, payment method or emailed invoices, and idempotency keys. Dry run by default; `--mock` sends to a local stripe-mock server; `--test-key` sends to Stripe test mode and refuses live keys
5. `src/reconcile.py` checks every customer: Stripe amount per cycle equals the old amount, first charge at least 5 days after the move, one Stripe customer per record
6. `src/webhooks.py` verifies event signatures, records each event once, keeps the ledger in step, and opens a support task on any failed first charge

### Results

| Readiness group | Records | Share | Monthly revenue (CAD) |
|---|---|---|---|
| Ready as is | 2,791 | 65% | $678K |
| Harbourline fixes the record | 710 | 17% | $153K |
| Customer must act | 557 | 13% | $117K |
| Past due: wait for payment | 226 | 5% | $51K |

| Problem | Records | Who fixes it |
|---|---|---|
| Price below list, no discount on record | 361 | Harbourline |
| Address missing province or state | 299 | Harbourline |
| Card expires before first Stripe charge | 271 | Customer |
| Past due on old system | 226 | Wait for payment |
| Bank debit needs a new mandate | 188 | Customer |
| Retired plan name | 187 | Harbourline |
| Missing or invalid billing email | 137 | Customer |
| Duplicate record | 84 | Harbourline |

- 4,114 customers move: 84 duplicates are merged, and 86 past-due accounts (an assumed 40%) are cancelled on the old system
- 519 customers move to a legacy price that keeps their current amount; 21 who never responded move on emailed invoices
- Reconciliation: 0 mismatches across all 4,114 customers. Every request for all 11 waves also passed Stripe's API validation in stripe-mock
- USD amounts are shown in CAD at a fixed 1.38

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="charts/03_readiness_by_revenue_dark.png">
  <img alt="Ready customers hold about two thirds of monthly revenue" src="charts/03_readiness_by_revenue.png">
</picture>

### Implementation documents

- [Implementation plan](docs/implementation_plan.md): scope, timeline, owners, decision log, risk register, go/no-go
- [Cutover runbook](docs/cutover_runbook.md): each wave step by step, with stop conditions and rollback
- [Change management](docs/change_management.md): customers, finance, support and sales
- [Launch metrics](docs/launch_metrics.md): how to tell the move worked after the last wave

### What would change the answer

- **Customer response times** are an assumption (a median of 2 weeks). Slower responses push more customers onto emailed invoices, not past the deadline
- **Card transfer:** cards move through the processors' secure transfer, outside this code. Any cards that fail to match go to outreach and delay their wave
- **Repricing:** if leadership decides to end hidden discounts during the move, those 361 customers need their own notice period and should move in the last waves

### How to run it

```bash
pip install -r requirements.txt
python src/run_analysis.py          # data, readiness audit, waves, pilot requests (dry run), reconciliation
python src/make_charts.py           # charts; CHART_THEME=dark for dark versions
pytest -q tests                     # 7 tests; the Stripe API check runs if stripe-mock is up
# optional: validate requests against Stripe's API schema
stripe-mock &                       # https://github.com/stripe/stripe-mock
python src/migrate.py --wave all --mock
```

### Repo contents

- `src/` data, waves, migration, reconciliation, webhooks, charts
- `sql/` readiness audit in DuckDB
- `docs/` plan, runbook, change management, launch metrics
- `results/` outputs, including `requests_wave0.jsonl` (the pilot's Stripe requests)
- `tests/` reconciliation, renewal window, caps, live-key refusal, webhook signatures and repeats

### Limitations

- Made-up data; real billing records will have problems this one does not
- Taxes, one-time charges and refunds are out of scope
- The webhook handler stores events in SQLite to show the logic; production would use the company's database and a queue

### Tools used

Python, pandas, DuckDB SQL, Stripe Python library, stripe-mock, Flask, pytest, matplotlib

</details>

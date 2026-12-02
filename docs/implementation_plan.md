# Implementation plan: Harbourline billing to Stripe

Harbourline (fictional) sells appointment-booking software to about 4,200 clinics, salons and studios in Canada and the US. It bills them through an old payment processor and a homegrown invoicing tool, about $1.0M CAD a month. This plan moves every paying customer to Stripe Billing without a missed or double charge, and switches off the old system by the end of May 2027.

## Scope

**In scope**
- Subscription billing for all active customers (monthly and annual, CAD and USD)
- Card details, moved through the old processor's secure card data transfer to Stripe
- Canadian bank debit customers, who agree to a new debit mandate with Stripe
- Webhooks that keep Harbourline's own ledger and support tools in step
- Reconciliation before every wave and after every first charge

**Out of scope (later phases)**
- Price changes, including hidden discounts (see decision 2)
- Sales tax automation (addresses are completed now so it can be switched on later)
- One-time charges and refunds older than 90 days, which stay on the old system until it closes

## Timeline

| Phase | Dates | What happens | Exit check |
|---|---|---|---|
| 1. Discovery and design | 7 Dec to 8 Jan | Map plans, prices, discounts and payment methods; agree the decisions below | Decision log signed off by Finance and Product |
| 2. Build and test | 4 Jan to 29 Jan | Catalogue, migration script, webhooks, reconciliation; full dry run of every wave in Stripe test mode | All requests pass test mode; zero reconciliation mismatches |
| 3. Data clean-up and outreach | 11 Jan to 5 Apr | Merge duplicates, map retired plans, fill addresses; email customers who must act | Each fixed record passes the readiness audit |
| 4. Pilot | 1 Feb to 15 Feb | 50 ready customers whose renewals fall 5 to 12 days later | Go/no-go on 15 Feb (below) |
| 5. Waves | 15 Feb to 19 Apr | Weekly waves of up to 700 customers and 15% of revenue | Reconciliation and first-charge checks after each wave |
| 6. Close the old system | 20 Apr to 31 May | Final old invoices settle, refunds handled, read-only archive kept | Old system balance is zero; contract ended |

## Owners

| Work | Owner | Consulted | Informed |
|---|---|---|---|
| Plan, timeline, go/no-go | Implementation lead | Finance, Support, Engineering | Leadership |
| Migration script, webhooks | Harbourline engineering | Implementation lead | Support |
| Card data transfer | Old processor and Stripe | Harbourline finance | Implementation lead |
| Data clean-up | Billing operations | Account managers | Implementation lead |
| Customer emails and calls | Customer success | Marketing, Support | Account managers |
| Reconciliation sign-off | Finance | Implementation lead | Leadership |

## Decision log

| # | Decision | Why | Date |
|---|---|---|---|
| 1 | First Stripe charge lands on each customer's existing renewal date, with no proration | Customers see no change in date or amount, so no double charge and no free month | 14 Dec |
| 2 | Customers paying below the price book keep their current amount for 12 months on a legacy price | Raising prices during the move would mix two changes, add support load and churn, and make billing errors hard to spot. A separate repricing project can recover about $15.6K CAD a month later | 18 Dec |
| 3 | Retired plans move to their closest current plan, at their current amount | Same reason as decision 2 | 18 Dec |
| 4 | Discounts on record become coupons with the same percentage | Keeps the discount visible and easy to end on purpose | 18 Dec |
| 5 | Past-due accounts finish collections on the old system before they move | Moving a debt between systems confuses customers and the ledger | 21 Dec |
| 6 | Customers who have not updated their details by 5 Apr move on emailed invoices | The old system can still close on time, and nobody is dropped | 8 Jan |
| 7 | No wave larger than 700 customers or 15% of monthly revenue | Matches support capacity; a bad wave can never put most of the revenue at risk | 8 Jan |

## Risk register

| Risk | Likelihood | Impact | Mitigation | Owner |
|---|---|---|---|---|
| Customer charged twice (old and Stripe) | Low | High | Old subscription cancelled in the same step as the Stripe one is created; reconciliation blocks any wave with a mismatch | Engineering |
| Card transfer misses some cards | Medium | High | Match transferred cards to customers before each wave; customers without a card go to outreach | Billing operations |
| More first charges fail than on the old system | Medium | Medium | Webhook opens a support task on the first failed charge; compare failure rate with the old system weekly | Customer success |
| Bank debit customers do not sign new mandates | Medium | Medium | Outreach from 1 Feb, reminders at 1 and 3 weeks, emailed invoices as the fallback | Customer success |
| Support flooded with questions | Medium | Medium | Wave cap of 700; help article and email in advance; support briefed before each wave | Support lead |
| Old system closes before final refunds | Low | Medium | Six-week run-off after the last wave | Finance |

## Go/no-go for the full rollout (15 Feb)

All must be true:
- At least 48 of 50 pilot first charges succeeded, and every failure has a support task with a known cause
- Zero double charges and zero reconciliation mismatches
- Pilot customers raised fewer than 5 billing tickets in total
- Webhooks processed every pilot event once, with none missing in the ledger
- Finance confirms Stripe payouts match the ledger for the pilot

If any check fails, the next wave waits a week and the cause is fixed first.

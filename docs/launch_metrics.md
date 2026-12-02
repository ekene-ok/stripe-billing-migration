# Launch metrics

The move is not done when the last wave runs. It is done when billing on Stripe works at least as well as it did before.

| Measure | Target | When | Source |
|---|---|---|---|
| Share of planned monthly revenue billed on Stripe | 15% by 1 Mar, 60% by 22 Mar, 99% by 19 Apr | Weekly | Wave plan against Stripe invoices |
| First-charge success rate for migrated customers | At least the old system's rate for the same month | Each wave, 2 weeks after | Webhook ledger |
| Double charges | Zero | Daily | Reconciliation |
| Billing tickets per 100 migrated customers | Under 3 | Weekly | Support tool |
| Customers on emailed invoices | Under 1% of customers | 5 Apr | Wave plan |
| Customers who cancel within 60 days of moving | No higher than the same months last year | 30, 60 and 90 days after each wave | Stripe subscriptions |

The last two lines catch the quiet failures: customers who never update a card, and customers for whom the move was the push to leave.

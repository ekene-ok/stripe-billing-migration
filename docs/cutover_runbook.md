# Cutover runbook: one wave

Run every Monday a wave is due. Each step has an owner and a stop condition.

## Friday before the wave

1. **Freeze the wave list** (implementation lead). Rerun `python src/run_analysis.py` and confirm the wave's customers in `results/customer_waves.csv`
2. **Dry run** (engineering). `python src/migrate.py --wave N` writes the requests to `results/requests_waveN.jsonl`. Spot-check five customers by hand: amount, billing date, payment method
3. **Reconcile** (finance). `python src/reconcile.py --wave N` must report zero mismatches. **Stop** if it does not
4. **Card match** (billing operations). Every card customer in the wave has a transferred card. Anyone missing moves to outreach and out of the wave
5. **Brief support** (support lead). Share the list, the help article and the customer email

## Monday: move

6. **Send the customer email** (customer success), 8 am: "Your billing is moving; nothing changes for you"
7. **Create customers and subscriptions** (engineering), 10 am: `python src/migrate.py --wave N --test-key` in the dress rehearsal, then the production job. Rerunning is safe; every request has an idempotency key
8. **Cancel the old subscriptions** (engineering), in the same job, only for customers whose Stripe subscription was created
9. **Check counts** (implementation lead): Stripe subscriptions created = wave size = old subscriptions cancelled. **Stop and roll back** any customer that does not match three ways

## The two weeks after

10. **Watch first charges** (customer success). The webhook opens a support task for every failed first charge; call within one business day
11. **Daily check** (finance): Stripe invoices paid against the expected list for that day
12. **Wave review** (implementation lead), Friday: failure rate against the old system, tickets, anything to change before the next wave

## Rollback for one customer

- Cancel the Stripe subscription immediately with no proration and no invoice
- Restore the old subscription with its original renewal date
- Log the cause in the decision log; the customer joins a later wave once fixed

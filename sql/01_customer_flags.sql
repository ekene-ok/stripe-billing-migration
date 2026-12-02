-- One row per legacy customer record, with a yes/no flag for each problem that blocks a clean move to Stripe
-- and the readiness group it falls into. USD is shown in Canadian dollars at 1.38 so revenue adds up in one currency.
WITH priced AS (
  SELECT c.*,
         b.unit_amount,
         CASE WHEN c.currency = 'usd' THEN c.mrr * 1.38 ELSE c.mrr END AS mrr_cad,
         ROW_NUMBER() OVER (PARTITION BY c.business_name, c.billing_email, c.next_renewal, c.amount_per_cycle
                            ORDER BY c.customer_id) AS copy_number
  FROM customers c
  LEFT JOIN price_book b
    ON b.plan = c.legacy_plan AND b.interval = c.interval AND b.currency = c.currency
),
flags AS (
  SELECT *,
    copy_number > 1                                                              AS duplicate_record,
    unit_amount IS NULL                                                          AS retired_plan,
    unit_amount IS NOT NULL
      AND abs(amount_per_cycle - round(unit_amount * locations * (1 - recorded_discount_pct), 2)) > 0.01
                                                                                 AS hidden_discount,
    coalesce(region, '') = ''                                                    AS address_incomplete,
    NOT regexp_matches(coalesce(billing_email, ''), '^[^@\s]+@[^@\s]+\.[^@\s]+$') AS bad_email,
    payment_method = 'card' AND card_expiry < '2027-03'                          AS card_expires,
    payment_method = 'bank_debit'                                                AS bank_debit_mandate,
    status = 'past_due'                                                          AS past_due
  FROM priced
)
SELECT *,
  CASE
    WHEN past_due THEN 'wait: past due on old system'
    WHEN bad_email OR card_expires OR bank_debit_mandate THEN 'customer must act'
    WHEN duplicate_record OR retired_plan OR hidden_discount OR address_incomplete THEN 'Harbourline fixes'
    ELSE 'ready as is'
  END AS readiness
FROM flags
ORDER BY customer_id

-- Revenue that would change if hidden discounts were dropped by charging the price book in Stripe
SELECT count(*) AS customers,
       round(sum(CASE WHEN currency = 'usd' THEN 1.38 ELSE 1 END
                 * (round(unit_amount * locations * (1 - recorded_discount_pct), 2) - amount_per_cycle)
                 / CASE WHEN interval = 'year' THEN 12 ELSE 1 END)) AS monthly_increase_cad_if_dropped
FROM customer_flags
WHERE hidden_discount

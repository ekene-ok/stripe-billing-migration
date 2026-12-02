-- Each blocker on its own (a record can have more than one), with who has to act on it
SELECT blocker, owner, count(*) AS customers, round(sum(mrr_cad)) AS monthly_revenue_cad
FROM (
  SELECT mrr_cad, 'Duplicate record' AS blocker, 'Harbourline' AS owner FROM customer_flags WHERE duplicate_record
  UNION ALL SELECT mrr_cad, 'Retired plan name', 'Harbourline' FROM customer_flags WHERE retired_plan
  UNION ALL SELECT mrr_cad, 'Price below list, no discount on record', 'Harbourline' FROM customer_flags WHERE hidden_discount
  UNION ALL SELECT mrr_cad, 'Address missing province or state', 'Harbourline' FROM customer_flags WHERE address_incomplete
  UNION ALL SELECT mrr_cad, 'Missing or invalid billing email', 'Customer' FROM customer_flags WHERE bad_email
  UNION ALL SELECT mrr_cad, 'Card expires before first Stripe charge', 'Customer' FROM customer_flags WHERE card_expires
  UNION ALL SELECT mrr_cad, 'Bank debit needs a new mandate', 'Customer' FROM customer_flags WHERE bank_debit_mandate
  UNION ALL SELECT mrr_cad, 'Past due on old system', 'Wait' FROM customer_flags WHERE past_due
)
GROUP BY blocker, owner
ORDER BY customers DESC

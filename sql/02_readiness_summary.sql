-- How many records, and how much monthly revenue, sit in each readiness group
SELECT readiness,
       count(*)                                         AS customers,
       round(count(*) / sum(count(*)) OVER (), 3)       AS share_of_customers,
       round(sum(mrr_cad))                              AS monthly_revenue_cad,
       round(sum(mrr_cad) / sum(sum(mrr_cad)) OVER (), 3) AS share_of_revenue
FROM customer_flags
GROUP BY readiness
ORDER BY CASE readiness WHEN 'ready as is' THEN 1 WHEN 'Harbourline fixes' THEN 2
                        WHEN 'customer must act' THEN 3 ELSE 4 END

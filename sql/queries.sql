/* =====================================================================================
   queries.sql  -  Step P8 (SQL): business questions answered in SQL
   Run as  : EXPENSE_APP          ./run_sql.sh sql/queries.sql
   Each query is numbered and states the business question and the SQL technique used.
   ===================================================================================== */
SET DEFINE OFF
SET PAGESIZE 200

PROMPT
PROMPT ===== Q1. Monthly income, expense, refunds and savings  [JOIN, GROUP BY, CASE] =====
SELECT d.year_month,
       COUNT(*)                                                        AS txns,
       SUM(CASE WHEN f.txn_type = 'INCOME'  THEN f.amount ELSE 0 END)  AS income,
       SUM(CASE WHEN f.txn_type = 'EXPENSE' THEN f.amount ELSE 0 END)  AS gross_expense,
       SUM(CASE WHEN f.txn_type = 'REFUND'  THEN f.amount ELSE 0 END)  AS refunds,
       SUM(f.net_spend_amount)                                         AS net_expense,
       SUM(CASE WHEN f.txn_type = 'INCOME'  THEN f.amount ELSE 0 END)
         - SUM(f.net_spend_amount)                                     AS net_savings
FROM   fact_transaction f
JOIN   dim_date d ON d.date_key = f.date_key
GROUP  BY d.year_month
ORDER  BY d.year_month;

PROMPT
PROMPT ===== Q2. Month-end boundary: wrong vs right way to filter a month  [date arithmetic] =====
PROMPT BETWEEN 1st AND LAST_DAY stops at 00:00:00 on the last day and loses late transactions.
SELECT TO_CHAR(m.month_start, 'YYYY-MM')                                       AS month,
       (SELECT COUNT(*) FROM fact_transaction f
        WHERE  f.txn_datetime BETWEEN m.month_start AND LAST_DAY(m.month_start))   AS wrong_between,
       (SELECT COUNT(*) FROM fact_transaction f
        WHERE  f.txn_datetime >= m.month_start
        AND    f.txn_datetime <  ADD_MONTHS(m.month_start, 1))                     AS right_half_open,
       (SELECT COUNT(*) FROM fact_transaction f
        WHERE  f.txn_datetime >= m.month_start
        AND    f.txn_datetime <  ADD_MONTHS(m.month_start, 1))
     - (SELECT COUNT(*) FROM fact_transaction f
        WHERE  f.txn_datetime BETWEEN m.month_start AND LAST_DAY(m.month_start))   AS rows_lost
FROM  (SELECT DISTINCT month_start_date AS month_start FROM dim_date) m
ORDER BY 1;

PROMPT
PROMPT ===== Q3. Category share of total net spend  [RATIO_TO_REPORT, RANK window functions] =====
SELECT RANK() OVER (ORDER BY SUM(f.net_spend_amount) DESC)                     AS rnk,
       c.category_name,
       SUM(f.net_spend_amount)                                                 AS net_spend,
       ROUND(100 * RATIO_TO_REPORT(SUM(f.net_spend_amount)) OVER (), 2)        AS pct_of_total
FROM   fact_transaction f
JOIN   dim_category c ON c.category_id = f.category_id
WHERE  f.txn_type IN ('EXPENSE', 'REFUND')
GROUP  BY c.category_name
ORDER  BY net_spend DESC;

PROMPT
PROMPT ===== Q4. Month-over-month change in net expense  [CTE, LAG] =====
WITH monthly AS (
    SELECT d.year_month, SUM(f.net_spend_amount) AS net_expense
    FROM   fact_transaction f JOIN dim_date d ON d.date_key = f.date_key
    GROUP  BY d.year_month
)
SELECT year_month,
       net_expense,
       LAG(net_expense) OVER (ORDER BY year_month)                             AS prev_month,
       net_expense - LAG(net_expense) OVER (ORDER BY year_month)               AS change_amt,
       ROUND(100 * (net_expense - LAG(net_expense) OVER (ORDER BY year_month))
             / LAG(net_expense) OVER (ORDER BY year_month), 1)                 AS change_pct
FROM   monthly
ORDER  BY year_month;

PROMPT
PROMPT ===== Q5. Cumulative savings and 3-month moving average of spend  [SUM/AVG OVER window frames] =====
SELECT year_month,
       net_savings,
       SUM(net_savings) OVER (ORDER BY year_month ROWS UNBOUNDED PRECEDING)     AS cumulative_savings,
       ROUND(AVG(net_expense) OVER (ORDER BY year_month ROWS 2 PRECEDING), 2)  AS expense_3m_moving_avg
FROM   v_monthly_summary
ORDER  BY year_month;

PROMPT
PROMPT ===== Q6. Top 3 spending categories in each month  [DENSE_RANK in a subquery] =====
SELECT year_month, rnk, category_name, net_spend
FROM  (SELECT year_month, category_name, net_spend,
              DENSE_RANK() OVER (PARTITION BY year_month ORDER BY net_spend DESC) AS rnk
       FROM   v_category_monthly_spend
       WHERE  category_name <> 'Rent')                          -- rent is fixed, so leave it out
WHERE  rnk <= 3
ORDER  BY year_month, rnk;

PROMPT
PROMPT ===== Q7. Budget vs actual - only the breaches  [LEFT JOIN view, filter] =====
SELECT year_month, category_name, budget_amount, actual_net_spend, variance_amount, utilisation_pct
FROM   v_budget_vs_actual
WHERE  budget_status = 'BREACH'
ORDER  BY utilisation_pct DESC;

PROMPT
PROMPT ===== Q8. Categories over budget in 3 or more months  [GROUP BY + HAVING] =====
SELECT category_name,
       COUNT(*)                                        AS months_breached,
       ROUND(AVG(utilisation_pct), 1)                  AS avg_utilisation_when_breached,
       SUM(actual_net_spend - budget_amount)           AS total_overspend
FROM   v_budget_vs_actual
WHERE  budget_status = 'BREACH'
GROUP  BY category_name
HAVING COUNT(*) >= 3
ORDER  BY months_breached DESC, total_overspend DESC;

PROMPT
PROMPT ===== Q9. Weekly spend - the 5 most expensive weeks  [view on DIM_DATE weeks, FETCH FIRST] =====
SELECT week_start_date, iso_week_num, txn_count, net_spend
FROM   v_weekly_spend
ORDER  BY net_spend DESC
FETCH FIRST 5 ROWS ONLY;

PROMPT
PROMPT ===== Q10. Weekday vs weekend: average discretionary spend per calendar day  [LEFT JOIN from dimension] =====
SELECT d.is_weekend,
       COUNT(DISTINCT d.date_key)                                         AS days,
       NVL(SUM(f.net_spend_amount), 0)                                    AS discretionary_spend,
       ROUND(NVL(SUM(f.net_spend_amount), 0) / COUNT(DISTINCT d.date_key), 2) AS avg_per_day
FROM   dim_date d
LEFT   JOIN (fact_transaction f
             JOIN dim_category c ON c.category_id = f.category_id
                                AND c.category_name NOT IN ('Rent', 'Utilities', 'Subscriptions'))
       ON f.date_key = d.date_key AND f.txn_type IN ('EXPENSE', 'REFUND')
GROUP  BY d.is_weekend
ORDER  BY d.is_weekend;

PROMPT
PROMPT ===== Q11. Payment method mix for expenses  [GROUP BY, RATIO_TO_REPORT] =====
SELECT p.method_name,
       COUNT(*)                                                         AS txns,
       SUM(f.amount)                                                    AS amount,
       ROUND(100 * RATIO_TO_REPORT(SUM(f.amount)) OVER (), 1)           AS pct_of_value
FROM   fact_transaction f
JOIN   dim_payment_method p ON p.payment_method_id = f.payment_method_id
WHERE  f.txn_type = 'EXPENSE'
GROUP  BY p.method_name
ORDER  BY amount DESC;

PROMPT
PROMPT ===== Q12. Account closing balances; credit card outstanding  [view] =====
SELECT account_name, account_type, opening_balance, total_in, total_out, closing_balance,
       CASE WHEN account_type = 'CREDIT_CARD' AND closing_balance < 0
            THEN -closing_balance END                                    AS card_outstanding
FROM   v_account_balance
ORDER  BY account_id;

PROMPT
PROMPT ===== Q13. Unusually large expenses (> 2x their category average)  [correlated subquery] =====
SELECT f.txn_id, TO_CHAR(f.txn_datetime, 'DD-MON-YYYY') AS txn_date, c.category_name, f.merchant, f.amount,
       (SELECT ROUND(AVG(f2.amount), 2) FROM fact_transaction f2
        WHERE  f2.category_id = f.category_id AND f2.txn_type = 'EXPENSE') AS category_avg
FROM   fact_transaction f
JOIN   dim_category c ON c.category_id = f.category_id
WHERE  f.txn_type = 'EXPENSE'
AND    c.category_name NOT IN ('Rent')
AND    f.amount > 2 * (SELECT AVG(f2.amount) FROM fact_transaction f2
                       WHERE f2.category_id = f.category_id AND f2.txn_type = 'EXPENSE')
ORDER  BY f.amount / (SELECT AVG(f2.amount) FROM fact_transaction f2
                      WHERE f2.category_id = f.category_id AND f2.txn_type = 'EXPENSE') DESC, f.txn_id
FETCH FIRST 10 ROWS ONLY;

PROMPT
PROMPT ===== Q14. Refunds matched to their original purchase  [SELF JOIN, LEFT JOIN for orphans] =====
SELECT r.txn_id                                          AS refund_id,
       TO_CHAR(r.txn_datetime, 'DD-MON-YY')              AS refund_date,
       r.merchant,
       c.category_name,
       r.amount                                          AS refund_amt,
       o.txn_id                                          AS original_id,
       o.amount                                          AS original_amt,
       CASE WHEN o.txn_id IS NULL THEN 'ORPHAN'
            WHEN r.amount < o.amount THEN 'PARTIAL' ELSE 'FULL' END AS refund_kind,
       ROUND(r.txn_datetime - o.txn_datetime)            AS days_to_refund,
       CASE WHEN TRUNC(r.txn_datetime, 'MM') <> TRUNC(o.txn_datetime, 'MM')
            THEN 'Y' ELSE 'N' END                        AS crosses_month
FROM   fact_transaction r
JOIN   dim_category c ON c.category_id = r.category_id
LEFT   JOIN fact_transaction o ON o.txn_id = r.original_txn_id
WHERE  r.txn_type = 'REFUND'
ORDER  BY r.txn_datetime;

PROMPT
PROMPT ===== Q15. Uncategorised spend per month and its share  [view, percentage] =====
SELECT year_month, uncategorised_spend, net_expense,
       ROUND(100 * uncategorised_spend / NULLIF(net_expense, 0), 2) AS uncategorised_pct
FROM   v_monthly_summary
ORDER  BY year_month;

PROMPT
PROMPT ===== Q16. Top 10 merchants by net spend (excluding rent)  [GROUP BY, FETCH FIRST] =====
SELECT f.merchant, COUNT(*) AS txns, SUM(f.net_spend_amount) AS net_spend
FROM   fact_transaction f
JOIN   dim_category c ON c.category_id = f.category_id
WHERE  f.txn_type IN ('EXPENSE', 'REFUND') AND c.category_name <> 'Rent'
GROUP  BY f.merchant
ORDER  BY net_spend DESC
FETCH FIRST 10 ROWS ONLY;

PROMPT
PROMPT ===== Q17. Transfers balance out (each DR has an equal CR) and are excluded from KPIs  [nested GROUP BY] =====
SELECT COUNT(*)                                                           AS transfers,
       SUM(CASE WHEN dr_amt = cr_amt AND rows_in_pair = 2 THEN 1 ELSE 0 END) AS balanced,
       SUM(dr_amt)                                                         AS total_moved
FROM  (SELECT transfer_ref,
              COUNT(*) AS rows_in_pair,
              SUM(CASE WHEN dr_cr = 'DR' THEN amount ELSE 0 END) AS dr_amt,
              SUM(CASE WHEN dr_cr = 'CR' THEN amount ELSE 0 END) AS cr_amt
       FROM   fact_transaction
       WHERE  txn_type = 'TRANSFER'
       GROUP  BY transfer_ref);

PROMPT
PROMPT ===== Q18. Transactions near midnight at month boundaries land in the right month  [DIM_DATE flags] =====
SELECT f.txn_id, TO_CHAR(f.txn_datetime, 'DD-MON-YYYY HH24:MI:SS') AS txn_datetime, d.year_month,
       d.is_month_end, f.txn_type, f.merchant, f.amount
FROM   fact_transaction f
JOIN   dim_date d ON d.date_key = f.date_key
WHERE  (d.is_month_end = 'Y' AND TO_NUMBER(TO_CHAR(f.txn_datetime, 'HH24')) >= 23)
OR     (d.day_of_month = 1  AND TO_NUMBER(TO_CHAR(f.txn_datetime, 'HH24')) = 0)
ORDER  BY f.txn_datetime
FETCH FIRST 12 ROWS ONLY;

/* =====================================================================================
   views.sql  -  Step P8 (Views): reporting views (the layer Power BI and Python read from)
   Run as  : EXPENSE_APP          ./run_sql.sh sql/views.sql
   Why views? The business rules (net spend, savings, utilisation, breach status) are
   written ONCE here, so the dashboard, the PL/SQL checks and any report all agree.
   ===================================================================================== */
SET DEFINE OFF

-- 1. Every transaction with all its dimension attributes (one wide, easy-to-read row)
CREATE OR REPLACE VIEW v_transaction_detail AS
SELECT f.txn_id,
       f.txn_datetime,
       d.full_date         AS txn_date,
       d.date_key,
       d.year_num,
       d.quarter_num,
       d.month_num,
       d.month_name,
       d.month_short,
       d.year_month,
       d.month_start_date,
       d.iso_week_num,
       d.week_start_date,
       d.day_of_month,
       d.day_name,
       d.day_of_week_num,
       d.is_weekend,
       d.is_month_end,
       a.account_name,
       a.account_type,
       c.category_name,
       c.category_type,
       c.is_budgetable,
       p.method_name       AS payment_method,
       f.txn_type,
       f.dr_cr,
       f.amount,
       f.net_spend_amount,                 -- +expense, -refund, 0 otherwise
       f.balance_effect,                   -- +money in, -money out (for account balances)
       f.merchant,
       f.description,
       f.category_source,
       f.original_txn_id,
       f.transfer_ref
FROM   fact_transaction   f
JOIN   dim_date           d ON d.date_key          = f.date_key
JOIN   dim_account        a ON a.account_id        = f.account_id
JOIN   dim_category       c ON c.category_id       = f.category_id
JOIN   dim_payment_method p ON p.payment_method_id = f.payment_method_id;

-- 2. Monthly KPIs. Starts from DIM_DATE so a month with no transactions still appears (as 0).
--    Transfers are excluded from income/expense; refunds reduce expense in the month received.
CREATE OR REPLACE VIEW v_monthly_summary AS
WITH months AS (
    SELECT DISTINCT year_month, month_start_date, month_name, month_num, year_num FROM dim_date
), agg AS (
    SELECT d.year_month,
           COUNT(*)                                                         AS txn_count,
           SUM(CASE WHEN f.txn_type = 'INCOME'  THEN f.amount ELSE 0 END)   AS total_income,
           SUM(CASE WHEN f.txn_type = 'EXPENSE' THEN f.amount ELSE 0 END)   AS total_expense,
           SUM(CASE WHEN f.txn_type = 'REFUND'  THEN f.amount ELSE 0 END)   AS total_refunds,
           SUM(f.net_spend_amount)                                          AS net_expense,
           SUM(CASE WHEN c.category_name = 'Uncategorised' THEN f.net_spend_amount ELSE 0 END) AS uncategorised_spend,
           SUM(CASE WHEN f.txn_type = 'TRANSFER' AND f.dr_cr = 'DR' THEN f.amount ELSE 0 END)  AS total_transfers_out
    FROM   fact_transaction f
    JOIN   dim_date     d ON d.date_key    = f.date_key
    JOIN   dim_category c ON c.category_id = f.category_id
    GROUP  BY d.year_month
)
SELECT m.year_month,
       m.month_start_date,
       m.month_name,
       m.month_num,
       m.year_num,
       NVL(a.txn_count, 0)                                   AS txn_count,
       NVL(a.total_income, 0)                                AS total_income,
       NVL(a.total_expense, 0)                               AS total_expense,
       NVL(a.total_refunds, 0)                               AS total_refunds,
       NVL(a.net_expense, 0)                                 AS net_expense,
       NVL(a.total_income, 0) - NVL(a.net_expense, 0)        AS net_savings,
       ROUND(100 * (NVL(a.total_income, 0) - NVL(a.net_expense, 0))
             / NULLIF(a.total_income, 0), 2)                 AS savings_rate_pct,
       NVL(a.uncategorised_spend, 0)                         AS uncategorised_spend,
       NVL(a.total_transfers_out, 0)                         AS total_transfers_out
FROM   months m
LEFT   JOIN agg a ON a.year_month = m.year_month;

-- 3. Net spend per expense category per month
CREATE OR REPLACE VIEW v_category_monthly_spend AS
SELECT d.year_month,
       d.month_start_date,
       c.category_id,
       c.category_name,
       COUNT(CASE WHEN f.txn_type = 'EXPENSE' THEN 1 END)               AS expense_count,
       COUNT(CASE WHEN f.txn_type = 'REFUND'  THEN 1 END)               AS refund_count,
       SUM(CASE WHEN f.txn_type = 'EXPENSE' THEN f.amount ELSE 0 END)   AS gross_expense,
       SUM(CASE WHEN f.txn_type = 'REFUND'  THEN f.amount ELSE 0 END)   AS refunds,
       SUM(f.net_spend_amount)                                          AS net_spend
FROM   fact_transaction f
JOIN   dim_date     d ON d.date_key    = f.date_key
JOIN   dim_category c ON c.category_id = f.category_id
WHERE  f.txn_type IN ('EXPENSE', 'REFUND')
GROUP  BY d.year_month, d.month_start_date, c.category_id, c.category_name;

-- 4. Budget vs actual for EVERY budget row (LEFT JOIN: a budget with zero spend shows 0%)
CREATE OR REPLACE VIEW v_budget_vs_actual AS
SELECT b.budget_id,
       b.budget_month,
       TO_CHAR(b.budget_month, 'YYYY-MM')                              AS year_month,
       c.category_id,
       c.category_name,
       b.budget_amount,
       NVL(s.net_spend, 0)                                             AS actual_net_spend,
       b.budget_amount - NVL(s.net_spend, 0)                           AS variance_amount,   -- + = under budget
       ROUND(100 * NVL(s.net_spend, 0) / b.budget_amount, 2)           AS utilisation_pct,
       CASE WHEN NVL(s.net_spend, 0) >  b.budget_amount       THEN 'BREACH'
            WHEN NVL(s.net_spend, 0) >= 0.8 * b.budget_amount THEN 'WARNING'
            ELSE 'OK' END                                              AS budget_status
FROM   budget b
JOIN   dim_category c ON c.category_id = b.category_id
LEFT   JOIN v_category_monthly_spend s
       ON s.category_id = b.category_id AND s.month_start_date = b.budget_month;

-- 5. Weekly spend (ISO weeks start on Monday; the first week of 2025 began on 30-Dec-2024)
CREATE OR REPLACE VIEW v_weekly_spend AS
SELECT d.week_start_date,
       d.iso_week_num,
       MIN(d.full_date)                                        AS first_day_in_data,
       COUNT(f.txn_id)                                         AS txn_count,
       NVL(SUM(f.net_spend_amount), 0)                         AS net_spend
FROM   dim_date d
LEFT   JOIN fact_transaction f ON f.date_key = d.date_key AND f.txn_type IN ('EXPENSE', 'REFUND')
GROUP  BY d.week_start_date, d.iso_week_num;

-- 6. Account balances: opening balance + every movement (transfers included - they move money
--    between accounts). A negative credit-card balance = amount outstanding.
CREATE OR REPLACE VIEW v_account_balance AS
SELECT a.account_id,
       a.account_name,
       a.account_type,
       a.opening_balance,
       NVL(SUM(CASE WHEN f.dr_cr = 'CR' THEN f.amount END), 0)  AS total_in,
       NVL(SUM(CASE WHEN f.dr_cr = 'DR' THEN f.amount END), 0)  AS total_out,
       a.opening_balance + NVL(SUM(f.balance_effect), 0)        AS closing_balance
FROM   dim_account a
LEFT   JOIN fact_transaction f ON f.account_id = a.account_id
GROUP  BY a.account_id, a.account_name, a.account_type, a.opening_balance;

-- Quick look at what each view returns
SELECT view_name FROM user_views ORDER BY view_name;
SELECT year_month, txn_count, total_income, net_expense, net_savings, savings_rate_pct FROM v_monthly_summary ORDER BY year_month;
SELECT budget_status, COUNT(*) AS category_months FROM v_budget_vs_actual GROUP BY budget_status ORDER BY 1;
SELECT account_name, opening_balance, total_in, total_out, closing_balance FROM v_account_balance ORDER BY account_id;

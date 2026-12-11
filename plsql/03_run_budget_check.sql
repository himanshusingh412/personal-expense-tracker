/* =====================================================================================
   03_run_budget_check.sql  -  PL/SQL budget engine: run the budget check for every month
   Run as  : EXPENSE_APP          ./run_sql.sh plsql/03_run_budget_check.sql
   Run it after every data load (sql/load.sql). The trigger keeps alerts up to date
   for later single changes; this script (re)builds them all.
   ===================================================================================== */
SET DEFINE OFF
SET SERVEROUTPUT ON SIZE UNLIMITED

PROMPT ===== Checking every budget =====
BEGIN
    pkg_budget.prc_check_all;
    COMMIT;                                   -- the caller decides when to commit
END;
/

PROMPT
PROMPT ===== Current alerts, worst first =====
SELECT TO_CHAR(b.budget_month, 'YYYY-MM') AS month, c.category_name, a.alert_level,
       a.utilisation_pct, a.alert_message
FROM   budget_alert a
JOIN   budget b       ON b.budget_id   = a.budget_id
JOIN   dim_category c ON c.category_id = b.category_id
ORDER  BY a.alert_level, a.utilisation_pct DESC;

PROMPT
PROMPT ===== Alerts per category =====
SELECT c.category_name,
       SUM(CASE a.alert_level WHEN 'BREACH'  THEN 1 ELSE 0 END) AS breaches,
       SUM(CASE a.alert_level WHEN 'WARNING' THEN 1 ELSE 0 END) AS warnings
FROM   budget_alert a
JOIN   budget b       ON b.budget_id   = a.budget_id
JOIN   dim_category c ON c.category_id = b.category_id
GROUP  BY c.category_name
ORDER  BY breaches DESC, warnings DESC;

PROMPT
PROMPT ===== Consistency: PL/SQL alerts vs the SQL view (must be 0 mismatches) =====
SELECT COUNT(*) AS mismatches
FROM   v_budget_vs_actual v
LEFT   JOIN budget_alert a ON a.budget_id = v.budget_id
WHERE  v.budget_status <> NVL(a.alert_level, 'OK');

PROMPT
PROMPT ===== Run log (latest run) =====
SELECT TO_CHAR(budget_month, 'YYYY-MM') AS month, budgets_checked, ok_count, warning_count,
       breach_count, error_count, uncategorised_spend, message
FROM   budget_check_log
WHERE  run_ts >= (SELECT MAX(run_ts) - 1/1440 FROM budget_check_log)
ORDER  BY budget_month;

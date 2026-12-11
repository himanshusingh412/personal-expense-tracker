/* =====================================================================================
   02_load.sql  -  Phase 5: load the Python export into Oracle
   Run as  : EXPENSE_APP          ./run_sql.sh sql/02_load.sql   (from the project root)
   Input   : data/oracle_load/stg_*.csv   (written by python/05_export_for_oracle.py)

   Two steps - the standard ELT pattern:
     STEP 1  LOAD   CSV -> STG_* tables (all text, nothing can fail)
     STEP 2  TRANSFORM  STG_* -> DIM_* / FACT_TRANSACTION / BUDGET with type conversion
             and joins; constraints reject anything invalid.
   Safe to re-run: facts and budgets are fully refreshed; dimensions are MERGEd so their
   IDs stay stable between runs.
   ===================================================================================== */
SET DEFINE OFF
SET FEEDBACK ON

PROMPT ===== STEP 1: load CSV files into staging =====
TRUNCATE TABLE stg_transaction;
TRUNCATE TABLE stg_budget;
TRUNCATE TABLE stg_account;
TRUNCATE TABLE stg_category;

-- SQLcl's LOAD command reads a CSV whose header names match the table's column names
LOAD stg_account     data/oracle_load/stg_account.csv
LOAD stg_category    data/oracle_load/stg_category.csv
LOAD stg_budget      data/oracle_load/stg_budget.csv
LOAD stg_transaction data/oracle_load/stg_transaction.csv

PROMPT ===== STEP 2: transform staging -> star schema =====
-- Clear dependent data first (children before parents)
DELETE FROM budget_alert;
DELETE FROM budget;
DELETE FROM fact_transaction;

-- 2a. DIM_DATE: one row for every day of 2025, generated with CONNECT BY LEVEL
--     (a row generator: LEVEL counts 1, 2, 3 ... 365)
INSERT INTO dim_date (date_key, full_date, day_of_month, day_name, day_short, day_of_week_num,
                      is_weekend, iso_week_num, week_start_date, month_num, month_name, month_short,
                      year_month, month_start_date, quarter_num, year_num, is_month_end)
SELECT TO_NUMBER(TO_CHAR(d, 'YYYYMMDD')),
       d,
       EXTRACT(DAY FROM d),
       TO_CHAR(d, 'fmDay', 'NLS_DATE_LANGUAGE=ENGLISH'),
       TO_CHAR(d, 'Dy',    'NLS_DATE_LANGUAGE=ENGLISH'),
       d - TRUNC(d, 'IW') + 1,                                   -- 'IW' = ISO week, starts Monday
       CASE WHEN d - TRUNC(d, 'IW') >= 5 THEN 'Y' ELSE 'N' END,
       TO_NUMBER(TO_CHAR(d, 'IW')),
       TRUNC(d, 'IW'),
       EXTRACT(MONTH FROM d),
       TO_CHAR(d, 'fmMonth', 'NLS_DATE_LANGUAGE=ENGLISH'),
       TO_CHAR(d, 'Mon',     'NLS_DATE_LANGUAGE=ENGLISH'),
       TO_CHAR(d, 'YYYY-MM'),
       TRUNC(d, 'MM'),
       TO_NUMBER(TO_CHAR(d, 'Q')),
       EXTRACT(YEAR FROM d),
       CASE WHEN d = LAST_DAY(d) THEN 'Y' ELSE 'N' END
FROM  (SELECT DATE '2025-01-01' + LEVEL - 1 AS d
       FROM   dual
       CONNECT BY LEVEL <= DATE '2026-01-01' - DATE '2025-01-01')
WHERE NOT EXISTS (SELECT 1 FROM dim_date);                       -- only on the first run

-- 2b. DIM_ACCOUNT: MERGE = update if the account exists, insert if it is new
MERGE INTO dim_account t
USING (SELECT TRIM(account_name) AS account_name, TRIM(bank_name) AS bank_name,
              TRIM(account_type) AS account_type,
              TO_NUMBER(opening_balance, '999999999990D99', 'NLS_NUMERIC_CHARACTERS=''.,''') AS opening_balance
       FROM   stg_account) s
ON (t.account_name = s.account_name)
WHEN MATCHED THEN UPDATE SET t.bank_name = s.bank_name, t.account_type = s.account_type,
                             t.opening_balance = s.opening_balance
WHEN NOT MATCHED THEN INSERT (account_name, bank_name, account_type, opening_balance)
                      VALUES (s.account_name, s.bank_name, s.account_type, s.opening_balance);

-- 2c. DIM_CATEGORY
MERGE INTO dim_category t
USING (SELECT TRIM(category_name) AS category_name, TRIM(category_type) AS category_type,
              TRIM(is_budgetable) AS is_budgetable
       FROM   stg_category) s
ON (t.category_name = s.category_name)
WHEN MATCHED THEN UPDATE SET t.category_type = s.category_type, t.is_budgetable = s.is_budgetable
WHEN NOT MATCHED THEN INSERT (category_name, category_type, is_budgetable)
                      VALUES (s.category_name, s.category_type, s.is_budgetable);

-- 2d. DIM_PAYMENT_METHOD: derived from the distinct values actually used
MERGE INTO dim_payment_method t
USING (SELECT DISTINCT TRIM(payment_method) AS method_name FROM stg_transaction) s
ON (t.method_name = s.method_name)
WHEN NOT MATCHED THEN INSERT (method_name) VALUES (s.method_name);

-- 2e. FACT_TRANSACTION: convert types and swap names for dimension IDs using JOINs.
--     ORDER BY date makes sure every purchase is inserted before its refund (self foreign key).
INSERT INTO fact_transaction (txn_id, txn_datetime, date_key, account_id, category_id, payment_method_id,
                              txn_type, dr_cr, amount, merchant, description, category_source,
                              original_txn_id, transfer_ref, sign_corrected)
SELECT s.txn_id,
       s.dt,
       TO_NUMBER(TO_CHAR(s.dt, 'YYYYMMDD')),
       a.account_id,
       c.category_id,
       p.payment_method_id,
       s.txn_type,
       s.dr_cr,
       TO_NUMBER(s.amount, '999999999990D99', 'NLS_NUMERIC_CHARACTERS=''.,'''),
       s.merchant,
       s.description,
       s.category_source,
       s.original_txn_id,
       s.transfer_ref,
       NVL(s.sign_corrected, 'N')
FROM  (SELECT st.*, TO_DATE(st.txn_datetime, 'YYYY-MM-DD HH24:MI:SS') AS dt FROM stg_transaction st) s
JOIN   dim_account        a ON a.account_name  = s.account_name
JOIN   dim_category       c ON c.category_name = s.category_name
JOIN   dim_payment_method p ON p.method_name   = s.payment_method
ORDER  BY s.dt, s.txn_id;

-- 2f. BUDGET
INSERT INTO budget (category_id, budget_month, budget_amount)
SELECT c.category_id,
       TO_DATE(s.budget_month, 'YYYY-MM-DD'),
       TO_NUMBER(s.budget_amount, '999999999990D99', 'NLS_NUMERIC_CHARACTERS=''.,''')
FROM   stg_budget s
JOIN   dim_category c ON c.category_name = s.category_name;

COMMIT;

-- Refresh optimiser statistics so Oracle picks good query plans
EXEC DBMS_STATS.GATHER_SCHEMA_STATS(ownname => USER)

PROMPT ===== LOAD AUDIT =====
-- (1) Row counts: every staging row must have reached its target table
SELECT 'Transactions' AS item, (SELECT COUNT(*) FROM stg_transaction) AS staging_rows,
       (SELECT COUNT(*) FROM fact_transaction) AS loaded_rows FROM dual
UNION ALL
SELECT 'Budgets',  (SELECT COUNT(*) FROM stg_budget),   (SELECT COUNT(*) FROM budget)       FROM dual
UNION ALL
SELECT 'Accounts', (SELECT COUNT(*) FROM stg_account),  (SELECT COUNT(*) FROM dim_account)  FROM dual
UNION ALL
SELECT 'Categories', (SELECT COUNT(*) FROM stg_category), (SELECT COUNT(*) FROM dim_category) FROM dual;

-- (2) Staging rows that did NOT load (an inner join silently drops non-matching rows,
--     so we must look for them explicitly - this anti-join should return no rows)
SELECT s.txn_id, s.account_name, s.category_name, s.payment_method
FROM   stg_transaction s
WHERE  NOT EXISTS (SELECT 1 FROM fact_transaction f WHERE f.txn_id = s.txn_id);

-- (3) Money check: total amount in staging = total amount loaded
SELECT (SELECT SUM(TO_NUMBER(amount, '999999999990D99', 'NLS_NUMERIC_CHARACTERS=''.,''')) FROM stg_transaction)
         AS staging_amount,
       (SELECT SUM(amount) FROM fact_transaction) AS loaded_amount
FROM dual;

SELECT COUNT(*) AS dim_date_days, MIN(full_date) AS first_day, MAX(full_date) AS last_day,
       SUM(CASE is_month_end WHEN 'Y' THEN 1 ELSE 0 END) AS month_end_days
FROM   dim_date;

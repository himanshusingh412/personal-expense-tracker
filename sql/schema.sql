/* =====================================================================================
   schema.sql  -  Step P7 (Data model): create all tables (star schema + staging)
   Project : Personal Expense Tracker and Budget Dashboard
   Run as  : EXPENSE_APP          ./run_sql.sh sql/schema.sql
   Safe to re-run: existing tables are dropped first (DROP TABLE IF EXISTS, Oracle 23ai+).

   Star schema
     DIM_DATE, DIM_ACCOUNT, DIM_CATEGORY, DIM_PAYMENT_METHOD   (dimensions - "by what?")
     FACT_TRANSACTION                                          (facts      - "how much?")
     BUDGET, BUDGET_ALERT                                      (budget planning + PL/SQL alerts)
   Staging (all text, no constraints - raw landing area for the CSV files)
     STG_TRANSACTION, STG_BUDGET, STG_ACCOUNT, STG_CATEGORY
   ===================================================================================== */
SET DEFINE OFF
SET ECHO OFF
SET FEEDBACK ON

-- Drop children before parents (a parent cannot be dropped while a foreign key points to it)
DROP TABLE IF EXISTS budget_check_log   PURGE;
DROP TABLE IF EXISTS budget_alert       PURGE;
DROP TABLE IF EXISTS budget             PURGE;
DROP TABLE IF EXISTS fact_transaction   PURGE;
DROP TABLE IF EXISTS dim_payment_method PURGE;
DROP TABLE IF EXISTS dim_category       PURGE;
DROP TABLE IF EXISTS dim_account        PURGE;
DROP TABLE IF EXISTS dim_date           PURGE;
DROP TABLE IF EXISTS stg_transaction    PURGE;
DROP TABLE IF EXISTS stg_budget         PURGE;
DROP TABLE IF EXISTS stg_account        PURGE;
DROP TABLE IF EXISTS stg_category       PURGE;

/* ------------------------------------------------------------------ STAGING TABLES
   Every column is VARCHAR2 so that loading never fails on a bad value; type conversion
   and validation happen afterwards in SQL (sql/load.sql), where errors can be reported. */
CREATE TABLE stg_transaction (
    txn_id          VARCHAR2(50),
    txn_datetime    VARCHAR2(50),
    account_name    VARCHAR2(100),
    txn_type        VARCHAR2(50),
    dr_cr           VARCHAR2(10),
    amount          VARCHAR2(50),
    category_name   VARCHAR2(100),
    category_source VARCHAR2(50),
    merchant        VARCHAR2(200),
    description     VARCHAR2(400),
    payment_method  VARCHAR2(50),
    original_txn_id VARCHAR2(50),
    transfer_ref    VARCHAR2(50),
    sign_corrected  VARCHAR2(10)
);
CREATE TABLE stg_budget   (budget_month VARCHAR2(20), category_name VARCHAR2(100), budget_amount VARCHAR2(50));
CREATE TABLE stg_account  (account_name VARCHAR2(100), bank_name VARCHAR2(100), account_type VARCHAR2(50),
                           opening_balance VARCHAR2(50));
CREATE TABLE stg_category (category_name VARCHAR2(100), category_type VARCHAR2(50), is_budgetable VARCHAR2(10));

/* ------------------------------------------------------------------ DIMENSIONS */
-- One row per calendar day. Pre-computed attributes make week / month-end / weekday
-- analysis a simple join and power Power BI's date hierarchy and drill-down.
CREATE TABLE dim_date (
    date_key         NUMBER(8)    CONSTRAINT pk_dim_date PRIMARY KEY,          -- YYYYMMDD, e.g. 20250331
    full_date        DATE         NOT NULL CONSTRAINT uq_dim_date_full UNIQUE,
    day_of_month     NUMBER(2)    NOT NULL,
    day_name         VARCHAR2(9)  NOT NULL,                                    -- Monday
    day_short        VARCHAR2(3)  NOT NULL,                                    -- Mon
    day_of_week_num  NUMBER(1)    NOT NULL CONSTRAINT ck_dim_date_dow CHECK (day_of_week_num BETWEEN 1 AND 7),  -- 1 = Monday
    is_weekend       CHAR(1)      NOT NULL CONSTRAINT ck_dim_date_wkend CHECK (is_weekend IN ('Y','N')),
    iso_week_num     NUMBER(2)    NOT NULL,
    week_start_date  DATE         NOT NULL,                                    -- Monday of that week
    month_num        NUMBER(2)    NOT NULL,
    month_name       VARCHAR2(9)  NOT NULL,                                    -- January
    month_short      VARCHAR2(3)  NOT NULL,                                    -- Jan
    year_month       VARCHAR2(7)  NOT NULL,                                    -- 2025-01
    month_start_date DATE         NOT NULL,
    quarter_num      NUMBER(1)    NOT NULL,
    year_num         NUMBER(4)    NOT NULL,
    is_month_end     CHAR(1)      NOT NULL CONSTRAINT ck_dim_date_mend CHECK (is_month_end IN ('Y','N'))
);

CREATE TABLE dim_account (
    account_id      NUMBER GENERATED ALWAYS AS IDENTITY CONSTRAINT pk_dim_account PRIMARY KEY,
    account_name    VARCHAR2(50)  NOT NULL CONSTRAINT uq_dim_account_name UNIQUE,
    bank_name       VARCHAR2(50),
    account_type    VARCHAR2(20)  NOT NULL
                    CONSTRAINT ck_dim_account_type CHECK (account_type IN ('SAVINGS','CREDIT_CARD','WALLET','CASH')),
    opening_balance NUMBER(12,2)  DEFAULT 0 NOT NULL,
    is_active       CHAR(1)       DEFAULT 'Y' NOT NULL CONSTRAINT ck_dim_account_active CHECK (is_active IN ('Y','N'))
);

CREATE TABLE dim_category (
    category_id     NUMBER GENERATED ALWAYS AS IDENTITY CONSTRAINT pk_dim_category PRIMARY KEY,
    category_name   VARCHAR2(50)  NOT NULL CONSTRAINT uq_dim_category_name UNIQUE,
    category_type   VARCHAR2(10)  NOT NULL
                    CONSTRAINT ck_dim_category_type CHECK (category_type IN ('INCOME','EXPENSE','TRANSFER')),
    is_budgetable   CHAR(1)       DEFAULT 'N' NOT NULL CONSTRAINT ck_dim_category_budget CHECK (is_budgetable IN ('Y','N')),
    -- only expense categories can carry a budget
    CONSTRAINT ck_dim_category_budget_type CHECK (is_budgetable = 'N' OR category_type = 'EXPENSE')
);

CREATE TABLE dim_payment_method (
    payment_method_id NUMBER GENERATED ALWAYS AS IDENTITY CONSTRAINT pk_dim_payment_method PRIMARY KEY,
    method_name       VARCHAR2(30) NOT NULL CONSTRAINT uq_dim_payment_method_name UNIQUE
);

/* ------------------------------------------------------------------ FACT TABLE */
CREATE TABLE fact_transaction (
    txn_id            VARCHAR2(12)  CONSTRAINT pk_fact_transaction PRIMARY KEY,   -- source ID: re-loading can never duplicate
    txn_datetime      DATE          NOT NULL,                                     -- Oracle DATE stores date AND time
    date_key          NUMBER(8)     NOT NULL CONSTRAINT fk_fact_date     REFERENCES dim_date (date_key),
    account_id        NUMBER        NOT NULL CONSTRAINT fk_fact_account  REFERENCES dim_account (account_id),
    category_id       NUMBER        NOT NULL CONSTRAINT fk_fact_category REFERENCES dim_category (category_id),
    payment_method_id NUMBER        NOT NULL CONSTRAINT fk_fact_payment  REFERENCES dim_payment_method (payment_method_id),
    txn_type          VARCHAR2(10)  NOT NULL
                      CONSTRAINT ck_fact_txn_type CHECK (txn_type IN ('INCOME','EXPENSE','REFUND','TRANSFER')),
    dr_cr             CHAR(2)       NOT NULL CONSTRAINT ck_fact_dr_cr CHECK (dr_cr IN ('DR','CR')),
    amount            NUMBER(12,2)  NOT NULL CONSTRAINT ck_fact_amount_pos CHECK (amount > 0),
    merchant          VARCHAR2(100),
    description       VARCHAR2(200),
    category_source   VARCHAR2(20)  NOT NULL
                      CONSTRAINT ck_fact_cat_source CHECK (category_source IN ('MANUAL','RULE','REFUND_ORIGINAL','DEFAULT','SYSTEM')),
    original_txn_id   VARCHAR2(12)  CONSTRAINT fk_fact_original REFERENCES fact_transaction (txn_id),   -- refund -> purchase
    transfer_ref      VARCHAR2(20),
    sign_corrected    CHAR(1)       DEFAULT 'N' NOT NULL CONSTRAINT ck_fact_sign CHECK (sign_corrected IN ('Y','N')),
    load_ts           DATE          DEFAULT SYSDATE NOT NULL,
    -- VIRTUAL columns: calculated by Oracle on read, never stored, so they can never be wrong
    net_spend_amount  NUMBER(12,2)  GENERATED ALWAYS AS (
                          CASE txn_type WHEN 'EXPENSE' THEN amount WHEN 'REFUND' THEN -amount ELSE 0 END) VIRTUAL,
    balance_effect    NUMBER(12,2)  GENERATED ALWAYS AS (
                          CASE dr_cr WHEN 'CR' THEN amount ELSE -amount END) VIRTUAL,
    -- business rules enforced by the database itself
    CONSTRAINT ck_fact_type_direction CHECK (
        (txn_type = 'EXPENSE' AND dr_cr = 'DR') OR (txn_type IN ('INCOME','REFUND') AND dr_cr = 'CR')
        OR txn_type = 'TRANSFER'),
    CONSTRAINT ck_fact_transfer_ref CHECK (
        (txn_type = 'TRANSFER' AND transfer_ref IS NOT NULL) OR (txn_type <> 'TRANSFER' AND transfer_ref IS NULL)),
    CONSTRAINT ck_fact_original_only_refund CHECK (original_txn_id IS NULL OR txn_type = 'REFUND'),
    CONSTRAINT ck_fact_date_key CHECK (date_key = TO_NUMBER(TO_CHAR(txn_datetime, 'YYYYMMDD')))
);
-- Index every foreign key: speeds up joins and avoids table locks when parent rows change
CREATE INDEX ix_fact_date     ON fact_transaction (date_key);
CREATE INDEX ix_fact_account  ON fact_transaction (account_id);
CREATE INDEX ix_fact_category ON fact_transaction (category_id);
CREATE INDEX ix_fact_payment  ON fact_transaction (payment_method_id);
CREATE INDEX ix_fact_original ON fact_transaction (original_txn_id);
CREATE INDEX ix_fact_datetime ON fact_transaction (txn_datetime);

/* ------------------------------------------------------------------ BUDGETS */
CREATE TABLE budget (
    budget_id     NUMBER GENERATED ALWAYS AS IDENTITY CONSTRAINT pk_budget PRIMARY KEY,
    category_id   NUMBER        NOT NULL CONSTRAINT fk_budget_category REFERENCES dim_category (category_id),
    budget_month  DATE          NOT NULL
                  CONSTRAINT ck_budget_first_day CHECK (budget_month = TRUNC(budget_month, 'MM')),  -- always the 1st
    budget_amount NUMBER(12,2)  NOT NULL CONSTRAINT ck_budget_amount_pos CHECK (budget_amount > 0),
    CONSTRAINT uq_budget_cat_month UNIQUE (category_id, budget_month)                -- one budget per category per month
);

-- Filled by the PL/SQL budget checker (plsql/01_pkg_budget.sql): one current alert per budget row
CREATE TABLE budget_alert (
    alert_id         NUMBER GENERATED ALWAYS AS IDENTITY CONSTRAINT pk_budget_alert PRIMARY KEY,
    budget_id        NUMBER        NOT NULL CONSTRAINT fk_alert_budget REFERENCES budget (budget_id) ON DELETE CASCADE,
    budget_amount    NUMBER(12,2)  NOT NULL,                       -- snapshot at check time
    actual_net_spend NUMBER(12,2)  NOT NULL,
    utilisation_pct  NUMBER(7,2)   NOT NULL,
    alert_level      VARCHAR2(10)  NOT NULL CONSTRAINT ck_alert_level CHECK (alert_level IN ('WARNING','BREACH')),
    alert_message    VARCHAR2(400),
    alert_ts         DATE          DEFAULT SYSDATE NOT NULL,
    CONSTRAINT uq_alert_budget UNIQUE (budget_id)
);

-- Summary of what now exists
SELECT table_name, num_rows FROM user_tables ORDER BY table_name;
SELECT constraint_type, COUNT(*) AS constraints
FROM   user_constraints WHERE table_name NOT LIKE 'BIN$%' GROUP BY constraint_type ORDER BY 1;

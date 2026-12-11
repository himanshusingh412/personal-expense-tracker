/* =====================================================================================
   01_pkg_budget.sql  -  PL/SQL budget engine: the PL/SQL budget engine
   Run as  : EXPENSE_APP          ./run_sql.sh plsql/01_pkg_budget.sql

   PKG_BUDGET groups all budget logic in one package:
     Functions  fn_net_spend            net spend (expenses - refunds) for a category in a month
                fn_utilisation_pct      net spend / budget x 100
                fn_budget_status        OK / WARNING (>= 80%) / BREACH (> 100%)
                fn_uncategorised_spend  spend that no budget can cover
     Procedures prc_check_budget        checks ONE budget row and creates / updates / clears its alert
                prc_check_month         checks every budget of one month and writes a run log
                prc_check_all           checks every month that has budgets
                prc_check_category_month  used by the trigger after new transactions arrive
   Error codes  -20001 no budget found   -20002 invalid input   -20003 no budgets for that month

   Why a package? Related code lives together, constants are defined once, the public
   "specification" hides the private details, and Oracle loads it into memory as one unit.
   ===================================================================================== */
SET DEFINE OFF

-- Run log: one row every time a month is checked (who/what/when - an audit trail)
CREATE TABLE IF NOT EXISTS budget_check_log (
    run_id              NUMBER GENERATED ALWAYS AS IDENTITY CONSTRAINT pk_budget_check_log PRIMARY KEY,
    run_ts              DATE          DEFAULT SYSDATE NOT NULL,
    budget_month        DATE          NOT NULL,
    budgets_checked     NUMBER        NOT NULL,
    ok_count            NUMBER        NOT NULL,
    warning_count       NUMBER        NOT NULL,
    breach_count        NUMBER        NOT NULL,
    error_count         NUMBER        NOT NULL,
    uncategorised_spend NUMBER(12,2)  NOT NULL,
    message             VARCHAR2(4000)
);

/* ------------------------------------------------------------------ SPECIFICATION (public) */
CREATE OR REPLACE PACKAGE pkg_budget AS
    c_warning_pct     CONSTANT NUMBER := 80;     -- alert early at 80% used
    c_breach_pct      CONSTANT NUMBER := 100;    -- breach = MORE than 100% used
    c_uncat_alert_pct CONSTANT NUMBER := 5;      -- flag a month when > 5% of spend is uncategorised

    e_no_budget     EXCEPTION;  PRAGMA EXCEPTION_INIT(e_no_budget,     -20001);
    e_invalid_input EXCEPTION;  PRAGMA EXCEPTION_INIT(e_invalid_input, -20002);
    e_no_budgets    EXCEPTION;  PRAGMA EXCEPTION_INIT(e_no_budgets,    -20003);

    FUNCTION  fn_net_spend           (p_category_id IN NUMBER, p_month IN DATE) RETURN NUMBER;
    FUNCTION  fn_utilisation_pct     (p_category_id IN NUMBER, p_month IN DATE) RETURN NUMBER;
    FUNCTION  fn_budget_status       (p_utilisation_pct IN NUMBER) RETURN VARCHAR2 DETERMINISTIC;
    FUNCTION  fn_uncategorised_spend (p_month IN DATE) RETURN NUMBER;

    PROCEDURE prc_check_budget         (p_budget_id IN NUMBER, p_status OUT VARCHAR2);
    PROCEDURE prc_check_month          (p_month IN DATE, p_warnings OUT NUMBER, p_breaches OUT NUMBER);
    PROCEDURE prc_check_all;
    PROCEDURE prc_check_category_month (p_category_id IN NUMBER, p_month IN DATE);
END pkg_budget;
/

/* ------------------------------------------------------------------ BODY (implementation) */
CREATE OR REPLACE PACKAGE BODY pkg_budget AS

    -- PRIVATE helper (not in the spec): validates a month and returns its first day.
    -- Any date inside the month is accepted, e.g. 17-Mar-2025 -> 01-Mar-2025.
    FUNCTION month_start (p_month IN DATE) RETURN DATE IS
    BEGIN
        IF p_month IS NULL THEN
            RAISE_APPLICATION_ERROR(-20002, 'Month must not be NULL');
        END IF;
        RETURN TRUNC(p_month, 'MM');
    END month_start;

    FUNCTION fmt (p_amount IN NUMBER) RETURN VARCHAR2 IS     -- 12345.5 -> 'Rs 12,345.50'
    BEGIN
        RETURN 'Rs ' || TRIM(TO_CHAR(p_amount, 'FM999,999,990.00'));
    END fmt;

    /* Net spend = expenses - refunds of the category, for transactions dated
       >= 1st of the month and < 1st of the next month (so 23:59:59 on the last day counts,
       00:00:00 on the 1st of the next month does not). Refunds count in the month received. */
    FUNCTION fn_net_spend (p_category_id IN NUMBER, p_month IN DATE) RETURN NUMBER IS
        v_start DATE := month_start(p_month);
        v_total NUMBER;
    BEGIN
        IF p_category_id IS NULL THEN
            RAISE_APPLICATION_ERROR(-20002, 'Category must not be NULL');
        END IF;
        SELECT NVL(SUM(net_spend_amount), 0)            -- virtual column: +expense / -refund
        INTO   v_total
        FROM   fact_transaction
        WHERE  category_id  =  p_category_id
        AND    txn_type     IN ('EXPENSE', 'REFUND')
        AND    txn_datetime >= v_start
        AND    txn_datetime <  ADD_MONTHS(v_start, 1);
        RETURN v_total;
    END fn_net_spend;

    FUNCTION fn_utilisation_pct (p_category_id IN NUMBER, p_month IN DATE) RETURN NUMBER IS
        v_start  DATE := month_start(p_month);
        v_budget budget.budget_amount%TYPE;              -- %TYPE: always the same type as the column
    BEGIN
        SELECT budget_amount INTO v_budget
        FROM   budget
        WHERE  category_id = p_category_id AND budget_month = v_start;
        RETURN ROUND(100 * fn_net_spend(p_category_id, v_start) / v_budget, 2);
    EXCEPTION
        WHEN NO_DATA_FOUND THEN                           -- SELECT INTO found no row
            RAISE_APPLICATION_ERROR(-20001, 'No budget for category_id ' || p_category_id
                                            || ' in ' || TO_CHAR(v_start, 'YYYY-MM'));
    END fn_utilisation_pct;

    FUNCTION fn_budget_status (p_utilisation_pct IN NUMBER) RETURN VARCHAR2 DETERMINISTIC IS
    BEGIN
        RETURN CASE
                   WHEN p_utilisation_pct IS NULL           THEN NULL
                   WHEN p_utilisation_pct >  c_breach_pct   THEN 'BREACH'
                   WHEN p_utilisation_pct >= c_warning_pct  THEN 'WARNING'
                   ELSE 'OK'
               END;
    END fn_budget_status;

    FUNCTION fn_uncategorised_spend (p_month IN DATE) RETURN NUMBER IS
        v_start DATE := month_start(p_month);
        v_total NUMBER;
    BEGIN
        SELECT NVL(SUM(f.net_spend_amount), 0)
        INTO   v_total
        FROM   fact_transaction f
        JOIN   dim_category c ON c.category_id = f.category_id
        WHERE  c.category_name = 'Uncategorised'
        AND    f.txn_datetime >= v_start
        AND    f.txn_datetime <  ADD_MONTHS(v_start, 1);
        RETURN v_total;
    END fn_uncategorised_spend;

    /* Checks one budget row. WARNING/BREACH -> MERGE an alert (insert, or update the existing
       one); OK -> delete any old alert (e.g. a refund brought spending back under 80%).
       No COMMIT here: the caller controls the transaction, so a trigger can call this too. */
    PROCEDURE prc_check_budget (p_budget_id IN NUMBER, p_status OUT VARCHAR2) IS
        v_category_id   budget.category_id%TYPE;
        v_month         budget.budget_month%TYPE;
        v_budget        budget.budget_amount%TYPE;
        v_category_name dim_category.category_name%TYPE;
        v_actual        NUMBER;
        v_pct           NUMBER;
        v_message       budget_alert.alert_message%TYPE;
    BEGIN
        SELECT b.category_id, b.budget_month, b.budget_amount, c.category_name
        INTO   v_category_id, v_month, v_budget, v_category_name
        FROM   budget b
        JOIN   dim_category c ON c.category_id = b.category_id
        WHERE  b.budget_id = p_budget_id;

        v_actual := fn_net_spend(v_category_id, v_month);
        v_pct    := 100 * v_actual / v_budget;            -- unrounded, so 100.004% is still a breach
        p_status := fn_budget_status(v_pct);

        IF p_status IN ('WARNING', 'BREACH') THEN
            v_message := v_category_name || ' ' || TO_CHAR(v_month, 'Mon-YYYY') || ': spent ' || fmt(v_actual)
                         || ' of ' || fmt(v_budget) || ' (' || TO_CHAR(ROUND(v_pct, 1), 'FM9990.0') || '%)'
                         || CASE WHEN p_status = 'BREACH'
                                 THEN ' - OVER budget by ' || fmt(v_actual - v_budget)
                                 ELSE ' - ' || fmt(v_budget - v_actual) || ' left' END;
            MERGE INTO budget_alert a
            USING (SELECT p_budget_id AS budget_id FROM dual) s
            ON (a.budget_id = s.budget_id)
            WHEN MATCHED THEN UPDATE SET
                 a.budget_amount = v_budget, a.actual_net_spend = v_actual,
                 a.utilisation_pct = ROUND(v_pct, 2), a.alert_level = p_status,
                 a.alert_message = v_message, a.alert_ts = SYSDATE
            WHEN NOT MATCHED THEN INSERT
                 (budget_id, budget_amount, actual_net_spend, utilisation_pct, alert_level, alert_message)
                 VALUES (p_budget_id, v_budget, v_actual, ROUND(v_pct, 2), p_status, v_message);
        ELSE
            DELETE FROM budget_alert WHERE budget_id = p_budget_id;
        END IF;
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            RAISE_APPLICATION_ERROR(-20001, 'Budget id ' || p_budget_id || ' does not exist');
    END prc_check_budget;

    PROCEDURE prc_check_month (p_month IN DATE, p_warnings OUT NUMBER, p_breaches OUT NUMBER) IS
        v_start    DATE := month_start(p_month);
        v_status   VARCHAR2(10);
        v_checked  PLS_INTEGER := 0;
        v_ok       PLS_INTEGER := 0;
        v_errors   PLS_INTEGER := 0;
        v_uncat    NUMBER;
        v_total    NUMBER;
        v_message  VARCHAR2(4000);
    BEGIN
        p_warnings := 0;
        p_breaches := 0;
        -- cursor FOR loop: Oracle opens, fetches and closes the cursor automatically
        FOR r IN (SELECT b.budget_id, c.category_name
                  FROM   budget b JOIN dim_category c ON c.category_id = b.category_id
                  WHERE  b.budget_month = v_start
                  ORDER  BY c.category_name)
        LOOP
            BEGIN                                          -- inner block: one bad budget must not stop the rest
                prc_check_budget(r.budget_id, v_status);
                v_checked := v_checked + 1;
                CASE v_status
                    WHEN 'BREACH'  THEN p_breaches := p_breaches + 1;
                    WHEN 'WARNING' THEN p_warnings := p_warnings + 1;
                    ELSE v_ok := v_ok + 1;
                END CASE;
            EXCEPTION
                WHEN OTHERS THEN
                    v_errors  := v_errors + 1;
                    v_message := SUBSTR(v_message || r.category_name || ': ' || SQLERRM || '; ', 1, 4000);
            END;
        END LOOP;

        IF v_checked + v_errors = 0 THEN
            RAISE_APPLICATION_ERROR(-20003, 'No budgets defined for ' || TO_CHAR(v_start, 'YYYY-MM'));
        END IF;

        -- Uncategorised spend has no budget, so report it separately
        v_uncat := fn_uncategorised_spend(v_start);
        SELECT NVL(SUM(net_spend_amount), 0) INTO v_total
        FROM   fact_transaction
        WHERE  txn_datetime >= v_start AND txn_datetime < ADD_MONTHS(v_start, 1);
        IF v_total > 0 AND 100 * v_uncat / v_total > c_uncat_alert_pct THEN
            v_message := SUBSTR(v_message || 'Uncategorised spend ' || fmt(v_uncat) || ' = '
                         || TO_CHAR(ROUND(100 * v_uncat / v_total, 1), 'FM990.0')
                         || '% of spend - review and categorise. ', 1, 4000);
        END IF;

        INSERT INTO budget_check_log (budget_month, budgets_checked, ok_count, warning_count,
                                      breach_count, error_count, uncategorised_spend, message)
        VALUES (v_start, v_checked, v_ok, p_warnings, p_breaches, v_errors, v_uncat, v_message);

        DBMS_OUTPUT.PUT_LINE(TO_CHAR(v_start, 'YYYY-MM') || '  checked ' || LPAD(v_checked, 2)
                             || '  OK ' || LPAD(v_ok, 2) || '  WARNING ' || LPAD(p_warnings, 2)
                             || '  BREACH ' || LPAD(p_breaches, 2) || '  errors ' || v_errors
                             || CASE WHEN v_message IS NOT NULL THEN '  | ' || v_message END);
    END prc_check_month;

    PROCEDURE prc_check_all IS
        v_w NUMBER; v_b NUMBER; v_tw NUMBER := 0; v_tb NUMBER := 0;
    BEGIN
        FOR m IN (SELECT DISTINCT budget_month FROM budget ORDER BY budget_month) LOOP
            prc_check_month(m.budget_month, v_w, v_b);
            v_tw := v_tw + v_w;
            v_tb := v_tb + v_b;
        END LOOP;
        DBMS_OUTPUT.PUT_LINE('TOTAL    warnings ' || v_tw || '  breaches ' || v_tb);
    END prc_check_all;

    -- Called by the trigger: re-check the budget (if any) for one category in one month
    PROCEDURE prc_check_category_month (p_category_id IN NUMBER, p_month IN DATE) IS
        v_status VARCHAR2(10);
        v_start  DATE := month_start(p_month);   -- private functions cannot be called inside SQL
    BEGIN
        FOR b IN (SELECT budget_id FROM budget
                  WHERE  category_id = p_category_id AND budget_month = v_start) LOOP
            prc_check_budget(b.budget_id, v_status);
        END LOOP;                                          -- no budget (e.g. Uncategorised) -> nothing to do
    END prc_check_category_month;

END pkg_budget;
/

SHOW ERRORS PACKAGE BODY pkg_budget
SELECT object_name, object_type, status FROM user_objects
WHERE  object_name IN ('PKG_BUDGET', 'BUDGET_CHECK_LOG') ORDER BY object_type;

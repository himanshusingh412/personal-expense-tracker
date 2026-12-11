/* =====================================================================================
   04_test_budget_scenarios.sql  -  PL/SQL budget engine: automated tests for the budget engine
   Run as  : EXPENSE_APP          ./run_sql.sh plsql/04_test_budget_scenarios.sql

   Every test inserts its own temporary transactions (IDs starting 'TEST'), checks the
   result and prints PASS / FAIL. Everything is ROLLED BACK at the end, so the real data
   is never changed. Test subjects are picked from the data, not hard-coded.
   ===================================================================================== */
SET DEFINE OFF
SET SERVEROUTPUT ON SIZE UNLIMITED

DECLARE
    v_pass PLS_INTEGER := 0;
    v_fail PLS_INTEGER := 0;
    v_seq  PLS_INTEGER := 0;

    -- ids used by the tests
    v_acc   NUMBER;  v_upi  NUMBER;  v_uncat NUMBER;  v_food NUMBER;  v_rent NUMBER;
    v_cat   NUMBER;  v_cat_name VARCHAR2(50);  v_month DATE;  v_budget NUMBER;  v_actual NUMBER;
    v_budget_id NUMBER;
    v_before NUMBER; v_after NUMBER; v_after2 NUMBER;
    v_level VARCHAR2(10); v_status VARCHAR2(10); v_cnt NUMBER;
    v_exp_id VARCHAR2(12); v_t6_id VARCHAR2(12); v_x NUMBER; v_w NUMBER; v_b NUMBER;

    PROCEDURE check_that (p_name IN VARCHAR2, p_ok IN BOOLEAN, p_detail IN VARCHAR2 DEFAULT NULL) IS
    BEGIN
        IF p_ok THEN v_pass := v_pass + 1; DBMS_OUTPUT.PUT_LINE('PASS  ' || p_name);
        ELSE         v_fail := v_fail + 1; DBMS_OUTPUT.PUT_LINE('FAIL  ' || p_name || '  -> ' || p_detail);
        END IF;
    END check_that;

    -- inserts one test transaction and returns its id
    FUNCTION add_txn (p_type VARCHAR2, p_amount NUMBER, p_category_id NUMBER, p_dt DATE,
                      p_original VARCHAR2 DEFAULT NULL) RETURN VARCHAR2 IS
        v_id VARCHAR2(12);
    BEGIN
        v_seq := v_seq + 1;
        v_id  := 'TEST' || LPAD(v_seq, 4, '0');
        INSERT INTO fact_transaction (txn_id, txn_datetime, date_key, account_id, category_id,
                                      payment_method_id, txn_type, dr_cr, amount, merchant,
                                      description, category_source, original_txn_id)
        VALUES (v_id, p_dt, TO_NUMBER(TO_CHAR(p_dt, 'YYYYMMDD')), v_acc, p_category_id, v_upi,
                p_type, CASE p_type WHEN 'EXPENSE' THEN 'DR' ELSE 'CR' END, p_amount, 'Test Merchant',
                'automated test', 'MANUAL', p_original);
        RETURN v_id;
    END add_txn;

    FUNCTION alert_level_of (p_budget_id NUMBER) RETURN VARCHAR2 IS
        v VARCHAR2(10);
    BEGIN
        SELECT MAX(alert_level) INTO v FROM budget_alert WHERE budget_id = p_budget_id;
        RETURN NVL(v, 'NONE');
    END alert_level_of;

    FUNCTION cat_id (p_name VARCHAR2) RETURN NUMBER IS
        v NUMBER;
    BEGIN
        SELECT category_id INTO v FROM dim_category WHERE category_name = p_name;
        RETURN v;
    END cat_id;
BEGIN
    SAVEPOINT before_tests;
    SELECT account_id INTO v_acc FROM dim_account WHERE account_name = 'HDFC Savings';
    SELECT payment_method_id INTO v_upi FROM dim_payment_method WHERE method_name = 'UPI';
    v_uncat := cat_id('Uncategorised');  v_food := cat_id('Food & Dining');  v_rent := cat_id('Rent');

    DBMS_OUTPUT.PUT_LINE('--- T1 consistency: PL/SQL status = SQL view status for all 144 budgets');
    pkg_budget.prc_check_all;
    SELECT COUNT(*) INTO v_cnt FROM v_budget_vs_actual v LEFT JOIN budget_alert a ON a.budget_id = v.budget_id
    WHERE  v.budget_status <> NVL(a.alert_level, 'OK');
    check_that('T1 all budgets agree with v_budget_vs_actual', v_cnt = 0, v_cnt || ' mismatches');

    DBMS_OUTPUT.PUT_LINE('--- T2 boundary: exactly 100% used is a WARNING, not a BREACH');
    SELECT budget_id, utilisation_pct INTO v_budget_id, v_x FROM v_budget_vs_actual
    WHERE  category_id = v_rent AND year_month = '2025-03';
    check_that('T2 Rent Mar-2025 at ' || v_x || '% -> WARNING', v_x = 100 AND alert_level_of(v_budget_id) = 'WARNING',
               'level ' || alert_level_of(v_budget_id));
    check_that('T2b fn_budget_status(100)=WARNING, (100.01)=BREACH, (79.99)=OK',
               pkg_budget.fn_budget_status(100) = 'WARNING' AND pkg_budget.fn_budget_status(100.01) = 'BREACH'
               AND pkg_budget.fn_budget_status(79.99) = 'OK');

    DBMS_OUTPUT.PUT_LINE('--- T3 automatic breach: a new expense pushes an OK budget over 100%');
    SELECT budget_id, category_id, category_name, budget_month, budget_amount, actual_net_spend
    INTO   v_budget_id, v_cat, v_cat_name, v_month, v_budget, v_actual
    FROM   v_budget_vs_actual
    WHERE  budget_status = 'OK' AND category_id <> v_rent
    ORDER  BY utilisation_pct, budget_month FETCH FIRST 1 ROW ONLY;
    v_exp_id := add_txn('EXPENSE', v_budget - v_actual + 500, v_cat, v_month + 14 + 12/24);
    check_that('T3 ' || v_cat_name || ' ' || TO_CHAR(v_month, 'Mon-YY') || ': trigger created a BREACH alert',
               alert_level_of(v_budget_id) = 'BREACH', 'level ' || alert_level_of(v_budget_id));

    DBMS_OUTPUT.PUT_LINE('--- T4 refund: refunding that expense brings the budget back to OK');
    v_x := pkg_budget.fn_utilisation_pct(v_cat, v_month);
    DECLARE v_r VARCHAR2(12); BEGIN v_r := add_txn('REFUND', v_budget - v_actual + 500, v_cat, v_month + 20, v_exp_id); END;
    check_that('T4 utilisation ' || v_x || '% -> ' || pkg_budget.fn_utilisation_pct(v_cat, v_month) || '%, alert cleared',
               alert_level_of(v_budget_id) = 'NONE' AND pkg_budget.fn_net_spend(v_cat, v_month) = v_actual,
               'level ' || alert_level_of(v_budget_id));

    DBMS_OUTPUT.PUT_LINE('--- T5 refund rules enforced by the trigger');
    BEGIN
        DECLARE v_r VARCHAR2(12); BEGIN v_r := add_txn('REFUND', 1, v_cat, v_month + 21, v_exp_id); END;
        check_that('T5a refund beyond the purchase amount is rejected', FALSE, 'insert succeeded');
    EXCEPTION WHEN OTHERS THEN
        check_that('T5a refund beyond the purchase amount is rejected (ORA' || SQLCODE || ')', SQLCODE = -20010, SQLERRM);
    END;
    BEGIN
        v_exp_id := add_txn('EXPENSE', 1000, v_food, DATE '2025-06-10' + 13/24);
        DECLARE v_r VARCHAR2(12); BEGIN v_r := add_txn('REFUND', 500, v_uncat, DATE '2025-06-12', v_exp_id); END;
        check_that('T5b refund in a different category is rejected', FALSE, 'insert succeeded');
    EXCEPTION WHEN OTHERS THEN
        check_that('T5b refund in a different category is rejected (ORA' || SQLCODE || ')', SQLCODE = -20012, SQLERRM);
    END;
    BEGIN
        DECLARE v_r VARCHAR2(12); BEGIN v_r := add_txn('REFUND', 500, v_food, DATE '2025-06-01', v_exp_id); END;
        check_that('T5c refund dated before the purchase is rejected', FALSE, 'insert succeeded');
    EXCEPTION WHEN OTHERS THEN
        check_that('T5c refund dated before the purchase is rejected (ORA' || SQLCODE || ')', SQLCODE = -20013, SQLERRM);
    END;
    BEGIN
        SELECT MIN(txn_id) INTO v_exp_id FROM fact_transaction WHERE txn_type = 'INCOME';
        DECLARE v_r VARCHAR2(12); BEGIN v_r := add_txn('REFUND', 10, v_food, DATE '2025-12-30', v_exp_id); END;
        check_that('T5d refund of an INCOME transaction is rejected', FALSE, 'insert succeeded');
    EXCEPTION WHEN OTHERS THEN
        check_that('T5d refund of an INCOME transaction is rejected (ORA' || SQLCODE || ')', SQLCODE = -20011, SQLERRM);
    END;

    DBMS_OUTPUT.PUT_LINE('--- T6 month-end boundary: 23:59:59 on 31-Jan is January, 00:00:00 on 1-Feb is February');
    v_before := pkg_budget.fn_net_spend(v_food, DATE '2025-01-01');
    v_after  := pkg_budget.fn_net_spend(v_food, DATE '2025-02-01');
    v_t6_id  := add_txn('EXPENSE', 111, v_food, TO_DATE('2025-01-31 23:59:59', 'YYYY-MM-DD HH24:MI:SS'));
    v_exp_id := add_txn('EXPENSE', 222, v_food, TO_DATE('2025-02-01 00:00:00', 'YYYY-MM-DD HH24:MI:SS'));
    check_that('T6a 31-Jan 23:59:59 counted in January (+111)',
               pkg_budget.fn_net_spend(v_food, DATE '2025-01-15') - v_before = 111);
    check_that('T6b 01-Feb 00:00:00 counted in February (+222)',
               pkg_budget.fn_net_spend(v_food, DATE '2025-02-15') - v_after = 222);

    DBMS_OUTPUT.PUT_LINE('--- T7 uncategorised: counted in spend, has no budget, never raises a budget alert');
    v_before := pkg_budget.fn_uncategorised_spend(DATE '2025-03-01');
    SELECT COUNT(*) INTO v_cnt FROM budget_alert;
    v_exp_id := add_txn('EXPENSE', 999, v_uncat, DATE '2025-03-18' + 15/24);
    v_after  := pkg_budget.fn_uncategorised_spend(DATE '2025-03-01');
    SELECT COUNT(*) INTO v_x FROM budget_alert;
    check_that('T7a uncategorised spend increased by 999', v_after - v_before = 999);
    check_that('T7b no new budget alert created', v_x = v_cnt);
    BEGIN
        v_x := pkg_budget.fn_utilisation_pct(v_uncat, DATE '2025-03-01');
        check_that('T7c utilisation of a category without budget raises an error', FALSE, 'returned ' || v_x);
    EXCEPTION WHEN pkg_budget.e_no_budget THEN
        check_that('T7c utilisation of a category without budget raises e_no_budget (ORA-20001)', TRUE);
    END;

    DBMS_OUTPUT.PUT_LINE('--- T8 budget change: raising a breached budget clears the breach');
    SELECT budget_id, category_id, budget_month, actual_net_spend INTO v_budget_id, v_cat, v_month, v_actual
    FROM   v_budget_vs_actual WHERE budget_status = 'BREACH'
    ORDER  BY utilisation_pct DESC FETCH FIRST 1 ROW ONLY;
    UPDATE budget SET budget_amount = v_actual * 2 WHERE budget_id = v_budget_id;
    pkg_budget.prc_check_budget(v_budget_id, v_status);
    check_that('T8 budget doubled to 2x actual -> status OK and alert removed',
               v_status = 'OK' AND alert_level_of(v_budget_id) = 'NONE', 'status ' || v_status);

    DBMS_OUTPUT.PUT_LINE('--- T9 invalid input is rejected with a clear error');
    BEGIN
        v_x := pkg_budget.fn_net_spend(v_food, NULL);
        check_that('T9a NULL month rejected', FALSE, 'returned ' || v_x);
    EXCEPTION WHEN pkg_budget.e_invalid_input THEN check_that('T9a NULL month rejected (ORA-20002)', TRUE);
    END;
    BEGIN
        pkg_budget.prc_check_budget(-1, v_status);
        check_that('T9b unknown budget id rejected', FALSE, 'status ' || v_status);
    EXCEPTION WHEN pkg_budget.e_no_budget THEN check_that('T9b unknown budget id rejected (ORA-20001)', TRUE);
    END;
    BEGIN
        pkg_budget.prc_check_month(DATE '2030-01-01', v_w, v_b);
        check_that('T9c month without budgets rejected', FALSE, 'no error');
    EXCEPTION WHEN pkg_budget.e_no_budgets THEN check_that('T9c month without budgets rejected (ORA-20003)', TRUE);
    END;

    DBMS_OUTPUT.PUT_LINE('--- T10 a deleted transaction is removed from the budget automatically');
    v_before := pkg_budget.fn_net_spend(v_food, DATE '2025-01-01');
    DELETE FROM fact_transaction WHERE txn_id = v_t6_id;             -- the 111 expense from T6
    check_that('T10 deleting the 111 expense lowers January Food spend by 111',
               v_before - pkg_budget.fn_net_spend(v_food, DATE '2025-01-01') = 111);

    ROLLBACK TO before_tests;                                           -- undo every test change
    DBMS_OUTPUT.PUT_LINE(CHR(10) || 'RESULT: ' || v_pass || ' passed, ' || v_fail || ' failed');
    SELECT COUNT(*) INTO v_cnt FROM fact_transaction WHERE txn_id LIKE 'TEST%';
    DBMS_OUTPUT.PUT_LINE('Clean-up check: ' || v_cnt || ' test rows left in the database');
END;
/

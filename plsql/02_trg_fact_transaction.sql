/* =====================================================================================
   02_trg_fact_transaction.sql  -  PL/SQL budget engine: automatic budget-breach detection
   Run as  : EXPENSE_APP          ./run_sql.sh plsql/02_trg_fact_transaction.sql

   TRG_FACT_TXN_BUDGET fires whenever transactions are inserted, updated or deleted. It:
     1. validates refunds   - original must be an EXPENSE of the same category, dated on or
                              before the refund, and total refunds may not exceed the original
     2. re-checks budgets   - for every category-month touched, calls PKG_BUDGET so the
                              BUDGET_ALERT table is always up to date (breach detected instantly)

   Why a COMPOUND trigger?
     A normal row-level trigger may NOT query the table it is defined on while that table
     is changing (error ORA-04091 "table is mutating"). A compound trigger remembers the
     affected rows in the AFTER EACH ROW section and does the queries once, in the
     AFTER STATEMENT section, when the table is stable again. Bonus: a 500-row insert
     re-checks each affected budget once instead of 500 times.
   Error codes  -20010 refund exceeds original   -20011 original is not an expense
                -20012 refund category differs  -20013 refund dated before purchase
   ===================================================================================== */
SET DEFINE OFF

CREATE OR REPLACE TRIGGER trg_fact_txn_budget
FOR INSERT OR UPDATE OR DELETE ON fact_transaction
COMPOUND TRIGGER

    -- Category-months to re-check. Keyed by text 'category_id|YYYYMM' so each is stored once.
    TYPE t_key_map  IS TABLE OF DATE INDEX BY VARCHAR2(40);
    TYPE t_txn_list IS TABLE OF fact_transaction.txn_id%TYPE INDEX BY PLS_INTEGER;
    g_to_check t_key_map;
    g_refunds  t_txn_list;

    PROCEDURE remember (p_category_id IN NUMBER, p_dt IN DATE, p_type IN VARCHAR2) IS
    BEGIN
        IF p_type IN ('EXPENSE', 'REFUND') THEN          -- income and transfers never affect a budget
            g_to_check(p_category_id || '|' || TO_CHAR(p_dt, 'YYYYMM')) := TRUNC(p_dt, 'MM');
        END IF;
    END remember;

    BEFORE STATEMENT IS
    BEGIN
        g_to_check.DELETE;                               -- start every statement with empty lists
        g_refunds.DELETE;
    END BEFORE STATEMENT;

    AFTER EACH ROW IS
    BEGIN
        IF INSERTING OR UPDATING THEN
            remember(:NEW.category_id, :NEW.txn_datetime, :NEW.txn_type);
            IF :NEW.txn_type = 'REFUND' AND :NEW.original_txn_id IS NOT NULL THEN
                g_refunds(g_refunds.COUNT + 1) := :NEW.txn_id;
            END IF;
        END IF;
        IF DELETING OR UPDATING THEN                     -- the OLD month/category may change too
            remember(:OLD.category_id, :OLD.txn_datetime, :OLD.txn_type);
        END IF;
    END AFTER EACH ROW;

    AFTER STATEMENT IS
        v_key            VARCHAR2(40);
        v_refund_amt     NUMBER;
        v_refund_cat     NUMBER;
        v_refund_dt      DATE;
        v_orig_type      fact_transaction.txn_type%TYPE;
        v_orig_cat       NUMBER;
        v_orig_dt        DATE;
        v_orig_amt       NUMBER;
        v_total_refunded NUMBER;
        v_orig_id        fact_transaction.txn_id%TYPE;
    BEGIN
        -- 1. validate refunds (raising an error here rolls back the whole statement)
        FOR i IN 1 .. g_refunds.COUNT LOOP
            SELECT r.amount, r.category_id, r.txn_datetime, r.original_txn_id,
                   o.txn_type, o.category_id, o.txn_datetime, o.amount,
                   (SELECT SUM(x.amount) FROM fact_transaction x
                    WHERE  x.original_txn_id = r.original_txn_id AND x.txn_type = 'REFUND')
            INTO   v_refund_amt, v_refund_cat, v_refund_dt, v_orig_id,
                   v_orig_type, v_orig_cat, v_orig_dt, v_orig_amt, v_total_refunded
            FROM   fact_transaction r
            JOIN   fact_transaction o ON o.txn_id = r.original_txn_id
            WHERE  r.txn_id = g_refunds(i);

            IF v_orig_type <> 'EXPENSE' THEN
                RAISE_APPLICATION_ERROR(-20011, 'Refund ' || g_refunds(i) || ': original '
                                        || v_orig_id || ' is a ' || v_orig_type || ', not an EXPENSE');
            ELSIF v_refund_cat <> v_orig_cat THEN
                RAISE_APPLICATION_ERROR(-20012, 'Refund ' || g_refunds(i)
                                        || ' must have the same category as purchase ' || v_orig_id);
            ELSIF v_refund_dt < v_orig_dt THEN
                RAISE_APPLICATION_ERROR(-20013, 'Refund ' || g_refunds(i) || ' is dated before purchase ' || v_orig_id);
            ELSIF v_total_refunded > v_orig_amt THEN
                RAISE_APPLICATION_ERROR(-20010, 'Refunds of ' || v_orig_id || ' total ' || v_total_refunded
                                        || ', more than the purchase amount ' || v_orig_amt);
            END IF;
        END LOOP;

        -- 2. re-check the budget of every category-month that changed
        v_key := g_to_check.FIRST;
        WHILE v_key IS NOT NULL LOOP
            pkg_budget.prc_check_category_month(TO_NUMBER(SUBSTR(v_key, 1, INSTR(v_key, '|') - 1)),
                                                g_to_check(v_key));
            v_key := g_to_check.NEXT(v_key);
        END LOOP;
    END AFTER STATEMENT;

END trg_fact_txn_budget;
/

SHOW ERRORS TRIGGER trg_fact_txn_budget
SELECT trigger_name, trigger_type, triggering_event, status FROM user_triggers;

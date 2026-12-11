# Viva Preparation (P18)

Part 1 explains the most important code in simple words. Part 2 has the viva questions with model
answers - cover the answer, say yours aloud, then compare.

---

## Part 1 - The key code, explained simply

### 1. Month filter in PL/SQL (`plsql/01_pkg_budget.sql`, `fn_net_spend`)
```sql
SELECT NVL(SUM(net_spend_amount), 0) INTO v_total
FROM   fact_transaction
WHERE  category_id  =  p_category_id
AND    txn_type     IN ('EXPENSE', 'REFUND')
AND    txn_datetime >= v_start
AND    txn_datetime <  ADD_MONTHS(v_start, 1);
```
- `SUM(net_spend_amount)` adds up the virtual column: + for an expense, - for a refund. So the result
  is already "expenses minus refunds".
- `NVL(..., 0)` turns "no rows" (NULL) into 0, so a month with no spending returns 0, not NULL.
- `INTO v_total` stores the single result in a PL/SQL variable.
- `>= v_start AND < ADD_MONTHS(v_start, 1)` is the **half-open** month: from 00:00:00 on the 1st up to,
  but not including, 00:00:00 on the 1st of the next month. A payment at 23:59:59 on 31 January is in
  January; one at 00:00:00 on 1 February is in February.

### 2. Budget status (`fn_budget_status`)
```sql
RETURN CASE WHEN p_utilisation_pct IS NULL          THEN NULL
            WHEN p_utilisation_pct >  c_breach_pct  THEN 'BREACH'
            WHEN p_utilisation_pct >= c_warning_pct THEN 'WARNING'
            ELSE 'OK' END;
```
- `CASE` checks the conditions top to bottom and returns the first one that is true.
- `> 100` is a breach, so exactly 100% (rent of Rs 15,000 against a budget of Rs 15,000) is a WARNING.
- The thresholds are package constants, so they are defined once and used everywhere.

### 3. Creating or updating an alert (`prc_check_budget`)
```sql
MERGE INTO budget_alert a
USING (SELECT p_budget_id AS budget_id FROM dual) s
ON (a.budget_id = s.budget_id)
WHEN MATCHED     THEN UPDATE SET ... alert_level = p_status ...
WHEN NOT MATCHED THEN INSERT (...) VALUES (...);
```
- `MERGE` = "update if it exists, insert if it does not" in one statement (an "upsert").
- `dual` is Oracle's one-row dummy table, used here to turn a variable into a row.
- If the status is OK, the procedure deletes any old alert - for example after a refund.

### 4. The compound trigger (`plsql/02_trg_fact_transaction.sql`)
- `AFTER EACH ROW` only **remembers** which category-month changed (in a PL/SQL collection).
- `AFTER STATEMENT` runs once at the end, validates refunds and re-checks those budgets.
- Why not do it in the row section? A row-level trigger may not query its own table while it is
  changing - Oracle raises **ORA-04091 "table is mutating"**. The compound trigger avoids this and
  also checks each budget once instead of once per row.
- `RAISE_APPLICATION_ERROR(-20010, '...')` stops the statement with our own error code and message;
  the whole INSERT is rolled back.

### 5. Removing duplicates without losing data (`src/02_clean_data.py`)
```python
dup_mask = df.duplicated(keep="first")
df = reject(df, dup_mask, "DUPLICATE_ROW")
```
- `duplicated(keep="first")` marks every copy of a row except the first one as True.
- `reject()` moves those rows to a list of rejected rows with a reason instead of deleting them, so
  `raw rows = clean rows + rejected rows` can be proved (test T01).

### 6. Categorisation order (`src/categorise.py`)
1. TRANSFER -> "Account Transfer". 2. REFUND -> category of the purchase it refunds.
3. The person's own tag (spelling cleaned: "food", "FOOD" -> "Food & Dining").
4. Keyword rule on merchant + description, matched as a whole word (`\bola\b` matches "Ola", not "Coca-Cola").
5. Nothing matched -> "Uncategorised" (kept in all totals; it just has no budget).

### 7. LAG window function (`sql/queries.sql`, Q4)
```sql
LAG(net_expense) OVER (ORDER BY year_month) AS prev_month
```
- `LAG` looks at the value in the **previous row**; `OVER (ORDER BY year_month)` defines what
  "previous" means. It gives last month's spend next to this month's without a self-join.

---

## Part 2 - Viva questions with model answers

**Q1. What problem does your project solve?**
It combines a year of transactions from five accounts, cleans and categorises them, compares
spending with monthly budgets and flags breaches automatically, so a person can see where money goes
and where they overspend. Result: 39.33% savings rate, 34 of 144 category-months over budget.

**Q2. Why a star schema?**
One fact table (transactions) surrounded by dimension tables (date, account, category, payment
method). Queries become simple joins, Power BI works best with it, and descriptive data is stored
once instead of in every transaction row.

**Q3. How do you prove the monthly totals match the source?**
The generator keeps an answer key of true monthly totals (`bank_control_totals.csv`). Tests compare it
with the cleaned Python data and with Oracle's `V_MONTHLY_SUMMARY` for 12 months x 6 metrics with a
tolerance of half a paisa. All pass (T14, T17, T18).

**Q4. How are refunds handled?**
A refund is a separate CR row linked to the original purchase by `original_txn_id`. It takes the same
category and reduces net spend in the month the refund is received. The trigger rejects refunds that
are larger than the purchase (ORA-20010), in another category (-20012), dated before the purchase
(-20013) or linked to income (-20011).

**Q5. Why can a category show negative spending in a month?**
Because refunds count in the month they are received. If a trip was booked in one month and refunded
in the next, the next month has a refund but no expense, so its net spend is negative.

**Q6. What is the month-end boundary problem?**
`txn_datetime BETWEEN '01-JAN' AND '31-JAN'` stops at 00:00:00 on 31 January, so later payments that
day are lost. Query Q2 shows the BETWEEN version misses late-night transactions in every month. I use
`>= 1st AND < 1st of next month`.

**Q7. Why are transfers excluded from expenses?**
Paying the credit-card bill from a savings account moves money between my own accounts. The purchases
were already counted when made on the card; counting the bill too would double the spending.

**Q8. What happens to uncategorised expenses?**
They get the real category "Uncategorised", stay in every total (Rs 27,806.98, 5.13% of spend), have
no budget, and months where they exceed 5% are flagged in the PL/SQL run log for review.

**Q9. What is the difference between a procedure and a function?**
A function returns one value and can be used inside SQL (`fn_net_spend`). A procedure performs
actions and returns values through OUT parameters (`prc_check_month(p_month, p_warnings OUT, p_breaches OUT)`).

**Q10. What is a mutating-table error and how did you avoid it?**
ORA-04091: a row-level trigger cannot query the table that is being changed. I used a compound
trigger: rows are remembered in AFTER EACH ROW and the queries run in AFTER STATEMENT.

**Q11. Why does the staging table have only VARCHAR2 columns?**
So that loading the CSV never fails on a bad value. Conversion (`TO_DATE`, `TO_NUMBER`) happens in SQL
afterwards, where problems can be found and reported with a query.

**Q12. What are virtual columns?**
Columns whose value Oracle calculates from other columns when they are read
(`net_spend_amount`, `balance_effect`). They are never stored, so they can never be out of date.

**Q13. Why is amount always positive?**
Direction comes from `txn_type` and `dr_cr`. A CHECK constraint (`amount > 0`) blocks sign mistakes;
8 negative amounts in the raw data were corrected and flagged `sign_corrected = 'Y'`.

**Q14. Why did you generate data instead of downloading it?**
Public datasets rarely contain refunds, transfers, budgets and month-end cases together, and real bank
data is private. A fixed seed makes the data reproducible and gives an answer key to prove correctness.

**Q15. What does MERGE do in load.sql?**
It inserts new dimension rows and updates existing ones, so IDs stay the same when the pipeline is
run again (idempotent loading).

**Q16. Explain a DAX measure you used.**
`Savings Rate % = DIVIDE([Net Savings], [Total Income])`. DIVIDE returns blank instead of an error
when income is zero, and because it uses measures it respects every slicer.

**Q17. Why do Power BI's fact and budget tables not join directly?**
They have different grain (transaction vs category-month). Both connect to the shared date and
category dimensions, so a slicer on month or category filters both correctly.

**Q18. What are your project's limitations?**
Synthetic data, keyword categorisation, cash-basis refunds, one person and one currency, and Power BI
Desktop only on Windows.

**Q19. How would you extend it?**
Import real bank statements, learn categories from history (machine learning), add a form or app for
new transactions, schedule the PL/SQL check with DBMS_SCHEDULER and email alerts.

**Q20. How long does the pipeline take and how do you know everything works?**
About 20 seconds for `./run_pipeline.sh`. `tests/test_pipeline.py` runs 47 checks - data quality,
edge cases, Python = Oracle = source, database constraints and 19 PL/SQL scenarios - and all pass.

---

**Practise tip:** ask your AI assistant "Quiz me with 10 viva questions from docs/05_Viva_Prep.md, one at
a time, and tell me whether my answer is right."

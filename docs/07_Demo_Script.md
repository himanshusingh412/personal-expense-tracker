# Demo Video Script (about 6 minutes)

Record the screen with QuickTime (File -> New Screen Recording) and speak while you go.

| Time | Show | Say |
|---|---|---|
| 0:00 | README on GitHub | "This is my Personal Expense Tracker and Budget Dashboard, project 9. It uses Python, Oracle SQL, PL/SQL and Power BI." |
| 0:30 | `docs/diagrams/architecture.png` | "Data flows from raw CSV, through Python cleaning, into an Oracle star schema, where PL/SQL checks budgets, and on to Power BI." |
| 1:00 | `data/raw/raw_transactions.csv` in VS Code | "The raw data is messy on purpose: duplicates, missing amounts, impossible dates, mixed spelling." |
| 1:30 | Terminal: `./run_pipeline.sh` | "One command runs everything in about 20 seconds." Wait for `47 passed, 0 failed`. |
| 2:00 | `reports/data_quality_log.csv` | "852 raw rows became 815 clean rows; 37 were rejected, each with a reason. Nothing is dropped silently." |
| 2:30 | `docs/diagrams/er_diagram.png` | "The star schema: one fact table and four dimensions, with primary keys, foreign keys and CHECK constraints." |
| 3:00 | SQL Developer (VS Code): run Q2 from `sql/queries.sql` | "This query shows why BETWEEN loses late-night transactions at month end, and the correct half-open filter." |
| 3:30 | Run `./run_sql.sh plsql/03_run_budget_check.sql` | "The PL/SQL package found 34 breaches and 40 warnings, for example Personal Care over budget in 8 months." |
| 4:15 | Run `./run_sql.sh plsql/04_test_budget_scenarios.sql` | "A new expense creates a breach instantly through the trigger, a refund clears it, and invalid refunds are rejected. 19 scenarios pass." |
| 5:00 | Power BI dashboard pages 1-3 + drill-through | "KPI cards, the category pie, the monthly trend line, budget vs actual, slicers and drill-down." |
| 5:40 | `reports/eda_insights.md` | "Savings rate 39.33%; recommendations: realistic Personal Care budget, less food delivery, add rules for uncategorised merchants." |
| 6:00 | End | "Thank you." |

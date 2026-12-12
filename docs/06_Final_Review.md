# Final Review (P20) - strict evaluator check

Checked against: (a) the 11 deliverables and 7 acceptance criteria of the project brief, (b) every
"Produces" item of the prompt pack (P1-P20). The prompt pack's own "Must Submit" sheet was not
available; check it again with that sheet before submission.

Legend: **Done** = present and verified, **Pending** = must be done by the student before submission.

## A. Project-brief deliverables

| # | Deliverable | Status | Where / evidence |
|---|---|---|---|
| 1 | Problem statement and KPI definitions | Done | `docs/01_Synopsis.docx`, `docs/02_SRS.docx` (definitions), `reports/kpis.json` |
| 2 | ER or star-schema diagram | Done | `docs/diagrams/er_diagram.png` (+ `.dot` source) |
| 3 | Python data-cleaning script / notebook | Done | `src/02_clean_data.py`, `notebooks/Analysis.ipynb` |
| 4 | Oracle SQL scripts (DDL, load, queries, views) | Done | `sql/schema.sql`, `sql/load.sql`, `sql/queries.sql`, `sql/views.sql` |
| 5 | PL/SQL budget checking | Done | `plsql/01_pkg_budget.sql`, `plsql/02_trg_fact_transaction.sql` |
| 6 | Power BI dashboard (.pbix) | **Almost done** | Ready-made project `powerbi/Expense_Dashboard/Expense_Dashboard.pbip` (model, 23 measures, 4 pages); open on Windows, refresh, save as .pbix |
| 7 | Data-quality report | Done | `reports/data_quality_report.md`, `reports/data_quality_log.csv` |
| 8 | Business insights summary | Done | `reports/eda_insights.md`, report section 6 |
| 9 | Professional README | Done | `README.md` (add the demo link and dashboard screenshot when available) |
| 10 | GitHub repository | Done | https://github.com/himanshusingh412/personal-expense-tracker (public, branch main) |
| 11 | Project demonstration video | Skipped (student's choice) | Live-demo script: `docs/07_Demo_Script.md` |

## B. Acceptance criteria

| Criterion | Status | Evidence |
|---|---|---|
| Monthly totals match the original CSV source | Done | tests T14, T17, T18 (12 months x 6 metrics, tolerance Rs 0.005) |
| Budget breaches flagged using PL/SQL | Done | 34 breaches, 40 warnings; tests T24, T25 |
| Category-wise pie chart in dashboard | Built in project, **verify on Windows** | Overview page of the .pbip |
| Monthly spending trend line in dashboard | Built in project, **verify on Windows** | chart 01; Overview page of the .pbip |
| Uncategorised expenses handled | Done | tests T12, P7a-P7c |
| Refund transactions handled | Done | tests T10, T11, P4, P5a-P5d |
| Month-end boundary dates handled | Done | tests T13, T21, T22, P6a, P6b; query Q2 |

## C. Prompt-pack outputs

| ID | Produces | Status | File |
|---|---|---|---|
| P1 | Problem + objectives + business questions | Done | `docs/01_Synopsis.docx` sections 1-3 |
| P2 | Synopsis | Done | `docs/01_Synopsis.docx` (one page) |
| P3 | SRS | Done | `docs/02_SRS.docx` (FR1-FR15, NFR1-NFR8, AC1-AC8) |
| P4 | Dataset script | Done | `src/01_generate_data.py` (fixed seed 314) |
| P5 | Data dictionary | Done | `docs/Data_Dictionary.xlsx` |
| P6 | Cleaning + data_quality_log.csv | Done | `src/02_clean_data.py`, `reports/data_quality_log.csv` |
| P7 | Schema + diagram | Done | `sql/schema.sql` (Oracle; SQLite differences noted in `src/03_load_sql.py`), `docs/diagrams/er_diagram.png` |
| P8 | Load + SQL, results as CSV | Done | `src/03_load_sql.py`, `sql/queries.sql`, `reports/sql_results/` (18 CSVs) |
| P9 | KPIs + charts | Done | `src/04_analysis_charts.py`, `reports/kpis.json`, `reports/charts/` (8 PNGs) |
| P10 | Notebook | Done | `notebooks/Analysis.ipynb` (markdown before every code cell, ends with insights) |
| P11 | Streamlit app | Not applicable | Project uses the Power BI route (brief requires Power BI) |
| P12 | Power BI model steps + DAX | Done | `docs/04_PowerBI_Guide.md` Part A (23 measures) |
| P13 | Power BI report layout | Done (4 pages generated) / save as .pbix on Windows | `src/08_build_powerbi_project.py`, `powerbi/Expense_Dashboard/` |
| P14 | Excel route | Not applicable | Power BI route chosen |
| P15 | Tests | Done | `tests/test_pipeline.py`, `reports/test_results.csv` (47 PASS) |
| P16 | README | Done | `README.md` |
| P17 | Report | Done | `docs/03_Report.docx` (+ `docs/pdf/03_Report.pdf`) |
| P18 | Explain and viva | Done | `docs/05_Viva_Prep.md` (20 questions) |
| P19 | Debug | Not needed | No open errors |
| P20 | Final review | Done | this file |

## D. Consistency checks

| Check | Result |
|---|---|
| Every number in README and report comes from `reports/kpis.json` / generated reports | Yes (KPIs read by script or copied from the generated files) |
| Python = Oracle = source monthly totals | Yes, all 12 months |
| File and table names consistent across code, SQL and docs | Yes (`src/`, `sql/`, `plsql/`, `reports/`, `docs/`) |
| Secrets out of Git | Yes - `.env` is git-ignored; `.env.example` has placeholders |
| Reproducible from scratch | Yes - `./run_pipeline.sh` in about 20 seconds, 47 / 47 tests pass |

## E. To do before submission
1. On Windows open `powerbi/Expense_Dashboard/Expense_Dashboard.pbip`, set DataFolder, refresh, save as `.pbix`; check the cards
   against the expected-values table; save screenshots to `powerbi/screenshots/`.
2. Add one dashboard screenshot to the README and to the report (section 5).
3. Done - repository pushed to https://github.com/himanshusingh412/personal-expense-tracker
4. Demo video skipped; use `docs/07_Demo_Script.md` for a live demo if asked.
5. Roll number (2500320100566) and section added to the synopsis, SRS, report and README; add the guide's name if required.

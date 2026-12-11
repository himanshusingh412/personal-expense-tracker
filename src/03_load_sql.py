"""
03_load_sql.py
Step P8 (Load + SQL) - builds the Oracle database from scratch, loads the cleaned data,
then runs every query in sql/queries.sql and saves each result as a CSV.

  STEP 1  export data/clean -> data/oracle_load/stg_*.csv   (with pre-load checks)
  STEP 2  run, in order, with SQLcl (./run_sql.sh):
            sql/schema.sql   create tables, keys and CHECK constraints (star schema)
            sql/load.sql     CSV -> staging tables -> dimensions, fact and budget tables
            sql/views.sql    reporting views used by the queries and Power BI
            plsql/01_pkg_budget.sql, plsql/02_trg_fact_transaction.sql   budget engine + trigger
            plsql/03_run_budget_check.sql                                 creates budget alerts
  STEP 3  run each query of sql/queries.sql through the Python Oracle driver and save
          reports/sql_results/Qnn_<name>.csv

Why Oracle and not SQLite? The project brief requires Oracle SQL and PL/SQL. Things that
would differ in SQLite: no PL/SQL, no IDENTITY columns (use INTEGER PRIMARY KEY), no
CONNECT BY (use a recursive CTE), DATE stored as TEXT, no RATIO_TO_REPORT, no MERGE
(use INSERT ... ON CONFLICT), and CHECK constraints cannot call TO_CHAR.

Run from the project root (Oracle container must be running):   python src/03_load_sql.py
"""
import os
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import oracledb
import pandas as pd
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
CLEAN, REF, OUT = ROOT / "data/clean", ROOT / "data/reference", ROOT / "data/oracle_load"
RESULTS, LOGS = ROOT / "reports/sql_results", ROOT / "reports/logs"
for folder in (OUT, RESULTS, LOGS):
    folder.mkdir(parents=True, exist_ok=True)
load_dotenv(ROOT / ".env")

print("STEP 1  export clean data as load-ready CSV files (data/oracle_load/)")

tx = pd.read_csv(CLEAN / "transactions_categorised.csv")
budgets = pd.read_csv(CLEAN / "budgets_clean.csv")
accounts = pd.read_csv(CLEAN / "accounts_clean.csv")
categories = pd.read_csv(REF / "categories.csv")

# ---- pre-load checks: catch problems here instead of as Oracle load errors -------------------
# Maximum lengths must match the VARCHAR2 sizes used in sql/schema.sql
MAX_LEN = {"txn_id": 12, "account_name": 50, "category_name": 50, "merchant": 100,
           "description": 200, "payment_method": 30, "original_txn_id": 12, "transfer_ref": 20}
problems = []
for col, n in MAX_LEN.items():
    too_long = tx[col].dropna().astype(str).str.len() > n
    if too_long.any():
        problems.append(f"{col}: {too_long.sum()} values longer than {n}")
if tx["txn_id"].duplicated().any():
    problems.append("duplicate txn_id")
if not tx["account_name"].isin(accounts["account_name"]).all():
    problems.append("unknown account_name")
if not tx["category_name"].isin(categories["category_name"]).all():
    problems.append("unknown category_name")
if not budgets["category"].isin(categories.loc[categories.is_budgetable == "Y", "category_name"]).all():
    problems.append("budget for a non-budgetable category")
if (tx["amount"] <= 0).any():
    problems.append("non-positive amount")
if problems:
    raise SystemExit("Export stopped:\n  " + "\n  ".join(problems))

# ---- staging files ------------------------------------------------------------------------
stg_tx = tx.rename(columns={"txn_date": "txn_datetime"})[
    ["txn_id", "txn_datetime", "account_name", "txn_type", "dr_cr", "amount", "category_name",
     "category_source", "merchant", "description", "payment_method", "original_txn_id",
     "transfer_ref", "sign_corrected"]]
stg_tx.to_csv(OUT / "stg_transaction.csv", index=False, float_format="%.2f")

stg_bud = pd.DataFrame({"budget_month": budgets["budget_month"] + "-01",        # 2025-03 -> 2025-03-01
                        "category_name": budgets["category"],
                        "budget_amount": budgets["budget_amount"]})
stg_bud.to_csv(OUT / "stg_budget.csv", index=False, float_format="%.2f")
accounts.to_csv(OUT / "stg_account.csv", index=False, float_format="%.2f")
categories.to_csv(OUT / "stg_category.csv", index=False)

# ---- Python's own totals (compared with Oracle by tests/test_pipeline.py) -------------------
spend = tx[tx.txn_type.isin(["EXPENSE", "REFUND"])].assign(
    net=lambda d: np.where(d.txn_type == "EXPENSE", d.amount, -d.amount))
s = lambda t: tx[tx.txn_type == t].groupby("txn_month").amount.sum()
monthly = pd.DataFrame({"txn_count": tx.groupby("txn_month").size(), "total_income": s("INCOME"),
                        "total_expense": s("EXPENSE"), "total_refunds": s("REFUND")}).fillna(0)
monthly["net_expense"] = monthly.total_expense - monthly.total_refunds
monthly["net_savings"] = monthly.total_income - monthly.net_expense
monthly.round(2).reset_index(names="month").to_csv(OUT / "python_monthly_totals.csv", index=False)
spend.groupby(["txn_month", "category_name"]).net.sum().round(2).rename("net_spend") \
     .reset_index().to_csv(OUT / "python_category_month_spend.csv", index=False)

for f in sorted(OUT.glob("*.csv")):
    print(f"   {f.name:34s} {sum(1 for _ in open(f, encoding='utf-8')) - 1:5d} rows")

# ---- STEP 2: build the database with SQLcl ---------------------------------------------------
SCRIPTS = ["sql/schema.sql", "sql/load.sql", "sql/views.sql", "plsql/01_pkg_budget.sql",
           "plsql/02_trg_fact_transaction.sql", "plsql/03_run_budget_check.sql"]
print("\nSTEP 2  build the Oracle database")
for script in SCRIPTS:
    log_file = LOGS / (Path(script).stem + ".log")
    run = subprocess.run(["./run_sql.sh", script], cwd=ROOT, capture_output=True, text=True)
    log_file.write_text(re.sub(r"\x1b\[[0-9;]*m", "", run.stdout + run.stderr), encoding="utf-8")
    status = "OK" if run.returncode == 0 else f"FAILED (exit {run.returncode})"
    print(f"   {script:38s} {status:8s} log: reports/logs/{log_file.name}")
    if run.returncode != 0:
        sys.exit(f"Stopped: {script} failed - read {log_file}")

# ---- STEP 3: run every query in sql/queries.sql and save the results -----------------------
def split_queries(sql_text: str):
    """Yield (id, title, sql) for each block that starts with 'PROMPT ===== Qn. title [...] ====='."""
    pattern = re.compile(r"^PROMPT ===== (Q\d+)\. (.+?)\s+\[.*?\] =====\s*$", re.MULTILINE)
    marks = list(pattern.finditer(sql_text))
    for i, m in enumerate(marks):
        block = sql_text[m.end(): marks[i + 1].start() if i + 1 < len(marks) else len(sql_text)]
        lines = [ln for ln in block.splitlines() if not re.match(r"^\s*(PROMPT|SET )", ln, re.IGNORECASE)]
        yield m.group(1), m.group(2), "\n".join(lines).strip().rstrip(";").strip()

print("\nSTEP 3  run sql/queries.sql and save each result to reports/sql_results/")
dsn = f"{os.getenv('ORACLE_HOST')}:{os.getenv('ORACLE_PORT')}/{os.getenv('ORACLE_SERVICE')}"
summary = []
with oracledb.connect(user=os.getenv("ORACLE_USER"), password=os.getenv("ORACLE_PASSWORD"), dsn=dsn) as conn:
    for qid, title, sql in split_queries((ROOT / "sql/queries.sql").read_text(encoding="utf-8")):
        with conn.cursor() as cur:
            cur.execute(sql)
            cols = [c[0].lower() for c in cur.description]
            result = pd.DataFrame(cur.fetchall(), columns=cols)
        slug = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:50]
        out = RESULTS / f"{qid.replace('Q', 'Q0') if len(qid) == 2 else qid}_{slug}.csv"
        result.to_csv(out, index=False)
        summary.append((qid, title, len(result), out.name))
        print(f"   {qid:4s} {len(result):4d} rows  {out.name}")
pd.DataFrame(summary, columns=["query_id", "question", "rows", "file"]).to_csv(RESULTS / "_index.csv", index=False)

print(f"\nDone: {len(summary)} queries saved. Year totals (Python) -> income Rs {monthly.total_income.sum():,.2f}"
      f" | net expense Rs {monthly.net_expense.sum():,.2f} | net savings Rs {monthly.net_savings.sum():,.2f}")
print("Next: python tests/test_pipeline.py  (checks Python totals = SQL totals)")

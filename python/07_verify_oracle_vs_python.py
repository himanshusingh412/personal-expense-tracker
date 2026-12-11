"""
07_verify_oracle_vs_python.py
Phase 5 - Proves that Oracle gives exactly the same numbers as Python and the bank.

Compares, month by month and to the paisa:
  1. Oracle V_MONTHLY_SUMMARY        vs  Python  data/oracle_load/python_monthly_totals.csv
  2. Oracle V_MONTHLY_SUMMARY        vs  Bank    data/reference/bank_control_totals.csv
  3. Oracle V_CATEGORY_MONTHLY_SPEND vs  Python  data/oracle_load/python_category_month_spend.csv

Output: docs/reports/reconciliation_python_vs_oracle.md (and a PASS/FAIL summary on screen)
Run from the project root:   python python/07_verify_oracle_vs_python.py
"""
import os
from pathlib import Path

import oracledb
import pandas as pd
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
METRICS = ["txn_count", "total_income", "total_expense", "total_refunds", "net_expense", "net_savings"]
TOL = 0.005                                     # half a paisa: anything bigger is a real difference

def oracle_df(sql: str) -> pd.DataFrame:
    dsn = f"{os.getenv('ORACLE_HOST')}:{os.getenv('ORACLE_PORT')}/{os.getenv('ORACLE_SERVICE')}"
    with oracledb.connect(user=os.getenv("ORACLE_USER"), password=os.getenv("ORACLE_PASSWORD"), dsn=dsn) as conn:
        with conn.cursor() as cur:                     # plain cursor: no pandas/SQLAlchemy warning
            cur.execute(sql)
            cols = [c[0].lower() for c in cur.description]
            return pd.DataFrame(cur.fetchall(), columns=cols)

def compare(left: pd.DataFrame, right: pd.DataFrame, keys: list, metrics: list, l_name: str, r_name: str):
    """Outer-join two tables on keys and flag every metric that differs."""
    m = left.merge(right, on=keys, how="outer", suffixes=(f"_{l_name}", f"_{r_name}"), indicator=True)
    status = (m["_merge"] == "both")
    for mt in metrics:
        diff = (m[f"{mt}_{l_name}"].astype(float) - m[f"{mt}_{r_name}"].astype(float)).abs()
        m[f"{mt}_diff"] = diff.round(2)
        status &= diff.fillna(1) < TOL
    m["status"] = status.map({True: "PASS", False: "FAIL"})
    return m

# 1 + 2: monthly totals
ora_month = oracle_df(f"SELECT year_month AS month, {', '.join(METRICS)} FROM v_monthly_summary ORDER BY 1")
py_month = pd.read_csv(ROOT / "data/oracle_load/python_monthly_totals.csv")
bank = pd.read_csv(ROOT / "data/reference/bank_control_totals.csv")
r1 = compare(ora_month, py_month, ["month"], METRICS, "oracle", "python")
r2 = compare(ora_month, bank, ["month"], METRICS, "oracle", "bank")

# 3: category x month net spend
ora_cat = oracle_df("SELECT year_month AS txn_month, category_name, net_spend FROM v_category_monthly_spend")
py_cat = pd.read_csv(ROOT / "data/oracle_load/python_category_month_spend.csv")
r3 = compare(ora_cat, py_cat, ["txn_month", "category_name"], ["net_spend"], "oracle", "python")

results = [("Oracle vs Python - monthly totals", r1), ("Oracle vs bank control totals - monthly", r2),
           ("Oracle vs Python - category x month net spend", r3)]

lines = ["# Reconciliation Report - Python vs Oracle (Phase 5)", "",
         f"Tolerance: {TOL} INR. Metrics: {', '.join(METRICS)}.", "", "## Summary", "",
         "| Comparison | Rows compared | PASS | FAIL |", "|---|---:|---:|---:|"]
for name, r in results:
    lines.append(f"| {name} | {len(r)} | {(r.status == 'PASS').sum()} | {(r.status == 'FAIL').sum()} |")
lines += ["", "## Monthly detail (Oracle values)", "",
          "| Month | Txns | Income | Expense | Refunds | Net expense | Net savings | vs Python | vs Bank |",
          "|---|---:|---:|---:|---:|---:|---:|---|---|"]
for (_, a), (_, b) in zip(r1.iterrows(), r2.iterrows()):
    lines.append(f"| {a.month} | {int(a.txn_count_oracle)} | {a.total_income_oracle:,.2f} | {a.total_expense_oracle:,.2f} | "
                 f"{a.total_refunds_oracle:,.2f} | {a.net_expense_oracle:,.2f} | {a.net_savings_oracle:,.2f} | "
                 f"{a.status} | {b.status} |")
fails = r3[r3.status == "FAIL"]
lines += ["", "## Category x month", "",
          f"{len(r3)} category-month combinations compared; {len(fails)} differences."]
if len(fails):
    lines += ["", fails[["txn_month", "category_name", "net_spend_oracle", "net_spend_python"]].to_markdown(index=False)]
(ROOT / "docs/reports/reconciliation_python_vs_oracle.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

for name, r in results:
    print(f"{name:50s} {len(r):4d} rows   PASS {(r.status == 'PASS').sum():4d}   FAIL {(r.status == 'FAIL').sum()}")
ok = all((r.status == "PASS").all() for _, r in results)
print("\nOVERALL:", "ORACLE MATCHES PYTHON AND THE BANK" if ok else "DIFFERENCES FOUND - see report")
raise SystemExit(0 if ok else 1)

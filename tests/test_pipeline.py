"""
test_pipeline.py
Step P15 (Tests) - end-to-end tests of the whole pipeline. Prints PASS/FAIL for every test
and saves reports/test_results.csv (+ reports/reconciliation_python_vs_oracle.md).

Test groups
  DATA     raw = clean + rejected, no duplicate keys, no missing required fields, valid ranges
  EDGE     refunds, uncategorised expenses, month-end boundary dates, transfers
  RECON    Python totals = bank control totals = Oracle SQL totals (every month, every category)
  ORACLE   every fact row has a matching dimension row, constraints reject bad data
  PLSQL    budget alerts = SQL view; the 19 PL/SQL budget scenarios (plsql/04_test_budget_scenarios.sql)

Run from the project root, after src/01 ... src/03 (Oracle must be running):
    python tests/test_pipeline.py
"""
import json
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
load_dotenv(ROOT / ".env")
TOL = 0.005                                         # half a paisa
results = []

def record(test_id, group, name, passed, detail=""):
    results.append(dict(test_id=test_id, group=group, test_name=name,
                        result="PASS" if passed else "FAIL", detail=str(detail)))
    print(f"{'PASS' if passed else 'FAIL'}  {test_id:6s} {group:6s} {name}" + (f"  -> {detail}" if not passed and detail else ""))

def q(sql, params=None):
    with conn.cursor() as cur:
        cur.execute(sql, params or {})
        cols = [c[0].lower() for c in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)

# ------------------------------------------------------------------ load the files
raw = pd.read_csv(ROOT / "data/raw/raw_transactions.csv", dtype=str)
clean = pd.read_csv(ROOT / "data/clean/transactions_categorised.csv", parse_dates=["txn_date"])
rejected = pd.read_csv(ROOT / "data/clean/rejected_records.csv")
budgets = pd.read_csv(ROOT / "data/clean/budgets_clean.csv")
bank = pd.read_csv(ROOT / "data/reference/bank_control_totals.csv")
kpis = json.loads((ROOT / "reports/kpis.json").read_text())
clean["net"] = np.select([clean.txn_type == "EXPENSE", clean.txn_type == "REFUND"], [clean.amount, -clean.amount], 0)

# ------------------------------------------------------------------ DATA
record("T01", "DATA", "raw rows = clean rows + rejected rows (nothing silently dropped)",
       len(raw) == len(clean) + len(rejected), f"{len(raw)} vs {len(clean)} + {len(rejected)}")
record("T02", "DATA", "no duplicate txn_id in clean data", not clean.txn_id.duplicated().any(),
       clean.txn_id[clean.txn_id.duplicated()].tolist()[:5])
record("T03", "DATA", "no duplicate (budget_month, category) in budgets",
       not budgets.duplicated(["budget_month", "category"]).any())
required = ["txn_id", "txn_date", "txn_month", "account_name", "txn_type", "dr_cr", "amount",
            "category_name", "merchant", "payment_method"]
missing = clean[required].isna().sum()
record("T04", "DATA", "no missing values in required fields", missing.sum() == 0, missing[missing > 0].to_dict())
record("T05", "DATA", "every amount is > 0", (clean.amount > 0).all(), clean.amount.min())
record("T06", "DATA", "every date is inside 2025",
       clean.txn_date.between("2025-01-01", "2025-12-31 23:59:59").all())
record("T07", "DATA", "txn_type valid and dr_cr matches it",
       clean.txn_type.isin(["INCOME", "EXPENSE", "REFUND", "TRANSFER"]).all()
       and not ((clean.txn_type == "EXPENSE") & (clean.dr_cr != "DR")).any()
       and not (clean.txn_type.isin(["INCOME", "REFUND"]) & (clean.dr_cr != "CR")).any())
record("T08", "DATA", "budgets: 144 rows, all amounts > 0", len(budgets) == 144 and (budgets.budget_amount > 0).all(),
       len(budgets))

# ------------------------------------------------------------------ EDGE CASES
tr = clean[clean.txn_type == "TRANSFER"].groupby("transfer_ref").agg(
    n=("txn_id", "size"), dr=("dr_cr", lambda s: (s == "DR").sum()), amts=("amount", "nunique"))
record("T09", "EDGE", "every transfer = 1 DR + 1 CR of the same amount",
       ((tr.n == 2) & (tr.dr == 1) & (tr.amts == 1)).all(), f"{len(tr)} transfers")
ref = clean[clean.txn_type == "REFUND"].merge(clean[["txn_id", "txn_type", "category_name", "amount", "txn_date"]],
                                              left_on="original_txn_id", right_on="txn_id", suffixes=("", "_o"))
refunded = clean[clean.txn_type == "REFUND"].groupby("original_txn_id").amount.sum()
over = refunded[refunded > clean.set_index("txn_id").amount.reindex(refunded.index) + TOL]
record("T10", "EDGE", "linked refunds: original is an EXPENSE of the same category, dated earlier, not over-refunded",
       (ref.txn_type_o == "EXPENSE").all() and (ref.category_name == ref.category_name_o).all()
       and (ref.txn_date >= ref.txn_date_o).all() and over.empty, f"{len(ref)} linked refunds")
orphans = clean[(clean.txn_type == "REFUND") & clean.original_txn_id.isna()]
record("T11", "EDGE", "orphan refunds are kept and categorised (not dropped)",
       len(orphans) >= 1 and orphans.category_name.notna().all(), f"{len(orphans)} orphan(s)")
uncat = clean[clean.category_name == "Uncategorised"]
record("T12", "EDGE", "uncategorised expenses are kept and included in total spend",
       len(uncat) > 0 and abs(clean.groupby("category_name").net.sum().sum() - clean.net.sum()) < TOL,
       f"{len(uncat)} rows, Rs {uncat.net.sum():,.2f}")
boundary = clean[((clean.txn_date + pd.Timedelta(days=1)).dt.day == 1) & (clean.txn_date.dt.hour == 23)
                 | ((clean.txn_date.dt.day == 1) & (clean.txn_date.dt.hour == 0))]
record("T13", "EDGE", "month-end boundary rows exist and Python puts each in its calendar month",
       len(boundary) > 0 and (boundary.txn_month == boundary.txn_date.dt.strftime("%Y-%m")).all(),
       f"{len(boundary)} rows at 23:xx on a last day or 00:xx on a 1st")

# ------------------------------------------------------------------ RECON: Python vs bank
METRICS = ["txn_count", "total_income", "total_expense", "total_refunds", "net_expense", "net_savings"]
py = pd.DataFrame({"txn_count": clean.groupby("txn_month").size(),
                   "total_income": clean[clean.txn_type == "INCOME"].groupby("txn_month").amount.sum(),
                   "total_expense": clean[clean.txn_type == "EXPENSE"].groupby("txn_month").amount.sum(),
                   "total_refunds": clean[clean.txn_type == "REFUND"].groupby("txn_month").amount.sum()}).fillna(0)
py["net_expense"] = py.total_expense - py.total_refunds
py["net_savings"] = py.total_income - py.net_expense
py = py.round(2).reset_index(names="month")

def compare(a, b, keys, metrics):
    m = a.merge(b, on=keys, how="outer", suffixes=("_a", "_b"), indicator=True)
    ok = m["_merge"] == "both"
    for c in metrics:
        ok &= (m[f"{c}_a"].astype(float) - m[f"{c}_b"].astype(float)).abs().fillna(1) < TOL
    return m.assign(ok=ok)

r = compare(py, bank, ["month"], METRICS)
record("T14", "RECON", "Python monthly totals = bank control totals (12 months x 6 metrics)",
       r.ok.all() and len(r) == 12, r.loc[~r.ok, "month"].tolist())

# ------------------------------------------------------------------ ORACLE
dsn = f"{os.getenv('ORACLE_HOST')}:{os.getenv('ORACLE_PORT')}/{os.getenv('ORACLE_SERVICE')}"
conn = oracledb.connect(user=os.getenv("ORACLE_USER"), password=os.getenv("ORACLE_PASSWORD"), dsn=dsn)

counts = q("SELECT COUNT(*) AS n, COUNT(DISTINCT txn_id) AS d FROM fact_transaction").iloc[0]
record("T15", "ORACLE", "fact rows = clean rows and no duplicate keys in Oracle",
       counts.n == len(clean) and counts.n == counts.d, f"Oracle {counts.n}, clean {len(clean)}")
orphans_sql = q("""
    SELECT (SELECT COUNT(*) FROM fact_transaction f WHERE NOT EXISTS (SELECT 1 FROM dim_date d WHERE d.date_key = f.date_key)) AS no_date,
           (SELECT COUNT(*) FROM fact_transaction f WHERE NOT EXISTS (SELECT 1 FROM dim_account a WHERE a.account_id = f.account_id)) AS no_account,
           (SELECT COUNT(*) FROM fact_transaction f WHERE NOT EXISTS (SELECT 1 FROM dim_category c WHERE c.category_id = f.category_id)) AS no_category,
           (SELECT COUNT(*) FROM fact_transaction f WHERE NOT EXISTS (SELECT 1 FROM dim_payment_method p WHERE p.payment_method_id = f.payment_method_id)) AS no_payment,
           (SELECT COUNT(*) FROM budget b WHERE NOT EXISTS (SELECT 1 FROM dim_category c WHERE c.category_id = b.category_id)) AS budget_no_category
    FROM dual""").iloc[0]
record("T16", "ORACLE", "every fact row (and budget row) has a matching dimension row",
       int(orphans_sql.sum()) == 0, orphans_sql.to_dict())

ora = q(f"SELECT year_month AS month, {', '.join(METRICS)} FROM v_monthly_summary ORDER BY 1")
r_py = compare(py, ora, ["month"], METRICS)
record("T17", "RECON", "Python monthly totals = Oracle SQL totals (12 months x 6 metrics)",
       r_py.ok.all() and len(r_py) == 12, r_py.loc[~r_py.ok, "month"].tolist())
r_bank = compare(ora, bank, ["month"], METRICS)
record("T18", "RECON", "Oracle SQL totals = bank control totals", r_bank.ok.all() and len(r_bank) == 12)
py_cat = clean[clean.txn_type.isin(["EXPENSE", "REFUND"])].groupby(["txn_month", "category_name"]).net.sum() \
              .round(2).rename("net_spend").reset_index()
ora_cat = q("SELECT year_month AS txn_month, category_name, net_spend FROM v_category_monthly_spend")
r_cat = compare(py_cat, ora_cat, ["txn_month", "category_name"], ["net_spend"])
record("T19", "RECON", "Python = Oracle net spend for every category x month", r_cat.ok.all(),
       f"{r_cat.ok.sum()}/{len(r_cat)} match")
ora_tot = q("SELECT SUM(total_income) AS inc, SUM(net_expense) AS exp FROM v_monthly_summary").iloc[0]
record("T20", "RECON", "Oracle year totals = reports/kpis.json",
       abs(float(ora_tot.inc) - kpis["total_income"]) < TOL and abs(float(ora_tot.exp) - kpis["net_expense"]) < TOL,
       f"Oracle {ora_tot.inc}/{ora_tot.exp}")

ora_month = q("""SELECT f.txn_id, d.year_month FROM fact_transaction f JOIN dim_date d ON d.date_key = f.date_key""")
chk = boundary.merge(ora_month, on="txn_id")
record("T21", "EDGE", "month-end boundary rows land in the same month in Oracle as in Python",
       len(chk) == len(boundary) and (chk.txn_month == chk.year_month).all(), f"{len(chk)} rows checked")
between = q("""SELECT COUNT(*) AS n FROM fact_transaction f, (SELECT DISTINCT month_start_date m FROM dim_date) x
               WHERE f.txn_datetime BETWEEN x.m AND LAST_DAY(x.m)""").n.iloc[0]
record("T22", "EDGE", "half-open month filter keeps rows that 'BETWEEN 1st AND LAST_DAY' would lose",
       between < len(clean), f"BETWEEN finds {between} of {len(clean)} rows (loses {len(clean) - between})")

for label, sql, code in [
        ("negative amount", "INSERT INTO fact_transaction (txn_id, txn_datetime, date_key, account_id, category_id, payment_method_id, txn_type, dr_cr, amount, category_source) "
                            "SELECT 'TBAD1', DATE '2025-05-05', 20250505, MIN(account_id), MIN(category_id), MIN(payment_method_id), 'EXPENSE', 'DR', -5, 'MANUAL' "
                            "FROM dim_account, dim_category, dim_payment_method", 2290),
        ("expense marked as money in (CR)", "INSERT INTO fact_transaction (txn_id, txn_datetime, date_key, account_id, category_id, payment_method_id, txn_type, dr_cr, amount, category_source) "
                            "SELECT 'TBAD2', DATE '2025-05-05', 20250505, MIN(account_id), MIN(category_id), MIN(payment_method_id), 'EXPENSE', 'CR', 5, 'MANUAL' "
                            "FROM dim_account, dim_category, dim_payment_method", 2290),
        ("unknown category (foreign key)", "INSERT INTO fact_transaction (txn_id, txn_datetime, date_key, account_id, category_id, payment_method_id, txn_type, dr_cr, amount, category_source) "
                            "SELECT 'TBAD3', DATE '2025-05-05', 20250505, MIN(account_id), -99, MIN(payment_method_id), 'EXPENSE', 'DR', 5, 'MANUAL' "
                            "FROM dim_account, dim_payment_method", 2291)]:
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
        conn.rollback()
        record(f"T23{label[0]}", "ORACLE", f"constraint rejects {label}", False, "insert was accepted")
    except oracledb.DatabaseError as e:
        conn.rollback()
        err = e.args[0]
        record(f"T23{label[0]}", "ORACLE", f"constraint rejects {label} (ORA-{err.code:05d})", err.code == code, err.message)

# ------------------------------------------------------------------ PLSQL
mism = q("""SELECT COUNT(*) AS n FROM v_budget_vs_actual v LEFT JOIN budget_alert a ON a.budget_id = v.budget_id
            WHERE v.budget_status <> NVL(a.alert_level, 'OK')""").n.iloc[0]
record("T24", "PLSQL", "PL/SQL budget alerts = SQL view status for all 144 budgets", mism == 0, f"{mism} mismatches")
alerts = q("SELECT alert_level, COUNT(*) AS n FROM budget_alert GROUP BY alert_level").set_index("alert_level").n
record("T25", "PLSQL", "breaches flagged by PL/SQL = breaches found by Python",
       int(alerts.get("BREACH", 0)) == kpis["budgets_breached"] and int(alerts.get("WARNING", 0)) == kpis["budgets_warning"],
       f"PL/SQL {alerts.to_dict()} vs Python {kpis['budgets_breached']} breach / {kpis['budgets_warning']} warning")
conn.close()

run = subprocess.run(["./run_sql.sh", "plsql/04_test_budget_scenarios.sql"], cwd=ROOT, capture_output=True, text=True)
lines = re.sub(r"\x1b\[[0-9;]*m", "", run.stdout).splitlines()
scen = [ln for ln in lines if ln.startswith(("PASS  ", "FAIL  "))]
for ln in scen:
    m = re.match(r"(PASS|FAIL)\s+(T\d+[a-z]?)\s+(.*)", ln)
    record(f"P{m.group(2)[1:]}", "PLSQL", "scenario: " + m.group(3).split("  -> ")[0], m.group(1) == "PASS",
           m.group(3).split("  -> ")[1] if "  -> " in m.group(3) else "")
record("T26", "PLSQL", "scenario tests ran and left no test rows behind",
       len(scen) >= 19 and any("0 test rows left" in ln for ln in lines), f"{len(scen)} scenarios")

# ------------------------------------------------------------------ save
out = pd.DataFrame(results)
(ROOT / "reports").mkdir(exist_ok=True)
out.to_csv(ROOT / "reports/test_results.csv", index=False)

recon_md = ["# Reconciliation - Python vs Oracle vs bank", "",
            "| Month | Txns | Income | Expense | Refunds | Net expense | Net savings | Python=Oracle | Oracle=Bank |",
            "|---|---:|---:|---:|---:|---:|---:|---|---|"]
for (_, a), ok1, ok2 in zip(r_py.iterrows(), r_py.ok, r_bank.ok):
    recon_md.append(f"| {a.month} | {int(a.txn_count_b)} | {float(a.total_income_b):,.2f} | {float(a.total_expense_b):,.2f} | "
                    f"{float(a.total_refunds_b):,.2f} | {float(a.net_expense_b):,.2f} | {float(a.net_savings_b):,.2f} | "
                    f"{'PASS' if ok1 else 'FAIL'} | {'PASS' if ok2 else 'FAIL'} |")
recon_md += ["", f"Category x month comparisons: {r_cat.ok.sum()} of {len(r_cat)} match (tolerance Rs {TOL})."]
(ROOT / "reports/reconciliation_python_vs_oracle.md").write_text("\n".join(recon_md) + "\n", encoding="utf-8")

passed, failed = (out.result == "PASS").sum(), (out.result == "FAIL").sum()
print(f"\nRESULT: {passed} passed, {failed} failed  ->  reports/test_results.csv")
sys.exit(0 if failed == 0 else 1)

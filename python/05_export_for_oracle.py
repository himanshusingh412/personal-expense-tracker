"""
05_export_for_oracle.py
Phase 4 - Exports the cleaned, categorised data as load-ready CSV files for Oracle.

Design: Python hands Oracle FLAT staging files with readable names (account_name,
category_name...). In Phase 5, SQL loads them into STG_* tables and then fills the
star-schema tables (DIM_* and FACT_TRANSACTION) with joins - so ID lookups and
constraints are enforced by the database, not by Python.

Outputs (data/oracle_load/)
  stg_transaction.csv   one row per transaction
  stg_budget.csv        one row per category per month (budget_month = 1st day of month)
  stg_account.csv       account master
  stg_category.csv      category master (type + budgetable flag)
  python_monthly_totals.csv        Python's monthly totals   -> compared with Oracle & Power BI
  python_category_month_spend.csv  Python's net spend per category per month

Run from the project root:   python python/05_export_for_oracle.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CLEAN, REF, OUT = ROOT / "data/clean", ROOT / "data/reference", ROOT / "data/oracle_load"
OUT.mkdir(parents=True, exist_ok=True)

tx = pd.read_csv(CLEAN / "transactions_categorised.csv")
budgets = pd.read_csv(CLEAN / "budgets_clean.csv")
accounts = pd.read_csv(CLEAN / "accounts_clean.csv")
categories = pd.read_csv(REF / "categories.csv")

# ---- pre-load checks: catch problems here instead of as Oracle load errors -------------------
# Maximum lengths must match the VARCHAR2 sizes used in sql/01_ddl.sql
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

# ---- Python's own totals (the "Python" column of the 3-way reconciliation in Phase 8) ------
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
    print(f"{f.name:34s} {sum(1 for _ in open(f, encoding='utf-8')) - 1:5d} rows")
print("\nPre-load checks: all passed")
print(f"Year totals -> income Rs {monthly.total_income.sum():,.2f} | net expense Rs {monthly.net_expense.sum():,.2f}"
      f" | net savings Rs {monthly.net_savings.sum():,.2f}")

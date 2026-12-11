"""
02_clean_data.py
Phase 3 - Cleans data/raw/raw_transactions.csv and proves the result is correct.

Cleaning rules (each one is logged and counted for the data-quality report)
  R1  Trim spaces; empty strings become missing values
  R2  Remove exact duplicate rows
  R3  Standardise txn_type / dr_cr / payment_method spelling (UPPER, canonical names)
  R4  Parse dates in two allowed formats; reject impossible dates
  R5  Reject rows outside the analysis period (calendar year 2025)
  R6  Parse amounts ("1,250.00" -> 1250.00); reject missing or zero amounts
  R7  Negative amounts are sign errors -> store absolute value (direction comes from txn_type)
  R8  Reject test entries
  R9  Missing payment method -> "Unknown" (the money still moved, so the row is kept)
  R10 Merchant names: trim + one consistent spelling per merchant
  Then integrity checks: refunds -> original purchase, transfers -> balanced pairs, accounts exist.

Categories are NOT assigned here - that is the categorisation step (03_categorise.py, Phase 4).

Outputs
  data/clean/transactions_clean.csv   data/clean/budgets_clean.csv   data/clean/accounts_clean.csv
  data/clean/rejected_records.csv     docs/reports/data_quality_report.md
  docs/reports/reconciliation_phase3.csv   outputs/logs/clean_data.log

Run from the project root:   python python/02_clean_data.py
"""
import logging
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW, CLEAN, REF = ROOT / "data/raw", ROOT / "data/clean", ROOT / "data/reference"
REPORTS, LOGS = ROOT / "docs/reports", ROOT / "outputs/logs"
for folder in (CLEAN, REPORTS, LOGS):
    folder.mkdir(parents=True, exist_ok=True)

PERIOD_START, PERIOD_END = pd.Timestamp("2025-01-01"), pd.Timestamp("2026-01-01")   # [start, end)
VALID_TYPES = {"INCOME", "EXPENSE", "REFUND", "TRANSFER"}
EXPECTED_DR_CR = {"INCOME": {"CR"}, "EXPENSE": {"DR"}, "REFUND": {"CR"}, "TRANSFER": {"DR", "CR"}}
PAYMENT_METHODS = {"upi": "UPI", "debit card": "Debit Card", "credit card": "Credit Card",
                   "net banking": "Net Banking", "cash": "Cash", "wallet": "Wallet"}

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s",
                    handlers=[logging.FileHandler(LOGS / "clean_data.log", mode="w"), logging.StreamHandler()])
log = logging.getLogger("clean")

fixes = {}          # rule -> number of rows changed
rejected = []       # list of DataFrames of rejected rows (with a reason column)

def reject(df, mask, reason):
    """Move rows matching mask into the rejected list and return the remaining rows."""
    bad = df[mask].copy()
    bad["reject_reason"] = reason
    rejected.append(bad)
    if len(bad):
        log.info("Rejected %-16s : %d rows", reason, len(bad))
    return df[~mask].copy()

# ------------------------------------------------------------------ load
# dtype=str: read everything as text first, so nothing is silently converted or lost
df = pd.read_csv(RAW / "raw_transactions.csv", dtype=str, keep_default_na=False)
rows_in = len(df)
log.info("Loaded %d raw rows", rows_in)

# R1 trim spaces, blank -> missing
before = df.copy()
df = df.apply(lambda col: col.str.strip()).replace("", np.nan)
fixes["R1 trimmed whitespace"] = int(((before.fillna("") != df.fillna("")) & before.ne("")).any(axis=1).sum())

# R2 exact duplicates (every column identical) - keep the first copy
dup_mask = df.duplicated(keep="first")
df = reject(df, dup_mask, "DUPLICATE_ROW")
# a txn_id that still appears twice would mean two DIFFERENT rows share an id -> must not happen
assert not df["txn_id"].duplicated().any(), "Conflicting rows share a txn_id - investigate!"

# R3 standardise codes
fixes["R3 txn_type re-cased"] = int((df["txn_type"] != df["txn_type"].str.upper()).sum())
df["txn_type"] = df["txn_type"].str.upper()
df["dr_cr"] = df["dr_cr"].str.upper()
pm_lower = df["payment_method"].str.lower()
fixes["R3 payment_method re-cased"] = int((df["payment_method"].notna()
                                          & (df["payment_method"] != pm_lower.map(PAYMENT_METHODS))).sum())
df["payment_method"] = pm_lower.map(PAYMENT_METHODS).where(pm_lower.notna())
df = reject(df, ~df["txn_type"].isin(VALID_TYPES), "INVALID_TXN_TYPE")

# R4 dates: try the standard format first, then the Indian DD/MM/YYYY format
iso = pd.to_datetime(df["txn_date"], format="%Y-%m-%d %H:%M:%S", errors="coerce")
indian = pd.to_datetime(df["txn_date"], format="%d/%m/%Y %H:%M:%S", errors="coerce")
fixes["R4 Indian date format converted"] = int((iso.isna() & indian.notna()).sum())
df["txn_datetime"] = iso.fillna(indian)
df = reject(df, df["txn_datetime"].isna(), "INVALID_DATE")

# R5 analysis period. NOTE: >= start AND < end (never BETWEEN ... '2025-12-31', which would
# lose everything after 00:00:00 on 31 Dec)
in_period = (df["txn_datetime"] >= PERIOD_START) & (df["txn_datetime"] < PERIOD_END)
df = reject(df, ~in_period, "OUT_OF_PERIOD")

# R6 amounts
df["amount_num"] = pd.to_numeric(df["amount"].str.replace(",", "", regex=False)
                                             .str.replace("₹", "", regex=False), errors="coerce")
fixes["R6 thousands separator removed"] = int(df["amount"].str.contains(",", na=False).sum())
df = reject(df, df["amount_num"].isna(), "MISSING_AMOUNT")
df = reject(df, df["amount_num"] == 0, "ZERO_AMOUNT")

# R7 sign errors
neg = df["amount_num"] < 0
fixes["R7 negative amount made positive"] = int(neg.sum())
df["sign_corrected"] = np.where(neg, "Y", "N")
df["amount_num"] = df["amount_num"].abs().round(2)

# R8 test entries (word "test" in merchant or description)
is_test = (df["merchant"].str.contains(r"\btest\b", case=False, na=False)
           | df["description"].str.contains(r"\btest\b", case=False, na=False))
df = reject(df, is_test, "TEST_ENTRY")

# R9 missing payment method
fixes["R9 missing payment_method -> Unknown"] = int(df["payment_method"].isna().sum())
df["payment_method"] = df["payment_method"].fillna("Unknown")

# R10 merchant spelling: for each lower-case name use the most common original spelling
key = df["merchant"].str.lower()
canonical = df.groupby(key)["merchant"].agg(lambda s: s.value_counts().index[0])
new_merchant = key.map(canonical)
fixes["R10 merchant spelling standardised"] = int((new_merchant != df["merchant"]).sum())
df["merchant"] = new_merchant

# ------------------------------------------------------------------ integrity checks
checks = []
def check(name, failed_rows, action):
    checks.append(dict(check=name, failed=int(len(failed_rows)), action=action))
    log.info("Check %-45s : %d", name, len(failed_rows))

bad_dir = df[[d not in EXPECTED_DR_CR[t] for t, d in zip(df["txn_type"], df["dr_cr"])]]
check("dr_cr consistent with txn_type", bad_dir, "must be 0")

accounts = pd.read_csv(RAW / "accounts.csv")
check("account exists in accounts.csv", df[~df["account"].isin(accounts["account_name"])], "must be 0")

refunds = df[df["txn_type"] == "REFUND"]
orphans = refunds[refunds["original_txn_id"].isna() | ~refunds["original_txn_id"].isin(df["txn_id"])]
check("refund linked to an original purchase", orphans, "kept; category from merchant rules (Phase 4)")
linked = refunds.merge(df[["txn_id", "amount_num", "txn_type"]], left_on="original_txn_id",
                       right_on="txn_id", suffixes=("", "_orig"))
check("refund amount <= original amount", linked[linked["amount_num"] > linked["amount_num_orig"] + 0.005], "must be 0")
check("refund points to an EXPENSE", linked[linked["txn_type_orig"] != "EXPENSE"], "must be 0")

tr = df[df["txn_type"] == "TRANSFER"].groupby("transfer_ref").agg(
    rows=("txn_id", "size"), dr=("dr_cr", lambda s: (s == "DR").sum()),
    amounts=("amount_num", lambda s: s.round(2).nunique()))
check("transfer = exactly 1 DR + 1 CR, same amount", tr[(tr.rows != 2) | (tr.dr != 1) | (tr.amounts != 1)], "must be 0")
check("non-transfer row carrying a transfer_ref", df[(df.txn_type != "TRANSFER") & df.transfer_ref.notna()], "must be 0")

# ------------------------------------------------------------------ final clean table
clean = (df.assign(amount=df["amount_num"], txn_date=df["txn_datetime"].dt.strftime("%Y-%m-%d %H:%M:%S"),
                   txn_month=df["txn_datetime"].dt.strftime("%Y-%m"))
           .rename(columns={"account": "account_name", "category": "category_raw"})
           .sort_values(["txn_datetime", "txn_id"])
         [["txn_id", "txn_date", "txn_month", "account_name", "txn_type", "dr_cr", "amount",
           "category_raw", "merchant", "description", "payment_method", "original_txn_id",
           "transfer_ref", "sign_corrected"]])
clean.to_csv(CLEAN / "transactions_clean.csv", index=False)
rej = pd.concat(rejected, ignore_index=True)[["txn_id", "txn_date", "amount", "merchant", "reject_reason"]]
rej.to_csv(CLEAN / "rejected_records.csv", index=False)

# budgets: trim, validate, remove duplicates
bud = pd.read_csv(RAW / "budgets.csv")
bud_rows_in = len(bud)
bud["category"] = bud["category"].str.strip()
bud = bud.drop_duplicates(subset=["budget_month", "category"], keep="first")
assert (bud["budget_amount"] > 0).all(), "Budget amounts must be positive"
bud.to_csv(CLEAN / "budgets_clean.csv", index=False)
accounts.to_csv(CLEAN / "accounts_clean.csv", index=False)

# ------------------------------------------------------------------ reconciliation vs bank control totals
def month_totals(t):
    s = lambda ty: t[t.txn_type == ty].groupby("txn_month")["amount"].sum()
    out = pd.DataFrame({"txn_count": t.groupby("txn_month").size(), "total_income": s("INCOME"),
                        "total_expense": s("EXPENSE"), "total_refunds": s("REFUND"),
                        "total_transfers_out": t[(t.txn_type == "TRANSFER") & (t.dr_cr == "DR")]
                        .groupby("txn_month")["amount"].sum()}).fillna(0)
    out["net_expense"] = out.total_expense - out.total_refunds
    out["net_savings"] = out.total_income - out.net_expense
    return out.round(2)

ours = month_totals(clean)
bank = pd.read_csv(REF / "bank_control_totals.csv").set_index("month")
recon = ours.join(bank.add_suffix("_bank"))
metrics = ["txn_count", "total_income", "total_expense", "total_refunds", "net_expense", "net_savings"]
for mtr in metrics:
    recon[f"{mtr}_diff"] = (recon[mtr] - recon[f"{mtr}_bank"]).round(2)
recon["status"] = np.where((recon[[f"{m}_diff" for m in metrics]].abs() < 0.005).all(axis=1), "PASS", "FAIL")
recon.reset_index(names="month").to_csv(REPORTS / "reconciliation_phase3.csv", index=False)

# naive totals straight from the raw file (no cleaning) - shows WHY cleaning matters
naive = pd.read_csv(RAW / "raw_transactions.csv", dtype=str)
naive_amt = pd.to_numeric(naive["amount"].str.replace(",", ""), errors="coerce").fillna(0)
naive_expense = naive_amt[naive["txn_type"].str.strip().str.upper() == "EXPENSE"].sum()

# ------------------------------------------------------------------ data-quality report (markdown)
rej_counts = rej["reject_reason"].value_counts()
injected = pd.read_csv(REF / "injected_issues_log.csv")["issue_type"].value_counts()
lines = [
    "# Data-Quality Report - Phase 3", "",
    f"Source: `data/raw/raw_transactions.csv` | Period: 01-Jan-2025 to 31-Dec-2025 | Generated by `python/02_clean_data.py`", "",
    "## 1. Row counts", "", "| Stage | Rows |", "|---|---:|",
    f"| Raw rows read | {rows_in} |", f"| Rejected | {len(rej)} |", f"| **Clean rows** | **{len(clean)}** |",
    f"| Check: raw = clean + rejected | {'PASS' if rows_in == len(clean) + len(rej) else 'FAIL'} |", "",
    "## 2. Rejected records", "", "| Reason | Rows | Injected (answer key) |", "|---|---:|---:|",
    *[f"| {r} | {c} | {injected.get(r, 0)} |" for r, c in rej_counts.items()], "",
    "## 3. Corrections applied (rows kept)", "", "| Rule | Rows changed |", "|---|---:|",
    *[f"| {k} | {v} |" for k, v in fixes.items()], "",
    "## 4. Integrity checks", "", "| Check | Failures | Expected / action |", "|---|---:|---|",
    *[f"| {c['check']} | {c['failed']} | {c['action']} |" for c in checks], "",
    "## 5. Budgets", "", f"- Rows read: {bud_rows_in}; duplicates removed: {bud_rows_in - len(bud)}; rows kept: {len(bud)}",
    f"- Expected: 12 categories x 12 months = 144 -> {'PASS' if len(bud) == 144 else 'FAIL'}", "",
    "## 6. Monthly reconciliation vs bank control totals", "",
    "| Month | Txns | Income | Expense | Refunds | Net expense | Net savings | Status |",
    "|---|---:|---:|---:|---:|---:|---:|---|",
    *[f"| {m} | {int(r.txn_count)} | {r.total_income:,.2f} | {r.total_expense:,.2f} | {r.total_refunds:,.2f} | "
      f"{r.net_expense:,.2f} | {r.net_savings:,.2f} | {r.status} |" for m, r in recon.iterrows()],
    f"| **Total** | {int(recon.txn_count.sum())} | {recon.total_income.sum():,.2f} | {recon.total_expense.sum():,.2f} | "
    f"{recon.total_refunds.sum():,.2f} | {recon.net_expense.sum():,.2f} | {recon.net_savings.sum():,.2f} | "
    f"{'PASS' if (recon.status == 'PASS').all() else 'FAIL'} |", "",
    "## 7. Why cleaning matters", "",
    f"Summing the raw file without cleaning gives total expenses of Rs {naive_expense:,.2f}, "
    f"versus the true Rs {recon.total_expense.sum():,.2f} "
    f"(off by Rs {naive_expense - recon.total_expense.sum():,.2f}) because of duplicates, test rows, "
    "out-of-period rows and sign errors.", "",
    "## 8. Decisions", "",
    "- Refunds are counted in the month the refund is received (cash basis), never as income.",
    "- Transfers between own accounts are excluded from income, expense and savings.",
    "- A missing payment method does not make a transaction invalid; it is labelled `Unknown`.",
    "- Month boundaries use `>= first day` and `< first day of next month`, so 23:59:59 on the last day is included.",
]
(REPORTS / "data_quality_report.md").write_text("\n".join(lines), encoding="utf-8")

# ------------------------------------------------------------------ console summary
print("\n" + "=" * 70)
print(f"Raw rows {rows_in}  ->  clean {len(clean)}  +  rejected {len(rej)}")
print("Rejected by reason:", rej_counts.to_dict())
print("Integrity check failures:", {c['check']: c['failed'] for c in checks if c['failed']} or "none")
print("\nReconciliation vs bank control totals:")
print(recon[["txn_count", "total_income", "total_expense", "total_refunds", "net_expense", "status"]].to_string())
print(f"\nOVERALL: {'ALL 12 MONTHS MATCH' if (recon.status == 'PASS').all() else 'MISMATCH - investigate'}")

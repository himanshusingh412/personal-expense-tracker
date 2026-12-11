"""
07_build_data_dictionary.py
Step P5 (Data dictionary) - writes docs/Data_Dictionary.xlsx: one row per column of every table
(table, column, type, description, example/rule). Examples are read from the real data files,
so the dictionary always matches the data.

Sheets: Read Me | Raw CSV | Clean CSV | Oracle Schema | Data Quality Log
Run from the project root:   python src/07_build_data_dictionary.py
"""
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
raw = pd.read_csv(ROOT / "data/raw/raw_transactions.csv", dtype=str)
clean = pd.read_csv(ROOT / "data/clean/transactions_categorised.csv", dtype=str)
budgets = pd.read_csv(ROOT / "data/raw/budgets.csv", dtype=str)
accounts = pd.read_csv(ROOT / "data/raw/accounts.csv", dtype=str)
dq_log = pd.read_csv(ROOT / "reports/data_quality_log.csv")

def ex(df, col, where=None):
    """First non-empty example value of a column (optionally from filtered rows)."""
    s = (df if where is None else df[where])[col].dropna()
    return s.iloc[0] if len(s) else "(blank)"

RAW_ROWS = [
    ("raw_transactions.csv", "txn_id", "Text", "Unique transaction ID from the app export", ex(raw, "txn_id"),
     "Duplicated when a row was exported twice (20 rows) -> R2"),
    ("raw_transactions.csv", "txn_date", "Text (date-time)", "When the transaction happened",
     ex(raw, "txn_date"), "Mostly YYYY-MM-DD HH:MM:SS; some DD/MM/YYYY; some impossible or outside 2025 -> R4, R5"),
    ("raw_transactions.csv", "account", "Text", "Account the money moved in or out of", ex(raw, "account"),
     "Must exist in accounts.csv"),
    ("raw_transactions.csv", "txn_type", "Text", "INCOME, EXPENSE, REFUND or TRANSFER", ex(raw, "txn_type"),
     "Mixed case / extra spaces -> R1, R3"),
    ("raw_transactions.csv", "dr_cr", "Text", "DR = money out of the account, CR = money in", ex(raw, "dr_cr"),
     "EXPENSE = DR; INCOME and REFUND = CR; TRANSFER = one DR row + one CR row"),
    ("raw_transactions.csv", "amount", "Text (number)", "Amount in Indian Rupees", ex(raw, "amount"),
     "Commas, negative signs, blanks and zeros present -> R6, R7"),
    ("raw_transactions.csv", "category", "Text", "Category typed by hand (about half the rows)",
     ex(raw, "category"), "Many blanks; spelling variants (food, FOOD, Food and Dining); Misc/others"),
    ("raw_transactions.csv", "merchant", "Text", "Who was paid or who paid (for transfers: the other account)",
     ex(raw, "merchant"), "Mixed case and leading spaces -> R10"),
    ("raw_transactions.csv", "description", "Text", "Free-text note", ex(raw, "description"), "Used by keyword rules"),
    ("raw_transactions.csv", "payment_method", "Text", "UPI, Debit Card, Credit Card, Net Banking, Cash, Wallet",
     ex(raw, "payment_method"), "Mixed case; 10 blanks -> R3, R9"),
    ("raw_transactions.csv", "original_txn_id", "Text", "For a REFUND: the purchase being refunded",
     ex(raw, "original_txn_id"), "One refund has no link (orphan)"),
    ("raw_transactions.csv", "transfer_ref", "Text", "For a TRANSFER: shared by its DR and CR rows",
     ex(raw, "transfer_ref"), "Exactly 2 rows per reference"),
    ("budgets.csv", "budget_month", "Text (YYYY-MM)", "Month the budget applies to", ex(budgets, "budget_month"),
     "12 months of 2025"),
    ("budgets.csv", "category", "Text", "Expense category with a budget", ex(budgets, "category"),
     "12 budgetable categories; 'Uncategorised' has no budget"),
    ("budgets.csv", "budget_amount", "Number", "Spending limit for the month (INR)", ex(budgets, "budget_amount"),
     "Must be > 0; one duplicate row (2025-02 Groceries)"),
    ("accounts.csv", "account_name", "Text", "Account name", ex(accounts, "account_name"), "Unique"),
    ("accounts.csv", "bank_name", "Text", "Bank or provider", ex(accounts, "bank_name"), ""),
    ("accounts.csv", "account_type", "Text", "SAVINGS, CREDIT_CARD, WALLET or CASH", ex(accounts, "account_type"), ""),
    ("accounts.csv", "opening_balance", "Number", "Balance on 01-Jan-2025 (INR)", ex(accounts, "opening_balance"), ">= 0"),
]
CLEAN_ROWS = [
    ("transactions_categorised.csv", "txn_id", "Text", "Unique transaction ID", ex(clean, "txn_id"), "No duplicates"),
    ("transactions_categorised.csv", "txn_date", "Date-time", "Always YYYY-MM-DD HH:MM:SS", ex(clean, "txn_date"),
     ">= 2025-01-01 and < 2026-01-01"),
    ("transactions_categorised.csv", "txn_month", "Text (YYYY-MM)", "Calendar month of txn_date", ex(clean, "txn_month"),
     "23:59:59 on the last day stays in that month"),
    ("transactions_categorised.csv", "account_name", "Text", "Account (renamed from 'account')",
     ex(clean, "account_name"), "Must exist in accounts.csv"),
    ("transactions_categorised.csv", "txn_type", "Text", "INCOME, EXPENSE, REFUND, TRANSFER (upper case)",
     ex(clean, "txn_type"), "Validated"),
    ("transactions_categorised.csv", "dr_cr", "Text", "DR or CR", ex(clean, "dr_cr"), "Consistent with txn_type"),
    ("transactions_categorised.csv", "amount", "Number(12,2)", "Amount in INR, always positive", ex(clean, "amount"),
     "> 0; direction comes from txn_type / dr_cr"),
    ("transactions_categorised.csv", "category_name", "Text", "Final category (one of 18)",
     ex(clean, "category_name"), "Never blank: unmatched expenses = 'Uncategorised'"),
    ("transactions_categorised.csv", "category_source", "Text", "How the category was decided",
     ex(clean, "category_source"), "MANUAL, RULE, REFUND_ORIGINAL, DEFAULT, SYSTEM"),
    ("transactions_categorised.csv", "category_raw", "Text", "Original hand-typed tag (kept for audit)",
     ex(clean, "category_raw"), "May be blank"),
    ("transactions_categorised.csv", "merchant", "Text", "One consistent spelling per merchant", ex(clean, "merchant"), ""),
    ("transactions_categorised.csv", "description", "Text", "Free-text note", ex(clean, "description"), ""),
    ("transactions_categorised.csv", "payment_method", "Text", "Canonical payment method", ex(clean, "payment_method"),
     "Blank in source -> 'Unknown'"),
    ("transactions_categorised.csv", "original_txn_id", "Text", "Purchase refunded by this REFUND",
     ex(clean, "original_txn_id"), "Refund has the same category, is dated later and is not larger"),
    ("transactions_categorised.csv", "transfer_ref", "Text", "Links the DR and CR rows of a transfer",
     ex(clean, "transfer_ref"), "Transfers are excluded from income and expense"),
    ("transactions_categorised.csv", "sign_corrected", "Y/N", "Y if a negative amount was corrected",
     ex(clean, "sign_corrected", clean["sign_corrected"] == "Y"), "8 rows = Y"),
]
ORACLE_ROWS = [
    ("DIM_DATE", "date_key", "NUMBER(8) PK", "Day as a number YYYYMMDD", "20250331", "One row per day of 2025 (365)"),
    ("DIM_DATE", "full_date", "DATE UNIQUE", "Calendar date", "31-MAR-2025", ""),
    ("DIM_DATE", "day_name / day_short / day_of_week_num", "VARCHAR2 / NUMBER(1)", "Weekday", "Monday / Mon / 1",
     "1 = Monday (ISO)"),
    ("DIM_DATE", "is_weekend", "CHAR(1)", "Saturday or Sunday", "N", "CHECK IN ('Y','N')"),
    ("DIM_DATE", "iso_week_num / week_start_date", "NUMBER(2) / DATE", "ISO week and its Monday", "14 / 31-MAR-2025", ""),
    ("DIM_DATE", "month_num / month_name / month_short / year_month", "NUMBER / VARCHAR2", "Month attributes",
     "3 / March / Mar / 2025-03", ""),
    ("DIM_DATE", "month_start_date / quarter_num / year_num", "DATE / NUMBER", "Month start, quarter, year",
     "01-MAR-2025 / 1 / 2025", ""),
    ("DIM_DATE", "is_month_end", "CHAR(1)", "Last day of the month", "Y", "12 days = Y"),
    ("DIM_ACCOUNT", "account_id", "NUMBER IDENTITY PK", "Surrogate key", "1", ""),
    ("DIM_ACCOUNT", "account_name", "VARCHAR2(50) UNIQUE", "Account name", "HDFC Savings", ""),
    ("DIM_ACCOUNT", "bank_name", "VARCHAR2(50)", "Bank or provider", "HDFC Bank", ""),
    ("DIM_ACCOUNT", "account_type", "VARCHAR2(20)", "Kind of account", "CREDIT_CARD",
     "CHECK IN (SAVINGS, CREDIT_CARD, WALLET, CASH)"),
    ("DIM_ACCOUNT", "opening_balance", "NUMBER(12,2)", "Balance on 01-Jan-2025", "45000.00", "DEFAULT 0"),
    ("DIM_ACCOUNT", "is_active", "CHAR(1)", "Account in use", "Y", "CHECK IN ('Y','N')"),
    ("DIM_CATEGORY", "category_id", "NUMBER IDENTITY PK", "Surrogate key", "1", ""),
    ("DIM_CATEGORY", "category_name", "VARCHAR2(50) UNIQUE", "Category", "Food & Dining", "18 categories"),
    ("DIM_CATEGORY", "category_type", "VARCHAR2(10)", "INCOME, EXPENSE or TRANSFER", "EXPENSE", "CHECK constraint"),
    ("DIM_CATEGORY", "is_budgetable", "CHAR(1)", "Can carry a budget", "Y", "Only EXPENSE categories can be Y"),
    ("DIM_PAYMENT_METHOD", "payment_method_id", "NUMBER IDENTITY PK", "Surrogate key", "1", ""),
    ("DIM_PAYMENT_METHOD", "method_name", "VARCHAR2(30) UNIQUE", "Payment method", "UPI", "7 methods incl. Unknown"),
    ("FACT_TRANSACTION", "txn_id", "VARCHAR2(12) PK", "Source transaction ID", "TXN000123", "Reloading cannot duplicate"),
    ("FACT_TRANSACTION", "txn_datetime", "DATE", "Date AND time of the transaction", "31-JAN-2025 23:48:10",
     "Month filter: >= 1st and < 1st of next month"),
    ("FACT_TRANSACTION", "date_key", "NUMBER(8) FK -> DIM_DATE", "Day of the transaction", "20250131",
     "CHECK = TO_CHAR(txn_datetime,'YYYYMMDD')"),
    ("FACT_TRANSACTION", "account_id", "NUMBER FK -> DIM_ACCOUNT", "Account", "1", "NOT NULL"),
    ("FACT_TRANSACTION", "category_id", "NUMBER FK -> DIM_CATEGORY", "Category", "4", "NOT NULL"),
    ("FACT_TRANSACTION", "payment_method_id", "NUMBER FK -> DIM_PAYMENT_METHOD", "Payment method", "2", "NOT NULL"),
    ("FACT_TRANSACTION", "txn_type", "VARCHAR2(10)", "INCOME, EXPENSE, REFUND, TRANSFER", "EXPENSE", "CHECK constraint"),
    ("FACT_TRANSACTION", "dr_cr", "CHAR(2)", "DR = out, CR = in", "DR", "CHECK: EXPENSE=DR; INCOME, REFUND=CR"),
    ("FACT_TRANSACTION", "amount", "NUMBER(12,2)", "Amount in INR", "529.74", "CHECK (amount > 0)"),
    ("FACT_TRANSACTION", "merchant / description", "VARCHAR2(100) / VARCHAR2(200)", "Merchant and note", "Swiggy", ""),
    ("FACT_TRANSACTION", "category_source", "VARCHAR2(20)", "How the category was decided", "RULE", "CHECK constraint"),
    ("FACT_TRANSACTION", "original_txn_id", "VARCHAR2(12) FK -> FACT_TRANSACTION", "Purchase that a refund refunds",
     "TXN000456", "Only for REFUND; trigger checks category, date and amount"),
    ("FACT_TRANSACTION", "transfer_ref", "VARCHAR2(20)", "Pairs the two rows of a transfer", "TRF-2025-0007",
     "Required for TRANSFER, NULL otherwise"),
    ("FACT_TRANSACTION", "sign_corrected", "CHAR(1)", "Negative amount corrected in cleaning", "N", ""),
    ("FACT_TRANSACTION", "load_ts", "DATE", "When the row was loaded", "11-DEC-2026", "DEFAULT SYSDATE"),
    ("FACT_TRANSACTION", "net_spend_amount", "NUMBER(12,2) VIRTUAL", "+amount for EXPENSE, -amount for REFUND, else 0",
     "-1299.00", "Calculated by Oracle on read"),
    ("FACT_TRANSACTION", "balance_effect", "NUMBER(12,2) VIRTUAL", "+amount for CR, -amount for DR", "-529.74",
     "Used for account balances"),
    ("BUDGET", "budget_id", "NUMBER IDENTITY PK", "Surrogate key", "1", ""),
    ("BUDGET", "category_id", "NUMBER FK -> DIM_CATEGORY", "Budgeted category", "1", ""),
    ("BUDGET", "budget_month", "DATE", "First day of the month", "01-MAR-2025", "CHECK = TRUNC(budget_month,'MM')"),
    ("BUDGET", "budget_amount", "NUMBER(12,2)", "Limit for the month", "7000.00",
     "CHECK > 0; UNIQUE (category_id, budget_month)"),
    ("BUDGET_ALERT", "alert_id", "NUMBER IDENTITY PK", "Surrogate key", "1", "Written by PKG_BUDGET"),
    ("BUDGET_ALERT", "budget_id", "NUMBER FK -> BUDGET (UNIQUE)", "Budget the alert is about", "37",
     "One current alert per budget"),
    ("BUDGET_ALERT", "budget_amount / actual_net_spend / utilisation_pct", "NUMBER", "Snapshot at check time",
     "1200 / 2950 / 245.83", ""),
    ("BUDGET_ALERT", "alert_level", "VARCHAR2(10)", "WARNING (80-100%) or BREACH (> 100%)", "BREACH", "CHECK constraint"),
    ("BUDGET_ALERT", "alert_message / alert_ts", "VARCHAR2(400) / DATE", "Readable message, time of check",
     "Personal Care Dec-2025: spent Rs 2,950.00 of Rs 1,200.00 ...", ""),
    ("BUDGET_CHECK_LOG", "run_id ... message", "NUMBER / DATE / VARCHAR2", "One row per month per budget check run",
     "2025-01: 12 checked, 5 breaches", "Audit trail"),
    ("STG_TRANSACTION / STG_BUDGET / STG_ACCOUNT / STG_CATEGORY", "(same names as the CSV headers)", "VARCHAR2",
     "Landing tables for the CSV files", "", "All text, no constraints - conversion happens in sql/load.sql"),
]

HEAD_FILL = PatternFill("solid", fgColor="1F4E79")
HEAD_FONT = Font(name="Arial", bold=True, color="FFFFFF", size=10)
BODY_FONT = Font(name="Arial", size=10)
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

def add_sheet(wb, title, header, rows, widths):
    ws = wb.create_sheet(title)
    ws.append(header)
    for r in rows:
        ws.append(list(r))
    for row in ws.iter_rows():
        for c in row:
            c.font = HEAD_FONT if c.row == 1 else BODY_FONT
            c.border = BORDER
            c.alignment = Alignment(vertical="top", wrap_text=True)
            if c.row == 1:
                c.fill = HEAD_FILL
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    return ws

wb = Workbook()
readme = wb.active
readme.title = "Read Me"
info = [
    ("Data Dictionary - Personal Expense Tracker and Budget Dashboard", True),
    ("Every column of every table: table, column, type, description, example / rule.", False),
    ("", False),
    ("Raw CSV - the messy input written by src/01_generate_data.py (data/raw/).", False),
    ("Clean CSV - the cleaned, categorised output of src/02_clean_data.py (data/clean/).", False),
    ("Oracle Schema - tables created by sql/schema.sql (star schema + budget tables).", False),
    ("Data Quality Log - every cleaning rule and how many rows it affected (reports/data_quality_log.csv).", False),
    ("", False),
    (f"Rows: raw file {len(raw)}, clean file {len(clean)}, budgets {len(budgets)}, accounts {len(accounts)}.", False),
    ("Period: 01-Jan-2025 to 31-Dec-2025. Currency: Indian Rupees (INR).", False),
    ("Generated by src/07_build_data_dictionary.py - examples are read from the real data files.", False),
]
for i, (text, bold) in enumerate(info, 1):
    readme.cell(row=i, column=1, value=text).font = Font(name="Arial", size=14 if bold else 10, bold=bold)
readme.column_dimensions["A"].width = 110

HEADER = ["Table", "Column", "Type", "Description", "Example", "Rule / data-quality note"]
WIDTHS = [26, 30, 26, 46, 30, 56]
add_sheet(wb, "Raw CSV", HEADER, RAW_ROWS, WIDTHS)
add_sheet(wb, "Clean CSV", HEADER, CLEAN_ROWS, WIDTHS)
add_sheet(wb, "Oracle Schema", HEADER, ORACLE_ROWS, WIDTHS)
add_sheet(wb, "Data Quality Log", list(dq_log.columns), dq_log.itertuples(index=False), [44, 48, 14, 12, 60])

out = ROOT / "docs/Data_Dictionary.xlsx"
out.parent.mkdir(exist_ok=True)
wb.save(out)
print(f"Saved {out}: {len(RAW_ROWS)} raw, {len(CLEAN_ROWS)} clean, {len(ORACLE_ROWS)} Oracle rows, "
      f"{len(dq_log)} data-quality rules")

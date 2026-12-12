"""
09_build_powerbi_excel.py
Power BI on a Mac (browser route) - packs the 7 verified star-schema tables from powerbi/data/*.csv
into ONE Excel workbook, powerbi/Expense_Tracker_PowerBI.xlsx, with one formatted Excel table per sheet.
Uploading this single file to app.powerbi.com creates a semantic model with all 7 tables at once.

Run from the project root:   python src/09_build_powerbi_excel.py
"""
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "powerbi/data"
OUT = ROOT / "powerbi/Expense_Tracker_PowerBI.xlsx"
TABLES = ["dim_date", "dim_account", "dim_category", "dim_payment_method",
          "fact_transaction", "budget_vs_actual", "budget_alert"]
DATE_COLS = {"full_date", "week_start_date", "month_start_date"}
TEXT_COLS = {"original_txn_id", "transfer_ref", "description", "merchant"}

wb = Workbook()
wb.remove(wb.active)
for name in TABLES:
    df = pd.read_csv(DATA / f"{name}.csv", dtype={c: str for c in TEXT_COLS})
    for c in df.columns:                                   # real dates so Power BI types them as Date
        if c in DATE_COLS:
            df[c] = pd.to_datetime(df[c]).dt.date
        elif c == "txn_datetime":
            df[c] = pd.to_datetime(df[c])
    ws = wb.create_sheet(name)
    ws.append(list(df.columns))
    for row in df.itertuples(index=False):
        ws.append([None if (isinstance(v, float) and pd.isna(v)) else v for v in row])
    ref = f"A1:{get_column_letter(len(df.columns))}{len(df) + 1}"
    tbl = Table(displayName=name, ref=ref)
    tbl.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    ws.add_table(tbl)
    for i, c in enumerate(df.columns, 1):
        ws.column_dimensions[get_column_letter(i)].width = max(12, min(40, len(c) + 4))
        if c in DATE_COLS:
            for cell in ws[get_column_letter(i)][1:]:
                cell.number_format = "yyyy-mm-dd"
        if c == "txn_datetime":
            for cell in ws[get_column_letter(i)][1:]:
                cell.number_format = "yyyy-mm-dd hh:mm:ss"
    print(f"{name:20s} {len(df):5d} rows")
wb.save(OUT)
print(f"Saved {OUT}")

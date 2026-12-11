"""
06_export_powerbi.py
Step P12 (Power BI - model) - exports the verified star schema from Oracle to powerbi/data/*.csv,
so the dashboard can be built on ANY Windows PC (even without access to the Oracle database).
The numbers are identical to Oracle because they are read straight from it.

Files (one per Power BI table)
  dim_date.csv  dim_account.csv  dim_category.csv  dim_payment_method.csv
  fact_transaction.csv   (incl. net_spend_amount and balance_effect)
  budget_vs_actual.csv   (one row per category per month, from V_BUDGET_VS_ACTUAL, with date_key)
  budget_alert.csv       (alerts created by the PL/SQL package, with category and month)

Run from the project root:   python src/06_export_powerbi.py
"""
import os
from pathlib import Path

import oracledb
import pandas as pd
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "powerbi/data"
OUT.mkdir(parents=True, exist_ok=True)
load_dotenv(ROOT / ".env")

TABLES = {
    "dim_date": "SELECT * FROM dim_date ORDER BY date_key",
    "dim_account": "SELECT * FROM dim_account ORDER BY account_id",
    "dim_category": "SELECT * FROM dim_category ORDER BY category_id",
    "dim_payment_method": "SELECT * FROM dim_payment_method ORDER BY payment_method_id",
    "fact_transaction": """SELECT txn_id, txn_datetime, date_key, account_id, category_id, payment_method_id,
                                  txn_type, dr_cr, amount, net_spend_amount, balance_effect, merchant, description,
                                  category_source, original_txn_id, transfer_ref
                           FROM fact_transaction ORDER BY txn_datetime, txn_id""",
    "budget_vs_actual": """SELECT budget_id, TO_NUMBER(TO_CHAR(budget_month, 'YYYYMMDD')) AS date_key, year_month,
                                  category_id, budget_amount, actual_net_spend, variance_amount, utilisation_pct,
                                  budget_status
                           FROM v_budget_vs_actual ORDER BY budget_month, category_id""",
    "budget_alert": """SELECT a.alert_id, TO_NUMBER(TO_CHAR(b.budget_month, 'YYYYMMDD')) AS date_key,
                              b.category_id, a.alert_level, a.utilisation_pct, a.budget_amount,
                              a.actual_net_spend, a.alert_message
                       FROM budget_alert a JOIN budget b ON b.budget_id = a.budget_id
                       ORDER BY b.budget_month, b.category_id""",
}
dsn = f"{os.getenv('ORACLE_HOST')}:{os.getenv('ORACLE_PORT')}/{os.getenv('ORACLE_SERVICE')}"
with oracledb.connect(user=os.getenv("ORACLE_USER"), password=os.getenv("ORACLE_PASSWORD"), dsn=dsn) as conn:
    for name, sql in TABLES.items():
        with conn.cursor() as cur:
            cur.execute(sql)
            df = pd.DataFrame(cur.fetchall(), columns=[c[0].lower() for c in cur.description])
        for col in df.columns:                              # dates as ISO text: Power BI reads them reliably
            if pd.api.types.is_datetime64_any_dtype(df[col]):
                df[col] = df[col].dt.strftime("%Y-%m-%d %H:%M:%S" if col == "txn_datetime" else "%Y-%m-%d")
        df.to_csv(OUT / f"{name}.csv", index=False)
        print(f"{name + '.csv':26s} {len(df):5d} rows")
print(f"\nPower BI files written to {OUT}")

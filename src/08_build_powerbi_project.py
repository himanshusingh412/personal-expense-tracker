"""
08_build_powerbi_project.py
Steps P12 + P13 (Power BI) - generates a Power BI Project (PBIP) that Power BI Desktop opens directly:
  powerbi/Expense_Dashboard/Expense_Dashboard.pbip
  powerbi/Expense_Dashboard/Expense_Dashboard.SemanticModel/   (the data model, as TMDL text files)
  powerbi/Expense_Dashboard/Expense_Dashboard.Report/          (3 report pages with starter visuals)

The data model is complete:
  * 7 tables loaded from powerbi/data/*.csv with correct data types (Power Query M)
  * star-schema relationships (fact and budget tables -> date and category dimensions)
  * dim_date marked as the date table; month / weekday names sorted by number
  * "Date Hierarchy" (Year > Quarter > Month > Week > Day) for drill-down
  * the 23 DAX measures from docs/04_PowerBI_Guide.md
  * auto date/time switched off (the model has its own date table)

How to use (Windows, Power BI Desktop):
  1. Copy the whole "powerbi" folder to the Windows PC (e.g. C:\\ExpenseTracker\\powerbi).
  2. Double-click Expense_Dashboard.pbip.
  3. Home -> Transform data -> Edit parameters -> DataFolder = the full path of powerbi\\data\\
     (ending with a backslash) -> OK -> Apply changes / Refresh.
  4. Check the KPI cards against the expected values in docs/04_PowerBI_Guide.md.
  5. File -> Save as -> Expense_Dashboard.pbix (the single-file version to submit).

Run on the Mac (no Power BI needed):   python src/08_build_powerbi_project.py
"""
import json
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "powerbi/Expense_Dashboard"
NAME = "Expense_Dashboard"
SM = OUT / f"{NAME}.SemanticModel"
RP = OUT / f"{NAME}.Report"
NS = uuid.UUID("6f1c2a52-6e0b-4b8e-9a51-0c0ffee00009")

def tag(*parts):
    """Stable lineage tag (same output every run, so Git diffs stay clean)."""
    return str(uuid.uuid5(NS, "/".join(parts)))

def q(name):
    """Quote a TMDL object name when it contains anything but letters, digits and _."""
    return name if name.replace("_", "").isalnum() else "'" + name.replace("'", "''") + "'"

# ---------------------------------------------------------------- table definitions
# column: (name, TMDL dataType, M type, formatString or None, hidden, sortBy)
I, S, D, DT, N = "int64", "string", "decimal", "dateTime", "double"
M_TYPE = {I: "Int64.Type", S: "type text", D: "Currency.Type", N: "type number"}
TABLES = {
    "dim_date": [
        ("date_key", I, None, "0", True, None), ("full_date", DT, "type date", "dd-mmm-yyyy", False, None),
        ("day_of_month", I, None, "0", False, None), ("day_name", S, None, None, False, "day_of_week_num"),
        ("day_short", S, None, None, False, "day_of_week_num"), ("day_of_week_num", I, None, "0", True, None),
        ("is_weekend", S, None, None, False, None), ("iso_week_num", I, None, "0", False, None),
        ("week_start_date", DT, "type date", "dd-mmm-yyyy", False, None), ("month_num", I, None, "0", True, None),
        ("month_name", S, None, None, False, "month_num"), ("month_short", S, None, None, False, "month_num"),
        ("year_month", S, None, None, False, None), ("month_start_date", DT, "type date", "dd-mmm-yyyy", False, None),
        ("quarter_num", I, None, "0", False, None), ("year_num", I, None, "0", False, None),
        ("is_month_end", S, None, None, False, None)],
    "dim_account": [
        ("account_id", I, None, "0", True, None), ("account_name", S, None, None, False, None),
        ("bank_name", S, None, None, False, None), ("account_type", S, None, None, False, None),
        ("opening_balance", D, None, "\\₹#,0.00", False, None), ("is_active", S, None, None, False, None)],
    "dim_category": [
        ("category_id", I, None, "0", True, None), ("category_name", S, None, None, False, None),
        ("category_type", S, None, None, False, None), ("is_budgetable", S, None, None, False, None)],
    "dim_payment_method": [
        ("payment_method_id", I, None, "0", True, None), ("method_name", S, None, None, False, None)],
    "fact_transaction": [
        ("txn_id", S, None, None, False, None), ("txn_datetime", DT, "type datetime", "dd-mmm-yyyy hh:nn:ss", False, None),
        ("date_key", I, None, "0", True, None), ("account_id", I, None, "0", True, None),
        ("category_id", I, None, "0", True, None), ("payment_method_id", I, None, "0", True, None),
        ("txn_type", S, None, None, False, None), ("dr_cr", S, None, None, False, None),
        ("amount", D, None, "\\₹#,0.00", False, None), ("net_spend_amount", D, None, "\\₹#,0.00", False, None),
        ("balance_effect", D, None, "\\₹#,0.00", False, None), ("merchant", S, None, None, False, None),
        ("description", S, None, None, False, None), ("category_source", S, None, None, False, None),
        ("original_txn_id", S, None, None, False, None), ("transfer_ref", S, None, None, False, None)],
    "budget_vs_actual": [
        ("budget_id", I, None, "0", True, None), ("date_key", I, None, "0", True, None),
        ("year_month", S, None, None, False, None), ("category_id", I, None, "0", True, None),
        ("budget_amount", D, None, "\\₹#,0.00", False, None), ("actual_net_spend", D, None, "\\₹#,0.00", False, None),
        ("variance_amount", D, None, "\\₹#,0.00", False, None), ("utilisation_pct", N, None, "0.00", False, None),
        ("budget_status", S, None, None, False, None)],
    "budget_alert": [
        ("alert_id", I, None, "0", True, None), ("date_key", I, None, "0", True, None),
        ("category_id", I, None, "0", True, None), ("alert_level", S, None, None, False, None),
        ("utilisation_pct", N, None, "0.00", False, None), ("budget_amount", D, None, "\\₹#,0.00", False, None),
        ("actual_net_spend", D, None, "\\₹#,0.00", False, None), ("alert_message", S, None, None, False, None)],
}

RELATIONSHIPS = [
    ("fact_transaction", "date_key", "dim_date", "date_key"),
    ("fact_transaction", "account_id", "dim_account", "account_id"),
    ("fact_transaction", "category_id", "dim_category", "category_id"),
    ("fact_transaction", "payment_method_id", "dim_payment_method", "payment_method_id"),
    ("budget_vs_actual", "date_key", "dim_date", "date_key"),
    ("budget_vs_actual", "category_id", "dim_category", "category_id"),
    ("budget_alert", "date_key", "dim_date", "date_key"),
    ("budget_alert", "category_id", "dim_category", "category_id"),
]

MONEY, PCT = "\\₹#,0.00", "0.00%"
# (name, DAX, format, display folder)
MEASURES = [
    ("Total Income", 'CALCULATE ( SUM ( fact_transaction[amount] ), fact_transaction[txn_type] = "INCOME" )', MONEY, "1 Income & Expense"),
    ("Gross Expense", 'CALCULATE ( SUM ( fact_transaction[amount] ), fact_transaction[txn_type] = "EXPENSE" )', MONEY, "1 Income & Expense"),
    ("Total Refunds", 'CALCULATE ( SUM ( fact_transaction[amount] ), fact_transaction[txn_type] = "REFUND" )', MONEY, "1 Income & Expense"),
    ("Net Expense", "SUM ( fact_transaction[net_spend_amount] )", MONEY, "1 Income & Expense"),
    ("Net Savings", "[Total Income] - [Net Expense]", MONEY, "1 Income & Expense"),
    ("Savings Rate %", "DIVIDE ( [Net Savings], [Total Income] )", PCT, "1 Income & Expense"),
    ("Transactions", "COUNTROWS ( fact_transaction )", "#,0", "2 Trends"),
    ("Avg Daily Spend", "DIVIDE ( [Net Expense], COUNTROWS ( dim_date ) )", MONEY, "2 Trends"),
    ("Net Expense Prev Month", "CALCULATE ( [Net Expense], DATEADD ( dim_date[full_date], -1, MONTH ) )", MONEY, "2 Trends"),
    ("MoM Expense Change %", "DIVIDE ( [Net Expense] - [Net Expense Prev Month], [Net Expense Prev Month] )", PCT, "2 Trends"),
    ("Cumulative Savings", "CALCULATE ( [Net Savings], DATESYTD ( dim_date[full_date] ) )", MONEY, "2 Trends"),
    ("Refund Rate %", "DIVIDE ( [Total Refunds], [Gross Expense] )", PCT, "3 Refunds & Data Quality"),
    ("Uncategorised Spend", 'CALCULATE ( [Net Expense], dim_category[category_name] = "Uncategorised" )', MONEY, "3 Refunds & Data Quality"),
    ("Uncategorised %", "DIVIDE ( [Uncategorised Spend], [Net Expense] )", PCT, "3 Refunds & Data Quality"),
    ("Budget Amount", "SUM ( budget_vs_actual[budget_amount] )", MONEY, "4 Budget"),
    ("Budgeted Net Spend", 'CALCULATE ( [Net Expense], dim_category[is_budgetable] = "Y" )', MONEY, "4 Budget"),
    ("Budget Utilisation %", "DIVIDE ( [Budgeted Net Spend], [Budget Amount] )", PCT, "4 Budget"),
    ("Budget Variance", "[Budget Amount] - [Budgeted Net Spend]", MONEY, "4 Budget"),
    ("Budget Status", 'SWITCH ( TRUE (), ISBLANK ( [Budget Amount] ), BLANK (), [Budget Utilisation %] > 1, "BREACH", '
                      '[Budget Utilisation %] >= 0.8, "WARNING", "OK" )', None, "4 Budget"),
    ("Breaches", 'CALCULATE ( COUNTROWS ( budget_vs_actual ), budget_vs_actual[budget_status] = "BREACH" ) + 0', "#,0", "4 Budget"),
    ("Warnings", 'CALCULATE ( COUNTROWS ( budget_vs_actual ), budget_vs_actual[budget_status] = "WARNING" ) + 0', "#,0", "4 Budget"),
    ("Closing Balance", "SUM ( dim_account[opening_balance] ) + SUM ( fact_transaction[balance_effect] )", MONEY, "5 Accounts"),
    ("Card Outstanding", '- MIN ( 0, CALCULATE ( [Closing Balance], dim_account[account_type] = "CREDIT_CARD" ) )', MONEY, "5 Accounts"),
]

# ---------------------------------------------------------------- semantic model (TMDL)
def m_source(table, cols):
    types = ", ".join(f'{{"{c[0]}", {c[2] or M_TYPE[c[1]]}}}' for c in cols)
    lines = [
        "let",
        f'    Source = Csv.Document(File.Contents(DataFolder & "{table}.csv"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),',
        "    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),",
        f'    Typed = Table.TransformColumnTypes(Promoted, {{{types}}}, "en-US")',
        "in",
        "    Typed",
    ]
    return "\n".join("\t\t\t\t" + ln for ln in lines)

def table_tmdl(table, cols):
    out = [f"table {table}", f"\tlineageTag: {tag(table)}"]
    if table == "dim_date":
        out.append("\tdataCategory: Time")
    out.append("")
    if table == "fact_transaction":
        for name, dax, fmt, folder in MEASURES:
            out.append(f"\tmeasure {q(name)} = {dax}")
            if fmt:
                out.append(f"\t\tformatString: {fmt}")
            out += [f"\t\tdisplayFolder: {folder}", f"\t\tlineageTag: {tag(table, 'measure', name)}", ""]
    for name, dtype, _, fmt, hidden, sort_by in cols:
        out.append(f"\tcolumn {name}")
        out.append(f"\t\tdataType: {dtype}")
        if table == "dim_date" and name == "full_date":
            out.append("\t\tisKey")
        if fmt:
            out.append(f"\t\tformatString: {fmt}")
        if hidden:
            out.append("\t\tisHidden")
        out.append(f"\t\tlineageTag: {tag(table, name)}")
        out.append(f"\t\tsummarizeBy: {'sum' if dtype in (D,) and name not in ('opening_balance',) and table == 'fact_transaction' else 'none'}")
        out.append(f"\t\tsourceColumn: {name}")
        if sort_by:
            out.append(f"\t\tsortByColumn: {sort_by}")
        out.append("")
    if table == "dim_date":
        out += [f"\thierarchy 'Date Hierarchy'", f"\t\tlineageTag: {tag(table, 'hierarchy')}", ""]
        for level, col in [("Year", "year_num"), ("Quarter", "quarter_num"), ("Month", "month_name"),
                           ("Week", "iso_week_num"), ("Day", "full_date")]:
            out += [f"\t\tlevel {level}", f"\t\t\tlineageTag: {tag(table, 'level', level)}", f"\t\t\tcolumn: {col}", ""]
    out += [f"\tpartition {table} = m", "\t\tmode: import", "\t\tsource =", m_source(table, cols), ""]
    out += ["\tannotation PBI_ResultType = Table", ""]
    return "\n".join(out)

def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")

defn = SM / "definition"
write(SM / "definition.pbism", json.dumps({"version": "4.0", "settings": {}}, indent=2))
write(defn / "database.tmdl", "database\n\tcompatibilityLevel: 1567\n")
model = ["model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
         "\tsourceQueryCulture: en-US", "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", "",
         "annotation __PBI_TimeIntelligenceEnabled = 0", "",
         "annotation PBI_QueryOrder = " + json.dumps(["DataFolder"] + list(TABLES)), ""]
model += [f"ref table {t}" for t in TABLES] + [""]
write(defn / "model.tmdl", "\n".join(model))
write(defn / "expressions.tmdl",
      'expression DataFolder = "C:\\ExpenseTracker\\powerbi\\data\\" meta [IsParameterQuery = true, Type = "Text", '
      'IsParameterQueryRequired = true]\n'
      f"\tlineageTag: {tag('expr', 'DataFolder')}\n\n\tannotation PBI_ResultType = Text\n")
rels = []
for ft, fc, tt, tc in RELATIONSHIPS:
    rels += [f"relationship {tag('rel', ft, fc, tt)}", f"\tfromColumn: {ft}.{fc}", f"\ttoColumn: {tt}.{tc}", ""]
write(defn / "relationships.tmdl", "\n".join(rels))
for t, cols in TABLES.items():
    write(defn / "tables" / f"{t}.tmdl", table_tmdl(t, cols))

# ---------------------------------------------------------------- report (3 pages, starter visuals)
ALIAS = {"fact_transaction": "f", "dim_date": "d", "dim_category": "c", "dim_account": "a",
         "dim_payment_method": "p", "budget_vs_actual": "b", "budget_alert": "al"}

def field(kind, table, prop):
    expr = {"Expression": {"SourceRef": {"Source": ALIAS[table]}}, "Property": prop}
    return {kind: expr, "Name": f"{table}.{prop}"}

def visual(vid, vtype, x, y, w, h, roles, title=None):
    """roles: {"Category": [("Column", "dim_date", "month_short")], "Y": [("Measure", "fact_transaction", "Net Expense")]}"""
    used = sorted({t for fields in roles.values() for _, t, _ in fields})
    select, projections = [], {}
    for role, fields in roles.items():
        projections[role] = []
        for kind, t, prop in fields:
            ref = f"{t}.{prop}"
            if ref not in [s["Name"] for s in select]:
                select.append(field(kind, t, prop))
            projections[role].append({"queryRef": ref, **({"active": True} if role in ("Category", "Rows") else {})})
    single = {"visualType": vtype, "projections": projections,
              "prototypeQuery": {"Version": 2, "From": [{"Name": ALIAS[t], "Entity": t, "Type": 0} for t in used],
                                 "Select": select},
              "drillFilterOtherVisuals": True}
    if title:
        single["vcObjects"] = {"title": [{"properties": {
            "show": {"expr": {"Literal": {"Value": "true"}}},
            "text": {"expr": {"Literal": {"Value": "'" + title.replace("'", "''") + "'"}}}}}]}
    cfg = {"name": vid, "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": 0, "width": w, "height": h}}],
           "singleVisual": single}
    return {"x": x, "y": y, "z": 0, "width": w, "height": h, "config": json.dumps(cfg), "filters": "[]"}

M_ = lambda name: ("Measure", "fact_transaction", name)
SLICERS = [visual(f"slicer{i}", "slicer", 10 + i * 316, 8, 306, 56, {"Values": [("Column", t, c)]})
           for i, (t, c) in enumerate([("dim_date", "month_name"), ("dim_category", "category_name"),
                                       ("dim_account", "account_name"), ("dim_payment_method", "method_name")])]

def cards(prefix, names, y=72):
    w = (1260 - 10 * (len(names) - 1)) // len(names)
    return [visual(f"{prefix}{i}", "card", 10 + i * (w + 10), y, w, 96, {"Values": [M_(n)]}) for i, n in enumerate(names)]

overview = SLICERS + cards("ovcard", ["Total Income", "Net Expense", "Net Savings", "Savings Rate %", "Breaches",
                                      "Uncategorised %"]) + [
    visual("ovtrend", "lineChart", 10, 178, 760, 300,
           {"Category": [("Column", "dim_date", "month_short")], "Y": [M_("Total Income"), M_("Net Expense")]},
           "Monthly spending trend - income vs net expense"),
    visual("ovpie", "pieChart", 780, 178, 490, 300,
           {"Category": [("Column", "dim_category", "category_name")], "Y": [M_("Net Expense")]},
           "Net expense by category"),
    visual("ovsave", "lineClusteredColumnComboChart", 10, 488, 1260, 222,
           {"Category": [("Column", "dim_date", "month_short")], "Y": [M_("Net Savings")], "Y2": [M_("Cumulative Savings")]},
           "Savings by month and cumulative savings"),
]
breakdown = SLICERS + [
    visual("bdmatrix", "pivotTable", 10, 72, 760, 330,
           {"Rows": [("Column", "dim_date", "year_num"), ("Column", "dim_date", "quarter_num"),
                     ("Column", "dim_date", "month_name"), ("Column", "dim_date", "iso_week_num"),
                     ("Column", "dim_date", "full_date")],
            "Values": [M_("Net Expense"), M_("Total Income"), M_("Transactions")]},
           "Drill down: year > quarter > month > week > day"),
    visual("bdpay", "clusteredBarChart", 780, 72, 490, 160,
           {"Category": [("Column", "dim_payment_method", "method_name")], "Y": [M_("Net Expense")]}, "By payment method"),
    visual("bdacc", "clusteredBarChart", 780, 242, 490, 160,
           {"Category": [("Column", "dim_account", "account_name")], "Y": [M_("Net Expense")]}, "By account"),
    visual("bdday", "clusteredColumnChart", 10, 412, 620, 298,
           {"Category": [("Column", "dim_date", "day_name")], "Y": [M_("Avg Daily Spend")]}, "Average spend per day of week"),
    visual("bdmerch", "clusteredBarChart", 640, 412, 630, 298,
           {"Category": [("Column", "fact_transaction", "merchant")], "Y": [M_("Net Expense")]}, "Spend by merchant"),
]
budget = SLICERS + cards("bucard", ["Breaches", "Warnings", "Total Refunds", "Refund Rate %", "Card Outstanding"]) + [
    visual("bubva", "clusteredBarChart", 10, 178, 520, 300,
           {"Category": [("Column", "dim_category", "category_name")], "Y": [M_("Budget Amount"), M_("Budgeted Net Spend")]},
           "Budget vs actual by category"),
    visual("buheat", "pivotTable", 540, 178, 730, 300,
           {"Rows": [("Column", "dim_category", "category_name")], "Columns": [("Column", "dim_date", "month_short")],
            "Values": [M_("Budget Utilisation %")]}, "Budget utilisation % (category x month)"),
    visual("bualerts", "tableEx", 10, 488, 1260, 222,
           {"Values": [("Column", "budget_alert", "alert_level"), ("Column", "dim_category", "category_name"),
                       ("Column", "dim_date", "month_name"), ("Column", "budget_alert", "utilisation_pct"),
                       ("Column", "budget_alert", "alert_message")]}, "Budget alerts created by PL/SQL"),
]
detail = cards("dtcard", ["Net Expense", "Budget Utilisation %", "Breaches"], y=10) + [
    visual("dttrend", "lineChart", 10, 116, 1260, 250,
           {"Category": [("Column", "dim_date", "month_short")], "Y": [M_("Net Expense"), M_("Budget Amount")]},
           "Category: net expense vs budget by month"),
    visual("dttable", "tableEx", 10, 376, 1260, 334,
           {"Values": [("Column", "fact_transaction", "txn_datetime"), ("Column", "fact_transaction", "merchant"),
                       ("Column", "fact_transaction", "txn_type"), ("Column", "fact_transaction", "amount"),
                       ("Column", "dim_payment_method", "method_name"), ("Column", "fact_transaction", "category_source")]},
           "Transactions"),
]

def section(i, name, display, visuals):
    return {"name": name, "displayName": display, "displayOption": 1, "width": 1280, "height": 720,
            "ordinal": i, "config": "{}", "filters": "[]", "visualContainers": visuals}

report = {
    "config": json.dumps({"version": "5.43", "themeCollection": {}, "activeSectionIndex": 0,
                          "settings": {"useStylableVisualContainerHeader": True}}),
    "layoutOptimization": 0,
    "resourcePackages": [],
    "sections": [section(0, "Overview", "Overview", overview),
                 section(1, "SpendingBreakdown", "Spending Breakdown", breakdown),
                 section(2, "BudgetsRefunds", "Budgets & Refunds", budget),
                 section(3, "CategoryDetail", "Category Detail", detail)],
}
write(RP / "report.json", json.dumps(report, indent=2))
write(RP / "definition.pbir", json.dumps({"version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}}, indent=2))
write(OUT / f"{NAME}.pbip", json.dumps({"version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
                                        "settings": {"enableAutoRecovery": True}}, indent=2))
write(OUT / ".gitignore", "**/.pbi/localSettings.json\n**/.pbi/cache.abf\n")

n_vis = sum(len(s["visualContainers"]) for s in report["sections"])
print(f"Power BI project written to {OUT}")
print(f"  {len(TABLES)} tables, {len(RELATIONSHIPS)} relationships, {len(MEASURES)} measures, "
      f"{len(report['sections'])} pages, {n_vis} visuals")

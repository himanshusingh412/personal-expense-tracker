# Power BI Guide - Model (P12) and Report (P13)

## Built dashboard - Power BI Service (final result)

Built on the Mac in **Power BI Service (web)** with the college account (My workspace):

- **Semantic model** `Expense_Tracker_Model`: loaded with Power Query Online from
  `powerbi/Expense_Tracker_PowerBI.xlsx` (GitHub raw link, Anonymous). 7 tables, 8 star-schema relationships,
  and the 23 DAX measures below, added in one TMDL script.
- **Report** `Expense Tracker Dashboard`: **Overview** (8 KPI cards, category donut, monthly income vs expense line)
  and **Budget vs Actual** (budget vs budgeted net spend by category, month slicer, OK / WARNING / BREACH table).

Verified with a DAX query: Total Income 892,957.38, Net Expense 541,768.43, Net Savings 351,188.95,
Savings Rate 39.33%, Breaches 34, Warnings 40, Uncategorised 5.13%, Card Outstanding 11,812.04,
Refunds 37,467.92, Transactions 815, all equal to `reports/kpis.json`.

**Live web version (public, clickable):** https://himanshusingh412.github.io/personal-expense-tracker/

![Overview](../powerbi/screenshots/01_Overview.png)
![Budget vs Actual](../powerbi/screenshots/02_Budget_vs_Actual.png)

The rest of this guide builds the same model in Power BI Desktop (Windows).

---

Builds `powerbi/Expense_Dashboard.pbix` from the verified data. Power BI Desktop runs on Windows
(a college / home PC, or the Windows 11 VM in UTM on the Mac).

**Expected numbers** (from `reports/kpis.json`; your cards must show exactly these, unfiltered, for 2025):

| KPI | Expected value |
|---|---:|
| Total Income | 892,957.38 |
| Gross Expense | 579,236.35 |
| Total Refunds | 37,467.92 |
| Net Expense | 541,768.43 |
| Net Savings | 351,188.95 |
| Savings Rate % | 39.33% |
| Budgets breached / warning | 34 / 40 (of 144) |
| Uncategorised % | 5.13% |
| Credit card outstanding (31-Dec) | 11,812.04 |

If a card differs, a relationship or filter is wrong - fix it before designing pages.

---

## Quick start - ready-made project (recommended)

`src/08_build_powerbi_project.py` generates a complete Power BI Project in
`powerbi/Expense_Dashboard/`: the 7 tables, data types, 8 relationships, marked date table,
sort orders, Date Hierarchy, all 23 measures below, and 4 report pages with starter visuals
(Overview, Spending Breakdown, Budgets & Refunds, Category Detail). Parts A and most of B are done.

1. Copy the whole `powerbi` folder to the Windows PC, e.g. `C:\ExpenseTracker\powerbi`.
2. Double-click `powerbi\Expense_Dashboard\Expense_Dashboard.pbip` (Power BI Desktop, 2024 or newer).
   If it asks, allow "Power BI Project (.pbip)" / TMDL in **File -> Options -> Preview features** and reopen.
3. **Home -> Transform data -> Edit parameters** -> `DataFolder` = full path of `powerbi\data\`
   ending in a backslash (default `C:\ExpenseTracker\powerbi\data\`) -> OK -> **Apply changes**.
4. Compare the Overview cards with the expected-values table above.
5. Finish the polish: View -> Themes -> Browse -> `powerbi/theme.json`; on the pie chart add a Top N = 6
   filter; on the utilisation matrix add conditional formatting (Part B, page 3); on **Category Detail**
   drag `dim_category[category_name]` into the Drill-through well.
6. **File -> Save as -> `powerbi/Expense_Dashboard.pbix`** and export a PDF + screenshots.

If the project does not open (for example on an older Power BI Desktop), build it by hand with Parts A and B
below - the result is the same.

---

## Part A - Model (P12)

### Step 1. Get the data files
On the Mac, `python src/06_export_powerbi.py` writes 7 CSV files to `powerbi/data/`
(read straight from Oracle). Copy the `powerbi` folder to the Windows machine (shared folder,
USB or GitHub).

> **Option B - connect to Oracle directly** (Windows VM on the same Mac): *Get data -> Oracle
> database*, server `<Mac IP>:1521/FREEPDB1`, mode **Import**, user `EXPENSE_APP`. Pick the same 7
> objects (`DIM_*`, `FACT_TRANSACTION`, `V_BUDGET_VS_ACTUAL`, `BUDGET_ALERT`). The CSV route is
> simpler and gives identical numbers.

### Step 2. Load the 7 CSV files
1. Open Power BI Desktop -> **Home -> Get data -> Text/CSV**.
2. Select `powerbi/data/dim_date.csv` -> **Transform Data** (not Load).
3. Repeat for `dim_account`, `dim_category`, `dim_payment_method`, `fact_transaction`,
   `budget_vs_actual`, `budget_alert` (Power Query: **Home -> New Source -> Text/CSV**).
4. In Power Query check the column types (click the type icon in each header):
   - `full_date`, `week_start_date`, `month_start_date` -> **Date**
   - `txn_datetime` -> **Date/Time**
   - all `amount`, `*_balance`, `*_spend`, `utilisation_pct`, `budget_amount` -> **Fixed decimal number**
   - all `*_id`, `date_key`, `*_num` -> **Whole number**
5. **Home -> Close & Apply**.

### Step 3. Relationships (star schema)
Go to **Model view** (left bar, third icon). Delete any relationship Power BI guessed, then drag:

| From (many side) | To (one side) | Cardinality | Filter direction |
|---|---|---|---|
| `fact_transaction[date_key]` | `dim_date[date_key]` | Many-to-one | Single |
| `fact_transaction[account_id]` | `dim_account[account_id]` | Many-to-one | Single |
| `fact_transaction[category_id]` | `dim_category[category_id]` | Many-to-one | Single |
| `fact_transaction[payment_method_id]` | `dim_payment_method[payment_method_id]` | Many-to-one | Single |
| `budget_vs_actual[date_key]` | `dim_date[date_key]` | Many-to-one | Single |
| `budget_vs_actual[category_id]` | `dim_category[category_id]` | Many-to-one | Single |
| `budget_alert[date_key]` | `dim_date[date_key]` | Many-to-one | Single |
| `budget_alert[category_id]` | `dim_category[category_id]` | Many-to-one | Single |

The fact and budget tables never connect to each other directly - they meet through the shared
dimensions (date and category). That is what makes "budget vs actual" filter correctly.

### Step 4. Mark the date table
1. Select `dim_date` -> **Table tools -> Mark as date table** -> date column `full_date` -> OK.
2. Sort columns: select `month_name` -> **Column tools -> Sort by column -> month_num**;
   `day_name` -> sort by `day_of_week_num`; `month_short` -> sort by `month_num`.
3. Create a hierarchy for drill-down: right-click `year_num` -> **Create hierarchy**, then add
   `quarter_num`, `month_name`, `iso_week_num`, `full_date` to it. Rename it **Date Hierarchy**.
4. Hide the ID / key columns in the fact and budget tables (right-click -> Hide in report view).

### Step 5. DAX measures
Create an empty table to hold them: **Home -> Enter data** -> name it `_Measures` -> Load. Then
select it and use **New measure** for each line below.

```DAX
Total Income = CALCULATE ( SUM ( fact_transaction[amount] ), fact_transaction[txn_type] = "INCOME" )
-- money received: salary, freelance, interest (transfers between own accounts are excluded)

Gross Expense = CALCULATE ( SUM ( fact_transaction[amount] ), fact_transaction[txn_type] = "EXPENSE" )
-- everything spent, before refunds

Total Refunds = CALCULATE ( SUM ( fact_transaction[amount] ), fact_transaction[txn_type] = "REFUND" )
-- money returned for cancelled or returned purchases

Net Expense = SUM ( fact_transaction[net_spend_amount] )
-- expenses minus refunds (the column is +amount for expenses, -amount for refunds, 0 otherwise)

Net Savings = [Total Income] - [Net Expense]
-- what is left after spending

Savings Rate % = DIVIDE ( [Net Savings], [Total Income] )
-- share of income kept; DIVIDE returns blank instead of an error when income is 0

Transactions = COUNTROWS ( fact_transaction )
-- number of rows in the current filter

Avg Daily Spend = DIVIDE ( [Net Expense], COUNTROWS ( dim_date ) )
-- net expense per calendar day in the selected period

Net Expense Prev Month = CALCULATE ( [Net Expense], DATEADD ( dim_date[full_date], -1, MONTH ) )
-- same measure shifted back one month (needs the marked date table)

MoM Expense Change % = DIVIDE ( [Net Expense] - [Net Expense Prev Month], [Net Expense Prev Month] )
-- month-over-month growth of spending

Cumulative Savings = CALCULATE ( [Net Savings], DATESYTD ( dim_date[full_date] ) )
-- running total of savings from 1 January

Refund Rate % = DIVIDE ( [Total Refunds], [Gross Expense] )
-- share of spending that came back as refunds

Uncategorised Spend = CALCULATE ( [Net Expense], dim_category[category_name] = "Uncategorised" )
-- spending no rule could classify

Uncategorised % = DIVIDE ( [Uncategorised Spend], [Net Expense] )
-- data-quality KPI; target below 10%

Budget Amount = SUM ( budget_vs_actual[budget_amount] )
-- total budget for the categories and months in the filter

Budgeted Net Spend = CALCULATE ( [Net Expense], dim_category[is_budgetable] = "Y" )
-- spending in categories that have a budget (leaves out Uncategorised)

Budget Utilisation % = DIVIDE ( [Budgeted Net Spend], [Budget Amount] )
-- share of the budget used

Budget Variance = [Budget Amount] - [Budgeted Net Spend]
-- positive = under budget, negative = over budget

Budget Status =
SWITCH ( TRUE (),
    ISBLANK ( [Budget Amount] ), BLANK (),
    [Budget Utilisation %] > 1, "BREACH",
    [Budget Utilisation %] >= 0.8, "WARNING",
    "OK" )
-- same thresholds as the PL/SQL package

Breaches = CALCULATE ( COUNTROWS ( budget_vs_actual ), budget_vs_actual[budget_status] = "BREACH" )
-- number of category-months over budget (status calculated in Oracle)

Warnings = CALCULATE ( COUNTROWS ( budget_vs_actual ), budget_vs_actual[budget_status] = "WARNING" )
-- number of category-months at 80-100% of budget

Closing Balance = SUM ( dim_account[opening_balance] ) + SUM ( fact_transaction[balance_effect] )
-- opening balance plus every movement in and out of the account

Card Outstanding = - MIN ( 0, CALCULATE ( [Closing Balance], dim_account[account_type] = "CREDIT_CARD" ) )
-- unpaid credit-card amount (a negative card balance means money owed)
```

Format: select each measure -> **Measure tools** -> currency `₹` with 0 decimals for money,
**Percentage** with 1 decimal for the `%` measures.

### Step 6. Check the numbers
Put the measures in a **Card** (or a Table visual) with no filters and compare with the
expected-values table at the top. All must match before you continue.

---

## Part B - Report layout (P13)

Canvas: **View -> Page view -> Fit to page**, 16:9. Apply the theme first:
**View -> Themes -> Browse for themes -> `powerbi/theme.json`**.

The prompt's template pages (Overview / Region-Product / Returns & Discounts) map to this
project as: **Overview / Spending Breakdown / Budgets & Refunds**, plus one drill-through page.

### Slicers (on every page, synced: View -> Sync slicers)
`dim_date[month_name]` (dropdown), `dim_category[category_name]` (dropdown, multi-select),
`dim_account[account_name]` (tile), `dim_payment_method[method_name]` (dropdown).

### Page 1 - Overview (business questions 1, 2, 4)

| Position | Visual | Fields | Answers |
|---|---|---|---|
| Top row | 6 **Cards** | Total Income, Net Expense, Net Savings, Savings Rate %, Breaches, Uncategorised % | Headline KPIs |
| Middle left (wide) | **Line chart** | X: `dim_date[month_short]`; Y: Total Income, Net Expense | Monthly spending trend (required) |
| Middle right | **Pie chart** | Legend: `dim_category[category_name]`; Values: Net Expense; Filter: category_type = EXPENSE; Top N = 6 by Net Expense | Category-wise split (required) |
| Bottom | **Column chart** | X: `month_short`; Y: Net Savings; line: Cumulative Savings (line and clustered column chart) | Savings by month |

Pie tip: limit to 6 slices (Top N filter) so labels stay readable; show "Category, percent" as
detail labels.

### Page 2 - Spending Breakdown (questions 1 and 5)

| Visual | Fields | Answers |
|---|---|---|
| **Matrix** with drill-down | Rows: Date Hierarchy (Year > Quarter > Month > Week > Day); Columns: category_name; Values: Net Expense | Drill from year to a single day (click the down-arrow icons) |
| **Bar chart** | Y: method_name; X: Net Expense | Payment-method mix |
| **Bar chart** | Y: account_name; X: Net Expense | Spend by account |
| **Column chart** | X: day_name; Y: Avg Daily Spend | Weekday pattern |
| **Bar chart** | Y: merchant; X: Net Expense; Top N = 10 | Top merchants |

### Page 3 - Budgets & Refunds (question 3)

| Visual | Fields | Answers |
|---|---|---|
| **Clustered bar** | Y: category_name; X: Budget Amount, Budgeted Net Spend | Budget vs actual |
| **Matrix (heatmap)** | Rows: category_name; Columns: month_short; Values: Budget Utilisation %. Conditional formatting -> Background colour -> rules: < 0.8 light blue, 0.8-1 grey, > 1 orange | Which category breached when |
| **Table** | `budget_alert`: alert_level, category_name, month_name, utilisation_pct, alert_message; sorted by utilisation_pct desc | Alerts created by PL/SQL |
| **Cards** | Breaches, Warnings, Total Refunds, Refund Rate %, Card Outstanding | Budget health and refunds |
| **Column chart** | X: category_name; Y: Total Refunds; Filter: txn_type = REFUND | Where refunds come from |

### Drill-through page - Category Detail
1. Add a new page named **Category Detail**.
2. Drag `dim_category[category_name]` into **Drill-through** in the Visualizations pane.
3. Add: Cards (Net Expense, Budget Utilisation %, Breaches); Line chart (month_short vs Net
   Expense and Budget Amount); Table (txn_datetime, merchant, txn_type, amount, payment method,
   category_source).
4. Use it: on any page right-click a category -> **Drill through -> Category Detail**. The back
   button (top left) returns to the source page.

### Formatting tips for readable colours
- Use the theme colours only: blue `#257de0` for actual / income, orange `#f47230` for budget or
  over-budget, grey for "Other" and Uncategorised. Never red/green together (colour-blind users).
- One axis per chart. Two measures with different scales go in two charts.
- Titles say the answer, e.g. "Personal Care breached its budget in 8 of 12 months".
- Turn on data labels on cards and bars; turn off gridlines except light horizontal ones.
- Keep every page to a maximum of 6-7 visuals; align them with **Format -> Align**.
- Add alt text (Format -> General -> Alt text) to each visual for accessibility.

### Save and export
**File -> Save as -> `powerbi/Expense_Dashboard.pbix`**. Export a PDF (**File -> Export -> PDF**)
and screenshots of each page to `powerbi/screenshots/` for the README and report.

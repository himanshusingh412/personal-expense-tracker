"""
04_analysis_charts.py
Step P9 (Analysis & charts) - computes the project KPIs on the cleaned data, saves them to
reports/kpis.json, draws 8 charts (PNG, with titles and axis labels) into reports/charts/
and writes insights + recommendations to reports/eda_insights.md.

Charts asked for by the prompt -> file
  monthly trend           01_monthly_income_vs_expense.png
  by category             02_net_spend_by_category.png  (+ 03 category x month heatmap)
  by "region"             07_payment_method_mix.png     (this project has no regions; the
                                                          comparable split is payment method/account)
  a problem area          04_budget_utilisation_heatmap.png (budget breaches)
  extra patterns          05 weekday, 06 week of month, 08 top merchants

ASSUMPTIONS (stated as the prompt asks)
  * Net expense = expenses - refunds. A refund counts in the month it is RECEIVED (cash basis),
    so a category can show negative net spend in a month (e.g. a trip refunded next month).
  * Transfers between own accounts (card bill, ATM, wallet top-up) are neither income nor expense.
  * "Discretionary" spend = everything except Rent, Utilities and Subscriptions (fixed costs).
  * Budget status: OK < 80%, WARNING 80-100% (exactly 100% is WARNING), BREACH > 100%.

The "# %%" markers split this script into notebook cells: src/05_build_notebook.py turns it
into notebooks/Analysis.ipynb, so the script and the notebook never disagree.

Input : data/clean/transactions_categorised.csv, data/clean/budgets_clean.csv, data/clean/accounts_clean.csv
Run from the project root:   python src/04_analysis_charts.py
"""
# %% [markdown]
# # Analysis - Personal Expense Tracker and Budget Dashboard (2025)
# **Business questions:** (1) Where does the money go? (2) Is spending rising or falling month by
# month? (3) Which budgets are breached, how often and by how much? (4) How much is saved, and is the
# savings rate improving? (5) Are there patterns by weekday, week of month, payment method or merchant?
#
# **Setup - what:** import the libraries, find the project folder and set one chart style.
# **Why:** every chart then looks the same and uses colour-blind-safe colours (blue / orange).

# %%
from pathlib import Path

import json

import matplotlib
matplotlib.use("Agg")                     # draw charts to files (no window needed)
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

try:                                      # works both as a script and inside the notebook
    ROOT = Path(__file__).resolve().parent.parent
except NameError:
    ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
CHARTS = ROOT / "reports/charts"
REPORTS = ROOT / "reports"
CHARTS.mkdir(parents=True, exist_ok=True)

# One consistent, colour-blind-safe style for every chart
BLUE, ORANGE, GREY, INK, INK2 = "#257de0", "#f47230", "#c8c8c8", "#191919", "#666666"
plt.rcParams.update({"figure.dpi": 110, "savefig.dpi": 150, "font.size": 10,
                     "axes.edgecolor": GREY, "axes.labelcolor": INK2, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": "#ececec", "grid.linewidth": 0.8,
                     "axes.axisbelow": True, "axes.titleweight": "bold", "axes.titlesize": 12})
inr = matplotlib.ticker.FuncFormatter(lambda v, _: f"₹{v/1000:,.0f}k" if abs(v) >= 1000 else f"₹{v:,.0f}")

try:                                      # inside Jupyter, also show each chart under its cell
    from IPython import get_ipython
    from IPython.display import Image, display
    IN_NOTEBOOK = get_ipython() is not None
except ImportError:
    IN_NOTEBOOK = False

def save(fig, name):
    fig.tight_layout()
    fig.savefig(CHARTS / name, bbox_inches="tight")
    plt.close(fig)
    if IN_NOTEBOOK:
        display(Image(filename=str(CHARTS / name)))
    else:
        print("saved", CHARTS / name)

# %% [markdown]
# ## 1. Load the clean data and build a "net spend" column
# **What:** read the categorised transactions and budgets; give every expense a + sign and every
# refund a - sign in a new `net` column.
# **Why:** refunds must reduce the spending of the same category in the month they are received,
# and transfers between the person's own accounts must not count as spending.

# %%
tx = pd.read_csv(ROOT / "data/clean/transactions_categorised.csv", parse_dates=["txn_date"])
budgets = pd.read_csv(ROOT / "data/clean/budgets_clean.csv")
spend = tx[tx.txn_type.isin(["EXPENSE", "REFUND"])].copy()
spend["net"] = np.where(spend.txn_type == "EXPENSE", spend.amount, -spend.amount)
income = tx[tx.txn_type == "INCOME"]
months = sorted(tx.txn_month.unique())
labels = [pd.Timestamp(m).strftime("%b") for m in months]
print(tx.txn_type.value_counts().to_string())

# %% [markdown]
# ## 2. Monthly trend - income, net expense, savings (business questions 2 and 4)
# **What:** total income and net expense per month, savings = income - net expense,
# savings rate and month-over-month change; plotted as two lines on ONE axis.
# **Why:** shows whether spending is rising and how much of each month's income is kept.

# %%
monthly = pd.DataFrame({"income": income.groupby("txn_month").amount.sum(),
                        "net_expense": spend.groupby("txn_month").net.sum()}).reindex(months).fillna(0)
monthly["savings"] = monthly.income - monthly.net_expense
monthly["savings_rate_pct"] = monthly.savings / monthly.income * 100
monthly["mom_expense_change_pct"] = monthly.net_expense.pct_change() * 100
print(monthly.round(1).to_string())

fig, ax = plt.subplots(figsize=(9, 4.2))
x = np.arange(len(months))
ax.plot(x, monthly.income, color=BLUE, lw=2, marker="o", ms=5)
ax.plot(x, monthly.net_expense, color=ORANGE, lw=2, marker="o", ms=5)
ax.text(x[-1] + 0.15, monthly.income.iloc[-1], "Income", color=INK, va="center")
ax.text(x[-1] + 0.15, monthly.net_expense.iloc[-1], "Net expense", color=INK, va="center")
ax.set_xticks(x, labels); ax.set_xlim(-0.4, len(x) + 0.9)
ax.yaxis.set_major_formatter(inr); ax.set_ylim(0, monthly.income.max() * 1.15)
ax.set_title("Monthly income vs net expense, 2025")
save(fig, "01_monthly_income_vs_expense.png")

# %% [markdown]
# ## 3. Where does the money go? Net spend by category (business question 1)
# **What:** net spend per category for the whole year, sorted, with each category's share.
# **Why:** a sorted bar chart compares 13 categories more accurately than a pie; the pie chart
# required by the brief is in the Power BI dashboard (top categories + "Other").

# %%
by_cat = spend.groupby("category_name").net.sum().sort_values()
fig, ax = plt.subplots(figsize=(8, 5))
colors = [GREY if c == "Uncategorised" else BLUE for c in by_cat.index]
bars = ax.barh(by_cat.index, by_cat.values, color=colors, height=0.65)
for b, v in zip(bars, by_cat.values):
    ax.text(v + by_cat.max() * 0.01, b.get_y() + b.get_height() / 2,
            f"₹{v:,.0f}  ({v / by_cat.sum() * 100:.1f}%)", va="center", color=INK2, fontsize=9)
ax.xaxis.set_major_formatter(inr); ax.grid(axis="y", visible=False)
ax.set_xlim(0, by_cat.max() * 1.28)
ax.set_title("Net spend by category, 2025 (grey = uncategorised)")
save(fig, "02_net_spend_by_category.png")

# %% [markdown]
# ## 4. Category x month heatmap
# **What:** net spend for every category in every month, darker = more money.
# **Why:** shows seasonality (Diwali shopping, travel months) that yearly totals hide.

# %%
pivot = spend.pivot_table(index="category_name", columns="txn_month", values="net", aggfunc="sum").fillna(0)
pivot = pivot.loc[by_cat.sort_values(ascending=False).index]
fig, ax = plt.subplots(figsize=(10, 5.2))
im = ax.imshow(pivot.values, cmap="Blues", aspect="auto")
ax.set_xticks(range(len(months)), labels); ax.set_yticks(range(len(pivot)), pivot.index)
ax.grid(False)
for i in range(pivot.shape[0]):
    for j in range(pivot.shape[1]):
        v = pivot.values[i, j]
        ax.text(j, i, f"{v/1000:.1f}k" if v else "-", ha="center", va="center", fontsize=7.5,
                color="white" if v > pivot.values.max() * 0.55 else INK)
fig.colorbar(im, ax=ax, format=inr, shrink=0.8)
ax.set_title("Net spend by category and month (₹)")
save(fig, "03_category_month_heatmap.png")

# %% [markdown]
# ## 5. Problem area - budget vs actual (business question 3)
# **What:** utilisation = net spend / budget x 100 for each of the 144 category-months;
# blue = under budget, grey = on budget, orange = over budget, "!" = breach (> 100%).
# **Why:** this is the same rule the PL/SQL package uses, so Python and Oracle can be compared.

# %%
actual = spend[spend.category_name != "Uncategorised"].groupby(["txn_month", "category_name"]).net.sum()
bva = budgets.rename(columns={"budget_month": "txn_month", "category": "category_name"}) \
             .set_index(["txn_month", "category_name"]).join(actual.rename("actual")).fillna(0).reset_index()
bva["utilisation_pct"] = bva.actual / bva.budget_amount * 100
bva["status"] = np.select([bva.utilisation_pct > 100, bva.utilisation_pct >= 80], ["BREACH", "WARNING"], "OK")
util = bva.pivot(index="category_name", columns="txn_month", values="utilisation_pct")
util = util.loc[util.mean(axis=1).sort_values(ascending=False).index]

from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
div = LinearSegmentedColormap.from_list("under_over", [BLUE, "#eeeeee", ORANGE])
fig, ax = plt.subplots(figsize=(10, 5.2))
im = ax.imshow(util.values, cmap=div, norm=TwoSlopeNorm(vmin=0, vcenter=100, vmax=max(200, util.values.max())), aspect="auto")
ax.set_xticks(range(len(months)), labels); ax.set_yticks(range(len(util)), util.index); ax.grid(False)
for i in range(util.shape[0]):
    for j in range(util.shape[1]):
        v = util.values[i, j]
        ax.text(j, i, f"{v:.0f}{'!' if v > 100 else ''}", ha="center", va="center", fontsize=7.5,
                color=INK, fontweight="bold" if v > 100 else "normal")
fig.colorbar(im, ax=ax, shrink=0.8, label="Budget utilisation %")
ax.set_title("Budget utilisation % (100 = on budget, ! = breach)")
save(fig, "04_budget_utilisation_heatmap.png")
print(bva.status.value_counts().to_string())

# %% [markdown]
# ## 6. Spending patterns (business question 5)
# **What:** discretionary spend per weekday (average per calendar day), per week of the month,
# by payment method, and the top 10 merchants.
# **Why:** finds habits that can be changed - e.g. food-delivery merchants or card-heavy shopping.

# %%
exp = tx[tx.txn_type == "EXPENSE"].copy()
exp["weekday"] = exp.txn_date.dt.day_name().str[:3]
order = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
disc = exp[~exp.category_name.isin(["Rent", "Utilities", "Subscriptions"])]   # discretionary only
days_in_year = pd.Series(pd.date_range("2025-01-01", "2025-12-31").day_name().str[:3]).value_counts()
wd = disc.groupby("weekday").amount.sum().reindex(order) / days_in_year.reindex(order)   # avg per calendar day
fig, ax = plt.subplots(figsize=(7, 3.8))
ax.bar(order, wd.values, color=[ORANGE if d in ("Sat", "Sun") else BLUE for d in order], width=0.6)
ax.yaxis.set_major_formatter(inr); ax.grid(axis="x", visible=False)
ax.set_title("Avg discretionary spend per day of week (orange = weekend)")
save(fig, "05_weekday_spend.png")

dom = disc.assign(b=pd.cut(disc.txn_date.dt.day, [0, 7, 14, 21, 31], labels=["1-7", "8-14", "15-21", "22-31"])) \
          .groupby("b", observed=False).amount.sum() / 12
fig, ax = plt.subplots(figsize=(6, 3.8))
ax.bar(dom.index.astype(str), dom.values, color=BLUE, width=0.55)
ax.yaxis.set_major_formatter(inr); ax.grid(axis="x", visible=False)
ax.set_xlabel("Day of month"); ax.set_title("Avg monthly discretionary spend by week of month")
save(fig, "06_day_of_month_spend.png")

pm = exp.groupby("payment_method").amount.sum().sort_values()
fig, ax = plt.subplots(figsize=(7, 3.6))
ax.barh(pm.index, pm.values, color=BLUE, height=0.6)
for i, v in enumerate(pm.values):
    ax.text(v + pm.max() * 0.01, i, f"{v / pm.sum() * 100:.1f}%", va="center", color=INK2, fontsize=9)
ax.xaxis.set_major_formatter(inr); ax.grid(axis="y", visible=False); ax.set_xlim(0, pm.max() * 1.15)
ax.set_title("Expense value by payment method")
save(fig, "07_payment_method_mix.png")

top_m = spend[spend.category_name != "Rent"].groupby("merchant").net.sum().nlargest(10).sort_values()
fig, ax = plt.subplots(figsize=(7, 4.2))
ax.barh(top_m.index, top_m.values, color=BLUE, height=0.6)
ax.xaxis.set_major_formatter(inr); ax.grid(axis="y", visible=False)
ax.set_title("Top 10 merchants by net spend (excluding rent)")
save(fig, "08_top_merchants.png")

# %% [markdown]
# ## 7. KPIs - saved to reports/kpis.json
# **What:** the headline numbers of the project in one machine-readable file.
# **Why:** the README, report and dashboard quote these exact numbers, and the tests compare
# them with Oracle - so every document uses the same, verified figures.

# %%
accounts = pd.read_csv(ROOT / "data/clean/accounts_clean.csv")
moves = tx.assign(signed=np.where(tx.dr_cr == "CR", tx.amount, -tx.amount)).groupby("account_name").signed.sum()
balances = (accounts.set_index("account_name").opening_balance + moves).fillna(accounts.set_index("account_name").opening_balance)
cc_outstanding = float(-min(balances.get("ICICI Credit Card", 0), 0))

tot_inc, tot_exp = income.amount.sum(), spend.net.sum()
gross = spend.loc[spend.txn_type == "EXPENSE", "amount"].sum()
refunds = spend.loc[spend.txn_type == "REFUND", "amount"].sum()
breaches = bva[bva.status == "BREACH"]
worst = breaches.groupby("category_name").size().sort_values(ascending=False)
disc_cat = by_cat.drop(["Rent", "Uncategorised"], errors="ignore")
kpis = {
    "period": "2025-01-01 to 2025-12-31", "currency": "INR",
    "transactions": {k: int(v) for k, v in tx.txn_type.value_counts().items()},
    "total_income": round(tot_inc, 2),
    "gross_expense": round(gross, 2),
    "total_refunds": round(refunds, 2),
    "net_expense": round(tot_exp, 2),
    "net_savings": round(tot_inc - tot_exp, 2),
    "savings_rate_pct": round((tot_inc - tot_exp) / tot_inc * 100, 2),
    "avg_monthly_net_expense": round(tot_exp / 12, 2),
    "avg_daily_net_expense": round(tot_exp / 365, 2),
    "highest_spend_month": pd.Timestamp(monthly.net_expense.idxmax()).strftime("%B"),
    "highest_spend_month_amount": round(monthly.net_expense.max(), 2),
    "lowest_spend_month": pd.Timestamp(monthly.net_expense.idxmin()).strftime("%B"),
    "lowest_spend_month_amount": round(monthly.net_expense.min(), 2),
    "largest_category": by_cat.idxmax(), "largest_category_share_pct": round(by_cat.max() / tot_exp * 100, 2),
    "top_discretionary_category": disc_cat.idxmax(), "top_discretionary_amount": round(disc_cat.max(), 2),
    "uncategorised_spend": round(by_cat.get("Uncategorised", 0), 2),
    "uncategorised_pct": round(by_cat.get("Uncategorised", 0) / tot_exp * 100, 2),
    "refund_count": int((spend.txn_type == "REFUND").sum()),
    "refund_rate_pct": round(refunds / gross * 100, 2),
    "budget_category_months": int(len(bva)),
    "budgets_breached": int((bva.status == "BREACH").sum()),
    "budgets_warning": int((bva.status == "WARNING").sum()),
    "most_breached_category": worst.index[0], "most_breached_category_months": int(worst.iloc[0]),
    "credit_card_outstanding": round(cc_outstanding, 2),
    "top_payment_method": pm.idxmax(), "top_payment_method_share_pct": round(pm.max() / pm.sum() * 100, 2),
    "monthly": [{"month": m, "income": round(r.income, 2), "net_expense": round(r.net_expense, 2),
                 "net_savings": round(r.savings, 2), "savings_rate_pct": round(r.savings_rate_pct, 2)}
                for m, r in monthly.iterrows()],
}
(REPORTS / "kpis.json").write_text(json.dumps(kpis, indent=2), encoding="utf-8")
print(json.dumps({k: v for k, v in kpis.items() if k != "monthly"}, indent=2))

# %% [markdown]
# ## 8. Insights and recommendations - saved to reports/eda_insights.md
# **What:** turn the numbers into plain-English findings and actions.
# **Why:** a dashboard shows *what* happened; recommendations say *what to do next*.
# Every sentence below is generated from the data, so it always quotes the real numbers.

# %%
big = disc.nlargest(1, "amount").iloc[0]
weekend_ratio = wd[["Sat", "Sun"]].mean() / wd[["Mon", "Tue", "Wed", "Thu", "Fri"]].mean()
worst_cat = worst.index[0]
worst_rows = bva[bva.category_name == worst_cat]
delivery = spend[spend.merchant.isin(["Swiggy", "Zomato"])].net.sum()
uncat_top = spend[spend.category_name == "Uncategorised"].groupby("merchant").net.sum().nlargest(3)
insights = [
    f"Total income Rs {tot_inc:,.0f}; net expense Rs {tot_exp:,.0f}; net savings Rs {tot_inc - tot_exp:,.0f} "
    f"(savings rate {(tot_inc - tot_exp) / tot_inc * 100:.1f}%).",
    f"Rent is the largest category ({by_cat['Rent'] / tot_exp * 100:.1f}% of spend); "
    f"top discretionary category is {disc_cat.idxmax()} (Rs {disc_cat.max():,.0f}).",
    f"Highest-spend month: {kpis['highest_spend_month']} (Rs {monthly.net_expense.max():,.0f}); "
    f"lowest: {kpis['lowest_spend_month']} (Rs {monthly.net_expense.min():,.0f}).",
    f"Best savings rate: {pd.Timestamp(monthly.savings_rate_pct.idxmax()).strftime('%B')} "
    f"({monthly.savings_rate_pct.max():.1f}%); worst: {pd.Timestamp(monthly.savings_rate_pct.idxmin()).strftime('%B')} "
    f"({monthly.savings_rate_pct.min():.1f}%).",
    f"{len(breaches)} of {len(bva)} category-months breached budget; most often: "
    + ", ".join(f"{c} ({n}x)" for c, n in worst.head(3).items()) + ".",
    f"Weekend days see {weekend_ratio:.2f}x the discretionary spend of weekdays (average per day).",
    f"Most-used payment method by value: {pm.idxmax()} ({pm.max() / pm.sum() * 100:.1f}%).",
    f"Refunds returned Rs {refunds:,.0f} ({kpis['refund_count']} refunds, {kpis['refund_rate_pct']}% of gross expense), "
    f"mostly in {spend[spend.txn_type == 'REFUND'].groupby('category_name').amount.sum().idxmax()}.",
    f"Uncategorised spend is Rs {kpis['uncategorised_spend']:,.0f} ({kpis['uncategorised_pct']}%) - small local vendors "
    f"and person-to-person UPI.",
    f"Largest single discretionary expense: Rs {big.amount:,.0f} at {big.merchant} on {big.txn_date:%d-%b} ({big.category_name}).",
]
recommendations = [
    f"{worst_cat} went over budget in {int(worst.iloc[0])} of 12 months (average spend Rs {worst_rows.actual.mean():,.0f} "
    f"vs budget Rs {worst_rows.budget_amount.mean():,.0f}). Either set a realistic budget of about "
    f"Rs {round(worst_rows.actual.mean(), -2):,.0f} or plan fewer visits.",
    f"Food delivery (Swiggy + Zomato) cost Rs {delivery:,.0f} this year; cutting it by one quarter would save about "
    f"Rs {delivery / 4:,.0f} a year.",
    f"Rs {kpis['uncategorised_spend']:,.0f} ({kpis['uncategorised_pct']}%) is uncategorised. Adding keyword rules for "
    f"{', '.join(uncat_top.index)} would cover Rs {uncat_top.sum():,.0f} of it.",
    f"The credit card had Rs {cc_outstanding:,.0f} outstanding on 31-Dec; pay the full statement amount before the due "
    f"date to avoid interest.",
    f"Savings rate ranged from {monthly.savings_rate_pct.min():.1f}% to {monthly.savings_rate_pct.max():.1f}%. Moving a "
    f"fixed amount to savings on salary day (e.g. Rs {round((tot_inc - tot_exp) / 12 * 0.8, -3):,.0f}) protects it "
    f"in expensive months.",
]
text = ("# Insights and Recommendations (generated by src/04_analysis_charts.py)\n\n## Insights\n\n"
        + "\n".join(f"{i}. {t}" for i, t in enumerate(insights, 1))
        + "\n\n## Recommendations\n\n" + "\n".join(f"{i}. {t}" for i, t in enumerate(recommendations, 1))
        + "\n\n## Monthly summary\n\n" + monthly.round(2).to_markdown() + "\n")
(REPORTS / "eda_insights.md").write_text(text, encoding="utf-8")
print(text)

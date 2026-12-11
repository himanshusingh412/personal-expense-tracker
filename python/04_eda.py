"""
04_eda.py
Phase 4 - Exploratory Data Analysis (EDA): answers the business questions from Phase 1
with numbers and charts.

The "# %%" markers split the script into cells. 06_build_notebook.py turns these cells
into notebooks/01_EDA.ipynb, so the script and the notebook always contain the same code.

Input : data/clean/transactions_categorised.csv, data/clean/budgets_clean.csv
Output: outputs/eda_charts/*.png, docs/reports/eda_insights.md

Run from the project root:   python python/04_eda.py
"""
# %% [markdown]
# # Exploratory Data Analysis - Personal Expense Tracker (2025)
# Business questions: where does the money go, is spending rising, which budgets break,
# how much is saved, and are there weekday / salary-cycle / payment-method patterns?

# %%
from pathlib import Path

import matplotlib
matplotlib.use("Agg")                     # draw charts to files (no window needed)
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

try:                                      # works both as a script and inside the notebook
    ROOT = Path(__file__).resolve().parent.parent
except NameError:
    ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
CHARTS = ROOT / "outputs/eda_charts"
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
# ## 1. Load data and build the "net spend" column
# Refunds reduce spending of the same category in the month they are received.
# Transfers between own accounts are neither income nor expense, so they are left out.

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
# ## 2. Monthly income, net expense and savings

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
# ## 3. Where does the money go? Net spend by category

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
# ## 5. Budget vs actual - utilisation % per category per month
# Utilisation = net spend / budget x 100. Above 100% = budget breached.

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
# ## 6. Spending patterns: weekday, day of month (salary cycle), payment method, merchants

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
# ## 7. Key insights (written to docs/reports/eda_insights.md)

# %%
tot_inc, tot_exp = income.amount.sum(), spend.net.sum()
breaches = bva[bva.status == "BREACH"]
worst = breaches.groupby("category_name").size().sort_values(ascending=False)
big = disc.nlargest(1, "amount").iloc[0]
weekend_ratio = wd[["Sat", "Sun"]].mean() / wd[["Mon", "Tue", "Wed", "Thu", "Fri"]].mean()
insights = [
    f"Total income Rs {tot_inc:,.0f}; net expense Rs {tot_exp:,.0f}; net savings Rs {tot_inc - tot_exp:,.0f} "
    f"(savings rate {(tot_inc - tot_exp) / tot_inc * 100:.1f}%).",
    f"Rent is the largest category ({by_cat['Rent'] / tot_exp * 100:.1f}% of spend); "
    f"top discretionary category is {by_cat.drop(['Rent', 'Uncategorised'], errors='ignore').idxmax()} "
    f"(Rs {by_cat.drop(['Rent', 'Uncategorised'], errors='ignore').max():,.0f}).",
    f"Highest-spend month: {pd.Timestamp(monthly.net_expense.idxmax()).strftime('%B')} "
    f"(Rs {monthly.net_expense.max():,.0f}); lowest: {pd.Timestamp(monthly.net_expense.idxmin()).strftime('%B')} "
    f"(Rs {monthly.net_expense.min():,.0f}).",
    f"Best savings rate: {pd.Timestamp(monthly.savings_rate_pct.idxmax()).strftime('%B')} "
    f"({monthly.savings_rate_pct.max():.1f}%); worst: {pd.Timestamp(monthly.savings_rate_pct.idxmin()).strftime('%B')} "
    f"({monthly.savings_rate_pct.min():.1f}%).",
    f"{len(breaches)} of {len(bva)} category-months breached budget; most often: "
    + ", ".join(f"{c} ({n}x)" for c, n in worst.head(3).items()) + ".",
    f"Weekend days see {weekend_ratio:.2f}x the discretionary spend of weekdays (average per day).",
    f"Most-used payment method by value: {pm.idxmax()} ({pm.max() / pm.sum() * 100:.1f}%).",
    f"Refunds returned Rs {-spend[spend.txn_type == 'REFUND'].net.sum():,.0f} "
    f"({(spend.txn_type == 'REFUND').sum()} refunds), mostly in "
    f"{spend[spend.txn_type == 'REFUND'].groupby('category_name').amount.sum().idxmax()}.",
    f"Uncategorised spend is Rs {by_cat.get('Uncategorised', 0):,.0f} "
    f"({by_cat.get('Uncategorised', 0) / tot_exp * 100:.1f}%) - small local vendors and person-to-person UPI.",
    f"Largest single discretionary expense: Rs {big.amount:,.0f} at {big.merchant} on {big.txn_date:%d-%b} ({big.category_name}).",
]
(ROOT / "docs/reports").mkdir(parents=True, exist_ok=True)
(ROOT / "docs/reports/eda_insights.md").write_text(
    "# EDA Insights (Python)\n\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(insights, 1))
    + "\n\n## Monthly summary\n\n" + monthly.round(2).to_markdown() + "\n", encoding="utf-8")
print("\n".join(f"{i}. {s}" for i, s in enumerate(insights, 1)))

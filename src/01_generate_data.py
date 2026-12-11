"""
01_generate_data.py
Step P4 (Dataset) - Generates a realistic, deliberately messy personal-finance dataset
(1 Jan 2025 - 31 Dec 2025, Indian Rupees) for one person with 5 accounts.

Why generate data instead of downloading it?
  Real bank data is private, and public "expense" datasets rarely contain refunds,
  transfers, budgets and month-end edge cases together. Generating it lets us
  (a) control every edge case the project must handle, and
  (b) keep an ANSWER KEY (the true monthly totals) to prove our cleaning is correct.

Outputs
  data/raw/raw_transactions.csv           messy transaction log  -> cleaned by src/02_clean_data.py
  data/raw/budgets.csv                    monthly budget per expense category
  data/raw/accounts.csv                   bank / card / wallet / cash accounts
  data/reference/bank_control_totals.csv  TRUE monthly totals (like a bank statement summary)
  data/reference/injected_issues_log.csv  every problem deliberately injected (answer key)

Run from the project root:
  source .venv/bin/activate
  python src/01_generate_data.py
"""
from datetime import date, datetime, timedelta
import calendar
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent          # project root folder
RAW = ROOT / "data" / "raw"
REF = ROOT / "data" / "reference"
YEAR = 2025
SEED = int(__import__("os").environ.get("DATA_SEED", 314))  # fixed seed -> same data every run
rng = np.random.default_rng(SEED)

# --------------------------------------------------------------------------------------
# 1. Master data
# --------------------------------------------------------------------------------------
ACCOUNTS = pd.DataFrame([
    # account_name,        bank_name,     account_type,  opening_balance (01-Jan-2025)
    ("HDFC Savings",       "HDFC Bank",   "SAVINGS",     45000.00),
    ("SBI Savings",        "SBI",         "SAVINGS",     80000.00),
    ("ICICI Credit Card",  "ICICI Bank",  "CREDIT_CARD", 0.00),
    ("Paytm Wallet",       "Paytm",       "WALLET",      500.00),
    ("Cash",               "-",           "CASH",        2000.00),
], columns=["account_name", "bank_name", "account_type", "opening_balance"])

# Which account a payment method draws money from
def account_for(method: str) -> str:
    if method == "Credit Card":
        return "ICICI Credit Card"
    if method == "Wallet":
        return "Paytm Wallet"
    if method == "Cash":
        return "Cash"
    return "HDFC Savings" if rng.random() < 0.8 else "SBI Savings"   # UPI / Debit Card / Net Banking

# Variable expense categories: merchants, amount range per transaction, average count per month,
# payment-method mix, and the different ways the person typed the category by hand.
EXPENSE_PROFILE = {
    "Food & Dining": dict(merchants=["Swiggy", "Zomato", "Starbucks", "Haldiram's", "Domino's", "Chai Point", "McDonald's"],
                          rng=(120, 650), per_month=14,
                          methods={"UPI": .5, "Credit Card": .3, "Wallet": .1, "Debit Card": .1},
                          tags=["Food & Dining", "food", "FOOD", "Food and Dining", "dining"]),
    "Groceries":     dict(merchants=["BigBasket", "Blinkit", "DMart", "Zepto", "Reliance Fresh"],
                          rng=(250, 1100), per_month=7,
                          methods={"UPI": .6, "Debit Card": .2, "Credit Card": .2},
                          tags=["Groceries", "grocery", "GROCERIES", "Grocery"]),
    "Transport":     dict(merchants=["Uber", "Ola", "Rapido", "Delhi Metro", "Indian Oil"],
                          rng=(40, 450), per_month=12,
                          methods={"UPI": .6, "Wallet": .2, "Cash": .2},
                          tags=["Transport", "travel local", "transport", "Cab"]),
    "Shopping":      dict(merchants=["Amazon", "Flipkart", "Myntra", "Ajio", "Decathlon", "Croma"],
                          rng=(400, 3500), per_month=3,
                          methods={"Credit Card": .7, "UPI": .2, "Debit Card": .1},
                          tags=["Shopping", "shopping", "SHOPPING"]),
    "Entertainment": dict(merchants=["BookMyShow", "PVR Cinemas", "Smaaash"],
                          rng=(200, 900), per_month=2,
                          methods={"UPI": .5, "Credit Card": .5},
                          tags=["Entertainment", "movies", "entertainment"]),
    "Health":        dict(merchants=["Apollo Pharmacy", "Tata 1mg", "Practo"],
                          rng=(150, 1500), per_month=1.5,
                          methods={"UPI": .6, "Debit Card": .2, "Cash": .2},
                          tags=["Health", "medical", "Medicine"]),
    "Education":     dict(merchants=["Udemy", "Coursera", "Unacademy"],
                          rng=(399, 3000), per_month=0.6,
                          methods={"Credit Card": .6, "UPI": .4},
                          tags=["Education", "course", "education"]),
    "Personal Care": dict(merchants=["Urban Company", "Lakme Salon", "Nykaa"],
                          rng=(200, 1500), per_month=1.5,
                          methods={"UPI": .6, "Credit Card": .4},
                          tags=["Personal Care", "salon", "personal care"]),
    "Travel":        dict(merchants=["IRCTC", "MakeMyTrip", "IndiGo", "redBus"],
                          rng=(500, 6000), per_month=0.3,
                          methods={"Credit Card": .6, "UPI": .4},
                          tags=["Travel", "trip", "travel"]),
}
# Seasonal multipliers on the number of transactions (Diwali shopping, holidays, December parties)
SEASON = {"Shopping": {10: 2.0, 11: 1.8, 12: 1.2},
          "Food & Dining": {10: 1.15, 12: 1.3},
          "Travel": {5: 8.0, 10: 7.0, 12: 6.0}}

# Merchants the categoriser will NOT recognise -> must end up as "Uncategorised"
UNKNOWN_MERCHANTS = ["Sharma General Store", "Ramesh Kumar", "UPI-9810452231@ybl", "Gupta Traders",
                     "Local Vendor", "UPI-7042118890@paytm", "Shiv Shakti Enterprises"]

FIXED_BUDGET = {"Food & Dining": 7000, "Groceries": 5500, "Rent": 15000, "Utilities": 3500,
                "Transport": 3500, "Shopping": 6000, "Entertainment": 1500, "Health": 1500,
                "Education": 2000, "Subscriptions": 1000, "Travel": 4000, "Personal Care": 1200}

# --------------------------------------------------------------------------------------
# 2. Helpers
# --------------------------------------------------------------------------------------
records = []                      # the TRUE transactions (clean answer key)
transfer_no = 0

def rand_time(day: date, start_hour=7, end_hour=23) -> datetime:
    """Random time on a given day between start_hour:00 and end_hour:59."""
    h = int(rng.integers(start_hour, end_hour + 1))
    return datetime(day.year, day.month, day.day, h, int(rng.integers(0, 60)), int(rng.integers(0, 60)))

def rand_day(month: int) -> date:
    return date(YEAR, month, int(rng.integers(1, calendar.monthrange(YEAR, month)[1] + 1)))

def pick(weights: dict) -> str:
    keys = list(weights)
    return str(rng.choice(keys, p=np.array(list(weights.values())) / sum(weights.values())))

def add(dt, account, txn_type, dr_cr, amount, category, merchant, description, method,
        original=None, transfer_ref=None, tag=None):
    records.append(dict(dt=dt, account_name=account, txn_type=txn_type, dr_cr=dr_cr,
                        amount=round(float(amount), 2), true_category=category, merchant=merchant,
                        description=description, payment_method=method,
                        original_key=original, transfer_ref=transfer_ref, tag=tag, key=len(records)))
    return len(records) - 1

def add_expense(dt, category, merchant, amount, method, description=None):
    prof = EXPENSE_PROFILE.get(category)
    # the person tagged ~60% of expenses by hand, with inconsistent spelling
    tag = None
    if prof and rng.random() < 0.6:
        tag = str(rng.choice(prof["tags"]))
    elif category in ("Rent", "Utilities", "Subscriptions") and rng.random() < 0.8:
        tag = category
    elif category == "Uncategorised" and rng.random() < 0.3:
        tag = str(rng.choice(["Misc", "others", "misc"]))
    return add(dt, account_for(method), "EXPENSE", "DR", amount, category, merchant,
               description or f"{merchant} payment", method, tag=tag)

def add_transfer(dt, from_acc, to_acc, amount, description, method="Net Banking"):
    """A transfer is TWO rows sharing one transfer_ref: money out of one account, into another."""
    global transfer_no
    transfer_no += 1
    ref = f"TRF-{YEAR}-{transfer_no:04d}"
    add(dt, from_acc, "TRANSFER", "DR", amount, "Account Transfer", to_acc, description, method, transfer_ref=ref)
    add(dt, to_acc, "TRANSFER", "CR", amount, "Account Transfer", from_acc, description, method, transfer_ref=ref)

def last_working_day(month: int) -> date:
    d = date(YEAR, month, calendar.monthrange(YEAR, month)[1])
    while d.weekday() >= 5:            # 5 = Saturday, 6 = Sunday
        d -= timedelta(days=1)
    return d

# --------------------------------------------------------------------------------------
# 3. Generate the true transactions month by month
# --------------------------------------------------------------------------------------
cc_spend = {}                                   # credit-card net spend per month (for bill payment)
for m in range(1, 13):
    mname = calendar.month_abbr[m]
    last_day = calendar.monthrange(YEAR, m)[1]

    # ---- Income ----
    salary = 68000 if m < 4 else 74000          # appraisal hike from April
    add(datetime.combine(last_working_day(m), datetime.min.time()).replace(hour=9, minute=30),
        "HDFC Savings", "INCOME", "CR", salary, "Salary", "Infosys Ltd", f"Salary credit {mname} {YEAR}",
        "Net Banking", tag="Salary")
    if rng.random() < 0.35:
        add(rand_time(rand_day(m), 10, 20), "SBI Savings", "INCOME", "CR", rng.integers(5, 16) * 1000,
            "Freelance", "Upwork", "Freelance project payment", "Net Banking",
            tag=str(rng.choice(["Freelance", "freelance income", None])))
    if m in (3, 6, 9, 12):                      # quarterly interest posted at 23:58 on the last day
        add(datetime(YEAR, m, last_day, 23, 58, 0), "SBI Savings", "INCOME", "CR",
            round(rng.uniform(300, 600), 2), "Interest", "SBI", "Savings account interest", "Net Banking")

    # ---- Fixed expenses ----
    add_expense(datetime(YEAR, m, 3, 10, 15, 0), "Rent", "Mr. R.K. Verma", 15000, "Net Banking",
                f"House rent {mname} {YEAR}")
    elec = rng.uniform(2200, 3300) if m in (5, 6, 7, 8) else rng.uniform(1100, 1900)   # summer AC bills
    add_expense(rand_time(date(YEAR, m, 8)), "Utilities", "UPPCL", elec, "UPI", "Electricity bill")
    add_expense(rand_time(date(YEAR, m, 12)), "Utilities", "Airtel Xstream", 799, "UPI", "Broadband bill")
    add_expense(rand_time(date(YEAR, m, 20)), "Utilities", "Jio Recharge", 349, "UPI", "Mobile recharge")
    for merchant, amt, d in (("Netflix", 649, 5), ("Spotify", 119, 9), ("YouTube Premium", 129, 15)):
        add_expense(datetime(YEAR, m, d, 6, 0, 0), "Subscriptions", merchant, amt, "Credit Card",
                    f"{merchant} subscription")

    # ---- Variable expenses ----
    for cat, prof in EXPENSE_PROFILE.items():
        n = rng.poisson(prof["per_month"] * SEASON.get(cat, {}).get(m, 1.0))
        for _ in range(n):
            lo, hi = prof["rng"]
            add_expense(rand_time(rand_day(m), 8, 23), cat, str(rng.choice(prof["merchants"])),
                        rng.uniform(lo, hi), pick(prof["methods"]))
    for _ in range(rng.poisson(5)):
        add_expense(rand_time(rand_day(m), 8, 22), "Uncategorised", str(rng.choice(UNKNOWN_MERCHANTS)),
                    rng.uniform(50, 800), pick({"UPI": .7, "Cash": .3}), "UPI payment")

    # ---- Month-end boundary transactions (late-night orders either side of midnight) ----
    add_expense(datetime(YEAR, m, last_day, 23, int(rng.integers(40, 60)), int(rng.integers(0, 60))),
                "Food & Dining", "Swiggy", rng.uniform(250, 600), "UPI", "Late night order")
    add_expense(datetime(YEAR, m, 1, 0, int(rng.integers(1, 25)), int(rng.integers(0, 60))),
                "Food & Dining", "Zomato", rng.uniform(250, 600), "UPI", "Late night order")

    # ---- Transfers between own accounts (NOT income, NOT expense) ----
    add_transfer(datetime(YEAR, m, 2, 9, 0, 0), "HDFC Savings", "SBI Savings", 10000, "Monthly savings transfer")
    add_transfer(rand_time(date(YEAR, m, int(rng.integers(1, 11)))), "HDFC Savings", "Paytm Wallet", 1500,
                 "Wallet top-up", "UPI")
    add_transfer(rand_time(date(YEAR, m, int(rng.integers(1, 28))), 9, 21), "HDFC Savings", "Cash", 2000,
                 "ATM cash withdrawal", "Debit Card")

# ---- Refunds: some purchases are cancelled / returned (same category, same account) ----
purchases = [r for r in records if r["txn_type"] == "EXPENSE"]
for p in purchases:
    prob = {"Shopping": .25, "Travel": .30, "Food & Dining": .03}.get(p["true_category"], 0)
    if rng.random() < prob:
        refund_dt = p["dt"] + timedelta(days=int(rng.integers(2, 13)), hours=int(rng.integers(1, 9)))
        if refund_dt.year != YEAR:
            continue                                         # refund falls in 2026 -> out of scope
        share = 1.0 if rng.random() < 0.7 else rng.uniform(0.4, 0.9)   # 30% are partial refunds
        add(refund_dt, p["account_name"], "REFUND", "CR", p["amount"] * share, p["true_category"],
            p["merchant"], "Refund - order cancelled" if share == 1 else "Partial refund",
            p["payment_method"], original=p["key"])
# one refund whose original purchase reference was lost (orphan refund)
add(datetime(YEAR, 7, 14, 16, 20, 5), "ICICI Credit Card", "REFUND", "CR", 1299.00, "Shopping",
    "Myntra", "Refund received", "Credit Card")

# ---- Credit-card bill: on the 5th, pay the previous month's net card spend from HDFC ----
df_tmp = pd.DataFrame(records)
df_tmp["month"] = df_tmp["dt"].dt.month
cc = df_tmp[(df_tmp.account_name == "ICICI Credit Card") & df_tmp.txn_type.isin(["EXPENSE", "REFUND"])]
cc = cc.assign(signed=np.where(cc.txn_type == "EXPENSE", cc.amount, -cc.amount)).groupby("month")["signed"].sum()
for m in range(2, 13):                                     # Dec bill is paid in Jan 2026 -> stays outstanding
    if cc.get(m - 1, 0) > 0:
        add_transfer(datetime(YEAR, m, 5, 11, 30, 0), "HDFC Savings", "ICICI Credit Card",
                     round(cc[m - 1], 2), f"Credit card bill payment {calendar.month_abbr[m - 1]}")

# --------------------------------------------------------------------------------------
# 4. Assign transaction IDs in date order and build the TRUE table
# --------------------------------------------------------------------------------------
true = pd.DataFrame(records).sort_values(["dt", "key"]).reset_index(drop=True)
true["txn_id"] = [f"TXN{i:06d}" for i in range(1, len(true) + 1)]
key_to_id = dict(zip(true["key"], true["txn_id"]))
true["original_txn_id"] = true["original_key"].map(lambda k: key_to_id.get(k) if pd.notna(k) else None)

# Control totals = what a bank statement summary would show (the answer key for reconciliation)
true["month"] = true["dt"].dt.strftime("%Y-%m")
def total(t):
    return lambda g: round(g.loc[g.txn_type == t, "amount"].sum(), 2)
ctl = true.groupby("month").apply(lambda g: pd.Series({
    "txn_count": len(g),
    "total_income": total("INCOME")(g),
    "total_expense": total("EXPENSE")(g),
    "total_refunds": total("REFUND")(g),
    "total_transfers_out": round(g.loc[(g.txn_type == "TRANSFER") & (g.dr_cr == "DR"), "amount"].sum(), 2),
}), include_groups=False).reset_index()
ctl["net_expense"] = (ctl.total_expense - ctl.total_refunds).round(2)
ctl["net_savings"] = (ctl.total_income - ctl.net_expense).round(2)
ctl["txn_count"] = ctl["txn_count"].astype(int)

# --------------------------------------------------------------------------------------
# 5. Make it messy (like a real export) and log every injected issue
# --------------------------------------------------------------------------------------
issues = []
def log(issue, txn_id, detail):
    issues.append(dict(issue_type=issue, txn_id=txn_id, detail=detail))

raw = pd.DataFrame({
    "txn_id": true.txn_id,
    "txn_date": true.dt.dt.strftime("%Y-%m-%d %H:%M:%S"),
    "account": true.account_name,
    "txn_type": true.txn_type,
    "dr_cr": true.dr_cr,
    "amount": true.amount.map(lambda a: f"{a:.2f}"),
    "category": true.tag,
    "merchant": true.merchant,
    "description": true.description,
    "payment_method": true.payment_method,
    "original_txn_id": true.original_txn_id,
    "transfer_ref": true.transfer_ref,
})
n = len(raw)
def sample(k, mask=None):
    pool = raw.index if mask is None else raw.index[mask]
    return rng.choice(pool, size=k, replace=False)

# (a) 8% of dates exported in Indian format DD/MM/YYYY HH:MM:SS
for i in sample(int(n * .08)):
    raw.loc[i, "txn_date"] = true.loc[i, "dt"].strftime("%d/%m/%Y %H:%M:%S")
    log("MIXED_DATE_FORMAT", raw.loc[i, "txn_id"], raw.loc[i, "txn_date"])
# (b) amounts with thousands separators
for i in sample(40, true.amount >= 1000):
    raw.loc[i, "amount"] = f"{true.loc[i, 'amount']:,.2f}"
    log("AMOUNT_WITH_COMMA", raw.loc[i, "txn_id"], raw.loc[i, "amount"])
# (c) sign errors: expense typed as a negative number
for i in sample(8, raw.txn_type == "EXPENSE"):
    raw.loc[i, "amount"] = f"-{true.loc[i, 'amount']:.2f}"
    log("NEGATIVE_AMOUNT", raw.loc[i, "txn_id"], raw.loc[i, "amount"])
# (d) inconsistent text case / whitespace
for i in sample(int(n * .10)):
    raw.loc[i, "txn_type"] = str(rng.choice([raw.loc[i, "txn_type"].lower(), raw.loc[i, "txn_type"].title(),
                                             f" {raw.loc[i, 'txn_type']} "]))
    log("TXN_TYPE_FORMAT", raw.loc[i, "txn_id"], repr(raw.loc[i, "txn_type"]))
for i in sample(int(n * .08)):
    raw.loc[i, "payment_method"] = str(rng.choice([raw.loc[i, "payment_method"].lower(),
                                                   raw.loc[i, "payment_method"].upper() + " "]))
    log("PAYMENT_METHOD_FORMAT", raw.loc[i, "txn_id"], repr(raw.loc[i, "payment_method"]))
for i in sample(int(n * .10)):
    raw.loc[i, "merchant"] = str(rng.choice([raw.loc[i, "merchant"].upper(), f"  {raw.loc[i, 'merchant']}",
                                             raw.loc[i, "merchant"].lower()]))
    log("MERCHANT_FORMAT", raw.loc[i, "txn_id"], repr(raw.loc[i, "merchant"]))
# (e) missing payment method
for i in sample(10, raw.txn_type.str.strip().str.upper() == "EXPENSE"):
    raw.loc[i, "payment_method"] = None
    log("MISSING_PAYMENT_METHOD", raw.loc[i, "txn_id"], "blank")

# (f) junk rows that must be REJECTED (not real transactions)
next_id = n + 1
def junk(issue, **kw):
    global next_id
    row = dict(txn_id=f"TXN{next_id:06d}", txn_date="2025-06-15 14:20:00", account="HDFC Savings",
               txn_type="EXPENSE", dr_cr="DR", amount="450.00", category=None, merchant="Swiggy",
               description="Swiggy payment", payment_method="UPI", original_txn_id=None, transfer_ref=None)
    row.update(kw)
    next_id += 1
    log(issue, row["txn_id"], kw)
    return row
junk_rows = [
    junk("MISSING_AMOUNT", amount=None, txn_date="2025-02-11 13:05:00"),
    junk("MISSING_AMOUNT", amount=None, txn_date="2025-05-21 19:40:00", merchant="Blinkit"),
    junk("MISSING_AMOUNT", amount="", txn_date="2025-08-02 08:15:00", merchant="Uber"),
    junk("MISSING_AMOUNT", amount=None, txn_date="2025-09-17 21:10:00", merchant="Zomato"),
    junk("MISSING_AMOUNT", amount=None, txn_date="2025-11-29 12:00:00", merchant="Amazon"),
    junk("ZERO_AMOUNT", amount="0.00", txn_date="2025-03-09 10:10:00"),
    junk("ZERO_AMOUNT", amount="0", txn_date="2025-07-23 18:45:00", merchant="Ola"),
    junk("ZERO_AMOUNT", amount="0.00", txn_date="2025-10-04 16:30:00", merchant="DMart"),
    junk("INVALID_DATE", txn_date="2025-02-29 14:10:00"),            # 2025 is not a leap year
    junk("INVALID_DATE", txn_date="2025-04-31 09:00:00"),            # April has 30 days
    junk("INVALID_DATE", txn_date="31/13/2025 10:00:00"),               # month 13
    junk("INVALID_DATE", txn_date="not available"),
    junk("OUT_OF_PERIOD", txn_date="2024-12-31 22:15:00"),           # previous year
    junk("OUT_OF_PERIOD", txn_date="2026-01-01 00:05:00", merchant="Zomato"),   # next year
    junk("OUT_OF_PERIOD", txn_date="2026-01-02 11:30:00", merchant="Amazon", amount="1899.00"),
    junk("TEST_ENTRY", amount="1.00", merchant="TEST", description="test entry please ignore"),
    junk("TEST_ENTRY", amount="1.00", merchant="test", description="TEST - ignore", txn_date="2025-01-01 00:00:01"),
]
# (g) exact duplicate rows (same transaction exported twice)
dup_idx = sample(20)
for i in dup_idx:
    log("DUPLICATE_ROW", raw.loc[i, "txn_id"], "exact copy")
raw = pd.concat([raw, pd.DataFrame(junk_rows), raw.loc[dup_idx]], ignore_index=True)
raw = raw.sample(frac=1, random_state=7).reset_index(drop=True)    # exports are not sorted

# --------------------------------------------------------------------------------------
# 6. Budgets (one row per category per month) - with one accidental duplicate
# --------------------------------------------------------------------------------------
bud = []
for m in range(1, 13):
    for cat, amt in FIXED_BUDGET.items():
        if cat == "Shopping" and m in (10, 11):
            amt = 9000                                   # Diwali budget raised
        if cat == "Travel" and m in (5, 10, 12):
            amt = 12000                                  # planned trips
        bud.append(dict(budget_month=f"{YEAR}-{m:02d}", category=cat, budget_amount=float(amt)))
budgets = pd.DataFrame(bud)
budgets = pd.concat([budgets, budgets[(budgets.budget_month == "2025-02") & (budgets.category == "Groceries")]],
                    ignore_index=True)
log("DUPLICATE_BUDGET", "-", "2025-02 Groceries appears twice in budgets.csv")

# --------------------------------------------------------------------------------------
# 7. Save
# --------------------------------------------------------------------------------------
RAW.mkdir(parents=True, exist_ok=True)
REF.mkdir(parents=True, exist_ok=True)
raw.to_csv(RAW / "raw_transactions.csv", index=False)
budgets.to_csv(RAW / "budgets.csv", index=False)
ACCOUNTS.to_csv(RAW / "accounts.csv", index=False)
ctl.to_csv(REF / "bank_control_totals.csv", index=False)
pd.DataFrame(issues).to_csv(REF / "injected_issues_log.csv", index=False)

print(f"True transactions      : {len(true):,}")
print(f"Rows in raw file       : {len(raw):,}  (incl. {len(junk_rows)} junk + {len(dup_idx)} duplicates)")
print(f"  by type              : {true.txn_type.value_counts().to_dict()}")
print(f"Budget rows            : {len(budgets)}")
print(f"Injected issues logged : {len(issues)}")
print("\nBank control totals (answer key):")
print(ctl.to_string(index=False))

"""
categorise.py
Step P6 (Cleaning, part 2) - Gives every clean transaction exactly one category.

Decision order for each row (the first rule that applies wins)
  TRANSFER  -> "Account Transfer"                                   source = SYSTEM
  REFUND    -> category of the ORIGINAL purchase it refunds         source = REFUND_ORIGINAL
               (orphan refund with no link -> keyword rules below)
  EXPENSE / INCOME:
    1. the person's own hand-typed tag, standardised via category_tag_map.csv   source = MANUAL
    2. keyword rules on merchant + description (category_rules.csv)           source = RULE
    3. nothing matched -> "Uncategorised" (expense) / "Other Income" (income) source = DEFAULT

Why keep "Uncategorised" as a real category instead of leaving it blank or dropping the row?
  Because the money was really spent: dropping it would break the monthly totals,
  and a NULL category would silently disappear from GROUP BY reports and the pie chart.

Inputs : data/clean/transactions_clean.csv, data/reference/categories.csv,
         data/reference/category_rules.csv, data/reference/category_tag_map.csv
Outputs: data/clean/transactions_categorised.csv, reports/categorisation_report.md

Called automatically at the end of src/02_clean_data.py (can also run alone: python src/categorise.py)
"""
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CLEAN, REF, REPORTS = ROOT / "data/clean", ROOT / "data/reference", ROOT / "reports"

tx = pd.read_csv(CLEAN / "transactions_clean.csv", dtype={"category_raw": str})
categories = pd.read_csv(REF / "categories.csv")
rules = pd.read_csv(REF / "category_rules.csv").sort_values(["priority", "keyword"])
tag_map = dict(pd.read_csv(REF / "category_tag_map.csv").values)          # {"food": "Food & Dining", ...}
cat_type = dict(zip(categories.category_name, categories.category_type))   # {"Food & Dining": "EXPENSE", ...}

# Compile each keyword once as a whole-word, case-insensitive pattern.
# \b = word boundary, so "ola" matches "Ola" but not "Coca-Cola" or "Lakme Salon".
compiled = [(re.compile(rf"\b{re.escape(k)}\b", re.IGNORECASE), c, a)
            for k, c, a in rules[["keyword", "category", "applies_to"]].itertuples(index=False)]

def rule_category(text: str, applies_to: str):
    """Return the category of the first keyword rule that matches, or None."""
    for pattern, category, rule_type in compiled:
        if rule_type == applies_to and pattern.search(text):
            return category
    return None

# --- step 1: standardise the hand-typed tags ---------------------------------------------
tag_lower = tx["category_raw"].str.strip().str.lower()
tx["tag_std"] = tag_lower.map(tag_map)
unknown_tags = tx.loc[tag_lower.notna() & tx["tag_std"].isna(), "category_raw"].value_counts()

# --- step 2: keyword rules (computed for every row, so we can also measure agreement) -----
text = (tx["merchant"].fillna("") + " " + tx["description"].fillna(""))
rule_type = tx["txn_type"].replace({"REFUND": "EXPENSE"})                  # refunds use expense rules
tx["rule_cat"] = [rule_category(t, rt) for t, rt in zip(text, rule_type)]

# --- step 3: decide the final category ----------------------------------------------------
final, source = [], []
for row in tx.itertuples(index=False):
    if row.txn_type == "TRANSFER":
        final.append("Account Transfer"); source.append("SYSTEM")
    elif row.txn_type == "REFUND":
        final.append(None); source.append("REFUND_ORIGINAL")              # filled in step 4
    elif pd.notna(row.tag_std) and cat_type.get(row.tag_std) == row.txn_type:
        final.append(row.tag_std); source.append("MANUAL")
    elif pd.notna(row.rule_cat):
        final.append(row.rule_cat); source.append("RULE")
    else:
        final.append("Uncategorised" if row.txn_type == "EXPENSE" else "Other Income"); source.append("DEFAULT")
tx["category_name"], tx["category_source"] = final, source

# --- step 4: refunds inherit the category of the purchase they refund ----------------------
orig_cat = dict(zip(tx["txn_id"], tx["category_name"]))
is_refund = tx["txn_type"] == "REFUND"
tx.loc[is_refund, "category_name"] = tx.loc[is_refund, "original_txn_id"].map(orig_cat)
orphan = is_refund & tx["category_name"].isna()                            # no (valid) original
tx.loc[orphan, "category_name"] = tx.loc[orphan, "rule_cat"].fillna("Uncategorised")
tx.loc[orphan, "category_source"] = np.where(tx.loc[orphan, "rule_cat"].notna(), "RULE", "DEFAULT")

# --- step 5: validation --------------------------------------------------------------------
assert tx["category_name"].notna().all(), "Every row must have a category"
assert tx["category_name"].isin(categories.category_name).all(), "Unknown category produced"
expected_type = tx["txn_type"].replace({"REFUND": "EXPENSE"})
assert (tx["category_name"].map(cat_type) == expected_type).all(), "Category type does not match txn_type"

# agreement: where the person tagged a row AND a rule matched, do they agree?
both = tx[(tx.category_source == "MANUAL") & tx.rule_cat.notna() & (tx.tag_std != "Uncategorised")]
agreement = (both.tag_std == both.rule_cat).mean() * 100

# --- step 6: save ---------------------------------------------------------------------------
out_cols = ["txn_id", "txn_date", "txn_month", "account_name", "txn_type", "dr_cr", "amount",
            "category_name", "category_source", "category_raw", "merchant", "description",
            "payment_method", "original_txn_id", "transfer_ref", "sign_corrected"]
tx[out_cols].to_csv(CLEAN / "transactions_categorised.csv", index=False)

spend = tx[tx.txn_type.isin(["EXPENSE", "REFUND"])].assign(
    net=lambda d: np.where(d.txn_type == "EXPENSE", d.amount, -d.amount))
uncat = spend[spend.category_name == "Uncategorised"]
by_source = tx.groupby(["txn_type", "category_source"]).size().unstack(fill_value=0)

lines = ["# Categorisation Report - Phase 4", "",
         "## 1. How each row got its category", "", by_source.to_markdown(), "",
         f"## 2. Uncategorised expenses", "",
         f"- Rows: {int((uncat.txn_type == 'EXPENSE').sum())} | Net amount: Rs {uncat.net.sum():,.2f} "
         f"| Share of net spend: {uncat.net.sum() / spend.net.sum() * 100:.2f}%",
         f"- Merchants: {', '.join(sorted(uncat.merchant.unique()))}",
         "- These stay in every total under the category `Uncategorised`; they have no budget.", "",
         "## 3. Quality of the keyword rules", "",
         f"- Rows the person tagged by hand AND a keyword rule matched: {len(both)}",
         f"- Agreement between hand tag and rule: **{agreement:.1f}%**",
         f"- Hand-typed tags not found in the tag map: {unknown_tags.to_dict() or 'none'}", "",
         "## 4. Refunds", "",
         f"- Refunds: {int(is_refund.sum())}; inherited the original purchase's category: "
         f"{int((is_refund & ~orphan).sum())}; orphan refunds categorised by rules: {int(orphan.sum())}",
         "", "## 5. Net spend by category (expenses - refunds)", "",
         spend.groupby("category_name")["net"].sum().sort_values(ascending=False).round(2)
              .rename("net_spend_inr").to_frame().to_markdown()]
(REPORTS / "categorisation_report.md").write_text("\n".join(lines), encoding="utf-8")

print(by_source.to_string(), "\n")
print(f"Uncategorised expense rows : {int((uncat.txn_type == 'EXPENSE').sum())}  "
      f"(Rs {uncat.net.sum():,.2f}, {uncat.net.sum() / spend.net.sum() * 100:.2f}% of net spend)")
print(f"Tag vs rule agreement      : {agreement:.1f}% on {len(both)} rows")
print(f"Refunds                    : {int(is_refund.sum())} ({int(orphan.sum())} orphan)")
print(f"Saved                      : data/clean/transactions_categorised.csv ({len(tx)} rows)")

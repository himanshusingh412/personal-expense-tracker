# Categorisation Report - Phase 4

## 1. How each row got its category

| txn_type   |   DEFAULT |   MANUAL |   REFUND_ORIGINAL |   RULE |   SYSTEM |
|:-----------|----------:|---------:|------------------:|-------:|---------:|
| EXPENSE    |        39 |      431 |                 0 |    235 |        0 |
| INCOME     |         0 |       15 |                 0 |      6 |        0 |
| REFUND     |         0 |        0 |                21 |      1 |        0 |
| TRANSFER   |         0 |        0 |                 0 |      0 |      118 |

## 2. Uncategorised expenses

- Rows: 56 | Net amount: Rs 25,186.06 | Share of net spend: 4.39%
- Merchants: Gupta Traders, Local Vendor, Ramesh Kumar, Sharma General Store, Shiv Shakti Enterprises, UPI-7042118890@paytm, UPI-9810452231@ybl
- These stay in every total under the category `Uncategorised`; they have no budget.

## 3. Quality of the keyword rules

- Rows the person tagged by hand AND a keyword rule matched: 429
- Agreement between hand tag and rule: **100.0%**
- Hand-typed tags not found in the tag map: none

## 4. Refunds

- Refunds: 22; inherited the original purchase's category: 21; orphan refunds categorised by rules: 1

## 5. Net spend by category (expenses - refunds)

| category_name   |   net_spend_inr |
|:----------------|----------------:|
| Rent            |        180000   |
| Food & Dining   |         74678.1 |
| Groceries       |         68896.6 |
| Shopping        |         56916   |
| Utilities       |         37037.7 |
| Transport       |         32834.9 |
| Uncategorised   |         25186.1 |
| Travel          |         23696.5 |
| Entertainment   |         17830.6 |
| Health          |         16478.7 |
| Personal Care   |         16310.9 |
| Education       |         13012.2 |
| Subscriptions   |         10764   |
# Categorisation Report - Phase 4

## 1. How each row got its category

| txn_type   |   DEFAULT |   MANUAL |   REFUND_ORIGINAL |   RULE |   SYSTEM |
|:-----------|----------:|---------:|------------------:|-------:|---------:|
| EXPENSE    |        45 |      413 |                 0 |    221 |        0 |
| INCOME     |         0 |       15 |                 0 |      4 |        0 |
| REFUND     |         0 |        0 |                22 |      1 |        0 |
| TRANSFER   |         0 |        0 |                 0 |      0 |       94 |

## 2. Uncategorised expenses

- Rows: 62 | Net amount: Rs 27,806.98 | Share of net spend: 5.13%
- Merchants: Gupta Traders, Local Vendor, Ramesh Kumar, Sharma General Store, Shiv Shakti Enterprises, UPI-7042118890@paytm, UPI-9810452231@ybl
- These stay in every total under the category `Uncategorised`; they have no budget.

## 3. Quality of the keyword rules

- Rows the person tagged by hand AND a keyword rule matched: 411
- Agreement between hand tag and rule: **100.0%**
- Hand-typed tags not found in the tag map: none

## 4. Refunds

- Refunds: 23; inherited the original purchase's category: 22; orphan refunds categorised by rules: 1

## 5. Net spend by category (expenses - refunds)

| category_name   |   net_spend_inr |
|:----------------|----------------:|
| Rent            |       180000    |
| Food & Dining   |        72623.2  |
| Groceries       |        60753    |
| Shopping        |        50349.7  |
| Utilities       |        36852.9  |
| Uncategorised   |        27807    |
| Transport       |        27764    |
| Personal Care   |        24379.1  |
| Health          |        15445.7  |
| Entertainment   |        14691.8  |
| Travel          |        11526.8  |
| Subscriptions   |        10764    |
| Education       |         8811.39 |
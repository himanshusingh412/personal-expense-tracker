# Reconciliation Report - Python vs Oracle (Phase 5)

Tolerance: 0.005 INR. Metrics: txn_count, total_income, total_expense, total_refunds, net_expense, net_savings.

## Summary

| Comparison | Rows compared | PASS | FAIL |
|---|---:|---:|---:|
| Oracle vs Python - monthly totals | 12 | 12 | 0 |
| Oracle vs bank control totals - monthly | 12 | 12 | 0 |
| Oracle vs Python - category x month net spend | 137 | 137 | 0 |

## Monthly detail (Oracle values)

| Month | Txns | Income | Expense | Refunds | Net expense | Net savings | vs Python | vs Bank |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 2025-01 | 80 | 68,000.00 | 56,269.08 | 3,412.20 | 52,856.88 | 15,143.12 | PASS | PASS |
| 2025-02 | 51 | 68,000.00 | 37,484.35 | 0.00 | 37,484.35 | 30,515.65 | PASS | PASS |
| 2025-03 | 62 | 68,559.14 | 45,559.87 | 3,250.09 | 42,309.78 | 26,249.36 | PASS | PASS |
| 2025-04 | 60 | 74,000.00 | 40,007.92 | 2,879.16 | 37,128.76 | 36,871.24 | PASS | PASS |
| 2025-05 | 61 | 74,000.00 | 53,759.42 | 11,008.16 | 42,751.26 | 31,248.74 | PASS | PASS |
| 2025-06 | 72 | 80,357.92 | 47,109.90 | 0.00 | 47,109.90 | 33,248.02 | PASS | PASS |
| 2025-07 | 79 | 79,000.00 | 49,856.39 | 5,976.89 | 43,879.50 | 35,120.50 | PASS | PASS |
| 2025-08 | 67 | 74,000.00 | 49,836.91 | 183.42 | 49,653.49 | 24,346.51 | PASS | PASS |
| 2025-09 | 68 | 74,575.84 | 45,302.31 | 0.00 | 45,302.31 | 29,273.53 | PASS | PASS |
| 2025-10 | 67 | 74,000.00 | 52,540.95 | 1,367.50 | 51,173.45 | 22,826.55 | PASS | PASS |
| 2025-11 | 66 | 74,000.00 | 44,732.59 | 4,890.92 | 39,841.67 | 34,158.33 | PASS | PASS |
| 2025-12 | 82 | 84,464.48 | 56,776.66 | 4,499.58 | 52,277.08 | 32,187.40 | PASS | PASS |

## Category x month

137 category-month combinations compared; 0 differences.

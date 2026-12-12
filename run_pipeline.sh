#!/bin/zsh
# run_pipeline.sh - runs the whole project from raw data to tested results, in order.
# Usage (from the project root, Oracle container running):   ./run_pipeline.sh
set -e
cd "$(dirname "$0")"
source .venv/bin/activate
python src/01_generate_data.py          # P4  raw data (fixed seed)
python src/02_clean_data.py             # P6  clean + categorise + data_quality_log.csv
python src/03_load_sql.py               # P8  Oracle: schema, load, views, PL/SQL, queries -> CSV
python src/04_analysis_charts.py        # P9  KPIs (reports/kpis.json) + charts
python src/05_build_notebook.py         # P10 notebooks/Analysis.ipynb
python src/06_export_powerbi.py         # P12 powerbi/data/*.csv
python tests/test_pipeline.py           # P15 reports/test_results.csv
python src/07_build_data_dictionary.py        # P5  docs/Data_Dictionary.xlsx
python src/08_build_powerbi_project.py         # P12/P13 powerbi/Expense_Dashboard (.pbip)

# Environment Setup (macOS, Apple Silicon)

| Tool | Version | Purpose |
|---|---|---|
| Python | 3.12 (Homebrew) in `.venv` | Cleaning, categorisation, EDA |
| Oracle AI Database 26ai Free | `gvenzl/oracle-free:23-slim` in Docker (Colima) | Database, SQL, PL/SQL |
| SQLcl | Homebrew cask `sqlcl` (Java 21) | Command-line SQL client |
| SQL Developer for VS Code | extension `oracle.sql-developer` | Graphical SQL client |
| Power BI Desktop | Windows 11 ARM VM in UTM | Dashboard |

## Daily start-up
```bash
cd ~/Projects/personal-expense-tracker
colima start                     # starts the Docker engine
docker start oracle-expense      # starts Oracle (takes ~30 s)
source .venv/bin/activate        # activates Python environment
python src/00_test_connection.py
```

## Connection details
Host `localhost`, port `1521`, service name `FREEPDB1`, user `EXPENSE_APP`, password in `.env`.

## Run everything
```bash
./run_pipeline.sh        # data -> cleaning -> Oracle -> analysis -> notebook -> Power BI files -> tests
```

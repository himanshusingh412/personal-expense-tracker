#!/bin/zsh
# run_sql.sh - runs a SQL file in Oracle as EXPENSE_APP using SQLcl.
# Usage (from the project root):   ./run_sql.sh sql/01_ddl.sql
# Reads the connection details from .env, so no password is typed or committed.
set -e
cd "$(dirname "$0")"
[[ -f "$1" ]] || { echo "Usage: ./run_sql.sh <file.sql>"; exit 1; }
set -a; source .env; set +a
export JAVA_HOME="${JAVA_HOME:-/opt/homebrew/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home}"
SQLCL="$(command -v sqlcl || echo /opt/homebrew/bin/sqlcl)"
# -S = silent banner; -L = fail instead of prompting if the login is wrong
"$SQLCL" -S -L "${ORACLE_USER}/${ORACLE_PASSWORD}@//${ORACLE_HOST}:${ORACLE_PORT}/${ORACLE_SERVICE}" <<EOF
WHENEVER SQLERROR EXIT SQL.SQLCODE
SET SQLFORMAT ansiconsole
@$1
EXIT
EOF

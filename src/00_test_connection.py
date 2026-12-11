"""
00_test_connection.py
Setup check - verifies that Python can connect to the local Oracle 23ai database.

Run from the project root:
    source .venv/bin/activate
    python src/00_test_connection.py
"""
import os
from pathlib import Path

import oracledb                      # Oracle's official driver ("thin" mode: no Oracle client needed)
from dotenv import load_dotenv       # reads connection details from the .env file

# .env sits in the project root, one level above this script
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

dsn = f"{os.getenv('ORACLE_HOST')}:{os.getenv('ORACLE_PORT')}/{os.getenv('ORACLE_SERVICE')}"

with oracledb.connect(user=os.getenv("ORACLE_USER"),
                      password=os.getenv("ORACLE_PASSWORD"),
                      dsn=dsn) as conn:
    with conn.cursor() as cur:
        cur.execute("SELECT banner_full FROM v$version")
        print("Oracle version :", cur.fetchone()[0].splitlines()[0])
        cur.execute("SELECT USER, SYS_CONTEXT('USERENV','CON_NAME') FROM dual")
        user, pdb = cur.fetchone()
        print("Connected as   :", user)
        print("Database (PDB) :", pdb)
        cur.execute("SELECT privilege FROM session_privs ORDER BY privilege")
        print("Privileges     :", ", ".join(r[0] for r in cur.fetchall()))
print("Connection test: SUCCESS")

"""Load betty_db.sql and create the read-only MySQL user used by MCP Toolbox.

Connects as root through the Cloud SQL Auth Proxy (MYSQL_HOST/MYSQL_PORT from
project/.env, root password from .gcp/mysql-admin.env). Idempotent: the schema
script uses IF NOT EXISTS, rows are only inserted into an empty table, and the
reader user is created or has its password reset.

The reader is created with SQL (not `gcloud sql users create`), because users
created through gcloud get the broad cloudsqlsuperuser role.
"""

from __future__ import annotations

import os
import secrets
import string
import sys
from pathlib import Path

import pymysql
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
APP_ENV = ROOT / "project" / ".env"
SCHEMA = ROOT / "project" / "starter" / "docs" / "betty_db.sql"
READER = "betty_reader"


def upsert_env(path: Path, key: str, value: str) -> None:
    lines = path.read_text().splitlines()
    out = [f"{key}={value}" if line.split("=", 1)[0] == key else line for line in lines]
    if not any(line.split("=", 1)[0] == key for line in lines):
        out.append(f"{key}={value}")
    path.write_text("\n".join(out) + "\n")
    path.chmod(0o600)


def split_statements(sql: str) -> list[str]:
    return [s.strip() for s in sql.split(";") if s.strip() and not s.strip().startswith("--")]


def main() -> None:
    app = dotenv_values(APP_ENV)
    admin = dotenv_values(ROOT / ".gcp" / "mysql-admin.env")
    host, port = app.get("MYSQL_HOST", "127.0.0.1"), int(app.get("MYSQL_PORT") or 3306)
    connection = pymysql.connect(host=host, port=port, user="root", password=admin["MYSQL_ROOT_PASSWORD"], autocommit=True)
    with connection.cursor() as cursor:
        statements = split_statements(SCHEMA.read_text())
        for statement in statements:
            if statement.upper().startswith("INSERT"):
                cursor.execute("SELECT COUNT(*) FROM betty.products")
                if cursor.fetchone()[0]:
                    print("products table already populated; skipping INSERT")
                    continue
            cursor.execute(statement)
        cursor.execute("SELECT COUNT(*) FROM betty.products")
        print(f"betty.products rows: {cursor.fetchone()[0]}")

        password = app.get("MYSQL_PASSWORD") or "".join(
            secrets.choice(string.ascii_letters + string.digits) for _ in range(24)
        )
        # '%%' is the any-host wildcard, escaped because these queries take parameters.
        cursor.execute(f"CREATE USER IF NOT EXISTS '{READER}'@'%%' IDENTIFIED BY %s", (password,))
        cursor.execute(f"ALTER USER '{READER}'@'%%' IDENTIFIED BY %s", (password,))
        cursor.execute(f"GRANT SELECT ON betty.* TO '{READER}'@'%'")
        cursor.execute(f"SHOW GRANTS FOR '{READER}'@'%'")
        for (grant,) in cursor.fetchall():
            print(f"grant: {grant}")
    connection.close()
    upsert_env(APP_ENV, "MYSQL_USER", READER)
    upsert_env(APP_ENV, "MYSQL_PASSWORD", password)
    print(f"ok  read-only user {READER} ready (credentials in project/.env)")


if __name__ == "__main__":
    sys.exit(main())

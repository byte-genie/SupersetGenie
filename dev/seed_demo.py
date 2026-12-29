"""Idempotently seed the bundled PostgreSQL demo databases and register them in Superset."""
from __future__ import annotations

import csv
import gzip
import json
import os
import secrets
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg2
from psycopg2 import sql as psql
from psycopg2.extras import execute_values

DEMO_ROOT = Path("/app/dev/demo_data")
HOME_DIR = Path("/app/superset_home")
READER_ROLE = "demo_reader"

DEMO_DATABASES = [
    ("dynamics-zoho-hrstop", "dynamics_zoho_hrstop", "dynamics-zoho-hrstop"),
]

PG_TYPE_MAP = {
    "integer": "BIGINT",
    "real": "DOUBLE PRECISION",
    "boolean": "BOOLEAN",
    "string": "TEXT",
}


def _reader_password() -> str:
    pw_file = HOME_DIR / "demo_reader_password"
    if pw_file.exists():
        return pw_file.read_text().strip()
    pw = secrets.token_urlsafe(24)
    pw_file.write_text(pw + "\n")
    return pw


def _replace_db_in_dsn(dsn: str, db_name: str) -> str:
    parts = urlsplit(dsn)
    return urlunsplit((parts.scheme, parts.netloc, f"/{db_name}", parts.query, parts.fragment))


def _coerce_cell(raw: str | None, col_type: str, nullable: bool):
    if raw is None:
        if nullable:
            return None
        return "" if col_type == "string" else None
    stripped = raw.strip()
    if stripped == "":
        if nullable:
            return None
        if col_type == "string":
            return ""
        raise ValueError(f"Empty value for non-nullable {col_type} column")
    if col_type == "string":
        return raw
    if col_type == "integer":
        return int(stripped)
    if col_type == "real":
        return float(stripped)
    if col_type == "boolean":
        low = stripped.lower()
        if low in {"true", "1"}:
            return True
        if low in {"false", "0"}:
            return False
        raise ValueError(f"Invalid boolean cell: {raw!r}")
    return raw


def _generate_dim_date_rows(start_iso: str, end_iso: str, col_names: list[str]) -> list[tuple]:
    cur_day = date.fromisoformat(start_iso)
    end_day = date.fromisoformat(end_iso)
    rows = []
    while cur_day <= end_day:
        record = {
            "date_key": cur_day.isoformat(),
            "year": cur_day.year,
            "quarter": (cur_day.month - 1) // 3 + 1,
            "month_number": cur_day.month,
            "month_name": cur_day.strftime("%B"),
            "day_of_month": cur_day.day,
            "day_name": cur_day.strftime("%A"),
            "is_weekend": cur_day.weekday() >= 5,
        }
        rows.append(tuple(record[c] for c in col_names))
        cur_day += timedelta(days=1)
    return rows


def _ensure_role_and_databases(admin_dsn: str, db_names: list[str], reader_pw: str) -> None:
    conn = psycopg2.connect(admin_dsn)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (READER_ROLE,))
            if not cur.fetchone():
                cur.execute(
                    psql.SQL("CREATE ROLE {} LOGIN PASSWORD %s NOSUPERUSER NOCREATEDB NOCREATEROLE").format(
                        psql.Identifier(READER_ROLE)
                    ),
                    (reader_pw,),
                )
            else:
                cur.execute(
                    psql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD %s").format(psql.Identifier(READER_ROLE)),
                    (reader_pw,),
                )
            for db_name in db_names:
                cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,))
                if not cur.fetchone():
                    cur.execute(psql.SQL("CREATE DATABASE {}").format(psql.Identifier(db_name)))
    finally:
        conn.close()


def _normalize_sqla_uri(dsn: str) -> str:
    if dsn.startswith("postgres://"):
        return "postgresql+psycopg2://" + dsn[len("postgres://"):]
    if dsn.startswith("postgresql://"):
        return "postgresql+psycopg2://" + dsn[len("postgresql://"):]
    return dsn


def _seed_tables_into_dsn(demo_dsn: str, demo_dir: Path, manifest: dict, reader_role: str | None = None, db_name: str | None = None) -> None:
    with psycopg2.connect(demo_dsn) as dconn:
        with dconn.cursor() as cur:
            for tname, spec in sorted(manifest.items()):
                cur.execute("SELECT to_regclass(%s)", (f"public.{tname}",))
                if cur.fetchone()[0] is not None:
                    continue
                columns = spec["columns"]
                col_names = list(columns.keys())
                col_defs = [
                    psql.SQL("{} {} {}").format(
                        psql.Identifier(cname),
                        psql.SQL(PG_TYPE_MAP[cspec["type"]]),
                        psql.SQL("" if cspec.get("nullable") else "NOT NULL"),
                    )
                    for cname, cspec in columns.items()
                ]
                cur.execute(
                    psql.SQL("CREATE TABLE {} ({})").format(
                        psql.Identifier(tname),
                        psql.SQL(", ").join(col_defs),
                    )
                )
                if spec.get("generated") == "dim_date":
                    tuples = _generate_dim_date_rows(spec["start_date"], spec["end_date"], col_names)
                else:
                    gz_path = demo_dir / spec["file"]
                    with gzip.open(gz_path, "rt", encoding="utf-8", newline="") as f:
                        reader = csv.DictReader(f)
                        col_names = [c for c in (reader.fieldnames or col_names) if c in columns]
                        tuples = [
                            tuple(
                                _coerce_cell(row.get(c), columns[c]["type"], bool(columns[c].get("nullable")))
                                for c in col_names
                            )
                            for row in reader
                        ]
                if tuples:
                    insert_q = psql.SQL("INSERT INTO {} ({}) VALUES %s").format(
                        psql.Identifier(tname),
                        psql.SQL(", ").join(psql.Identifier(c) for c in col_names),
                    )
                    execute_values(cur, insert_q, tuples, page_size=1000)

            if reader_role and db_name:
                cur.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
                cur.execute(psql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                    psql.Identifier(db_name), psql.Identifier(reader_role)
                ))
                cur.execute(psql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(psql.Identifier(reader_role)))
                cur.execute(psql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA public TO {}").format(
                    psql.Identifier(reader_role)
                ))
        dconn.commit()


def _seed_single_postgres_db(admin_dsn: str, demo_dir: Path, db_name: str, manifest: dict, reader_pw: str) -> str:
    demo_dsn = _replace_db_in_dsn(admin_dsn, db_name)
    _seed_tables_into_dsn(demo_dsn, demo_dir, manifest, reader_role=READER_ROLE, db_name=db_name)

    parts = urlsplit(admin_dsn)
    host = parts.hostname or "db"
    port = parts.port or 5432
    return f"postgresql+psycopg2://{READER_ROLE}:{reader_pw}@{host}:{port}/{db_name}"


def register_in_superset(seeded: list[tuple[str, str, list[str]]]) -> None:
    from superset.app import create_app

    app = create_app()
    with app.app_context():
        from superset import db, security_manager
        from superset.commands.database.create import CreateDatabaseCommand
        from superset.commands.dataset.create import CreateDatasetCommand
        from superset.connectors.sqla.models import SqlaTable
        from superset.models.core import Database
        from superset.utils.core import override_user

        admin = security_manager.find_user(username="admin")
        owners = [admin.id] if admin is not None else []
        ctx = override_user(admin) if admin is not None else override_user(None, force=False)
        with ctx:
            for display_name, reader_uri, table_names in seeded:
                database = db.session.query(Database).filter_by(database_name=display_name).one_or_none()
                if database is None:
                    database = CreateDatabaseCommand({
                        "database_name": display_name,
                        "sqlalchemy_uri": reader_uri,
                        "expose_in_sqllab": True,
                        "allow_ctas": False,
                        "allow_cvas": False,
                        "allow_dml": False,
                    }).run()
                else:
                    database.set_sqlalchemy_uri(reader_uri)
                    database.expose_in_sqllab = True
                    db.session.commit()

                existing = {
                    row.table_name
                    for row in db.session.query(SqlaTable).filter_by(database_id=database.id, schema="public").all()
                    if not row.sql
                }
                for tname in sorted(table_names):
                    if tname in existing:
                        continue
                    CreateDatasetCommand({
                        "database": database.id,
                        "schema": "public",
                        "table_name": tname,
                        "owners": owners,
                    }).run()
            db.session.commit()


def main() -> None:
    admin_dsn = os.environ.get("DEMO_ADMIN_DSN", "").strip()
    direct_demo_dsn = os.environ.get("DEMO_DATABASE_URL", "").strip()
    if not admin_dsn and not direct_demo_dsn:
        return
    available = []
    for folder, db_name, display_name in DEMO_DATABASES:
        manifest_path = DEMO_ROOT / folder / "tables.json"
        if manifest_path.is_file():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            available.append((folder, db_name, display_name, manifest))
    if not available:
        return

    seeded = []
    if direct_demo_dsn:
        for folder, _db_name, display_name, manifest in available:
            _seed_tables_into_dsn(direct_demo_dsn, DEMO_ROOT / folder, manifest)
            seeded.append((display_name, _normalize_sqla_uri(direct_demo_dsn), list(manifest.keys())))
    else:
        reader_pw = _reader_password()
        _ensure_role_and_databases(admin_dsn, [item[1] for item in available], reader_pw)
        for folder, db_name, display_name, manifest in available:
            reader_uri = _seed_single_postgres_db(admin_dsn, DEMO_ROOT / folder, db_name, manifest, reader_pw)
            seeded.append((display_name, reader_uri, list(manifest.keys())))

    register_in_superset(seeded)
    summary = ", ".join(f"{name} ({len(tables)} tables)" for name, _, tables in seeded)
    print(f"Seeded demo PostgreSQL databases: {summary}.")


if __name__ == "__main__":
    main()

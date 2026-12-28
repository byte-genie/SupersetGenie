"""Export authorized Superset datasets and discover ByteGenie semantic models."""
from __future__ import annotations

import base64
import csv
from datetime import date, datetime, time
import io
import re
import secrets

from flask import current_app
from sqlglot import exp
from sqlglot.errors import ErrorLevel

from .client import ByteGenieError
from .local import _DIALECTS, datasets
from .service import (
    InvalidRequest,
    discovery_credit_exhausted_message,
    is_demo_api_key,
    poll,
)

_TABLE_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,122}")
_COLUMN_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z_0-9.]*")


def review_url() -> str:
    base = str(current_app.config.get("BYTEGENIE_APP_URL") or "https://app.byte-genie.com").strip().rstrip("/")
    if not base.startswith(("https://", "http://")):
        base = "https://app.byte-genie.com"
    return f"{base}/#agent/semantic_modelling_agent"


def permits_export(dataset) -> bool:
    from superset import security_manager

    return not security_manager.get_rls_filters(dataset) and not security_manager.get_guest_rls_filters(dataset)


def _physical_columns(dataset) -> list[str]:
    return [
        c.column_name
        for c in (dataset.columns or [])
        if not c.expression
        and c.is_active is not False
        and isinstance(c.column_name, str)
        and _COLUMN_NAME_RE.fullmatch(c.column_name)
    ]


def _eligible_dataset(dataset) -> bool:
    db = getattr(dataset, "database", None)
    return bool(
        not dataset.sql
        and db is not None
        and db.expose_in_sqllab
        and db.backend in _DIALECTS
        and isinstance(dataset.table_name, str)
        and _TABLE_NAME_RE.fullmatch(dataset.table_name)
        and _physical_columns(dataset)
    )


def _scope_label(dataset) -> str:
    return " / ".join(filter(None, (dataset.database.database_name, dataset.catalog, dataset.schema)))


def sources(_client=None) -> dict:
    items = [
        {
            "id": d.id,
            "table": d.table_name,
            "database_id": d.database_id,
            "catalog": d.catalog,
            "schema": d.schema,
            "scope": _scope_label(d),
        }
        for d in datasets()
        if _eligible_dataset(d) and permits_export(d)
    ]
    items.sort(key=lambda item: (item["scope"].lower(), item["table"].lower(), item["id"]))
    return {"sources": items}


def _format_cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value).decode("utf-8", errors="replace")
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    return str(value)


def export_superset_tables(
    dataset_ids,
    *,
    max_rows_per_table: int = 5000,
    max_total_bytes: int = 25_000_000,
) -> tuple[list[dict[str, str]], str]:
    if (
        not isinstance(dataset_ids, list)
        or not 1 <= len(dataset_ids) <= 50
        or any(isinstance(x, bool) or not isinstance(x, int) or x <= 0 for x in dataset_ids)
        or len(set(dataset_ids)) != len(dataset_ids)
    ):
        raise InvalidRequest("Select between 1 and 50 distinct Superset tables.")

    available = {d.id: d for d in datasets() if _eligible_dataset(d) and permits_export(d)}
    if any(did not in available for did in dataset_ids):
        raise InvalidRequest(
            "One or more selected Superset datasets are unavailable, virtual, row-filtered, or unsupported."
        )

    selected = [available[did] for did in dataset_ids]
    scopes = {(d.database_id, d.catalog, d.schema) for d in selected}
    if len(scopes) != 1:
        raise InvalidRequest("Select tables from a single Superset database, catalog, and schema.")
    if len({d.table_name for d in selected}) != len(selected):
        raise InvalidRequest("Duplicate table names selected in the same schema.")

    first = selected[0]
    dialect = _DIALECTS[first.database.backend]
    total_bytes = 0
    files: list[dict[str, str]] = []
    try:
        with first.database.get_sqla_engine(catalog=first.catalog, schema=first.schema) as engine:
            with engine.connect() as conn:
                for d in selected:
                    cols = _physical_columns(d)
                    query = (
                        exp.select(*[exp.column(c, quoted=True) for c in cols])
                        .from_(
                            exp.table_(
                                d.table_name,
                                db=d.schema or None,
                                catalog=d.catalog or None,
                                quoted=True,
                            )
                        )
                        .limit(max_rows_per_table)
                    )
                    sql = query.sql(dialect=dialect, identify=True, unsupported_level=ErrorLevel.RAISE)
                    rows = conn.exec_driver_sql(sql).fetchall()
                    buf = io.StringIO(newline="")
                    writer = csv.writer(buf, lineterminator="\n")
                    writer.writerow(cols)
                    for row in rows:
                        writer.writerow([_format_cell(v) for v in row])
                    raw = buf.getvalue().encode("utf-8")
                    total_bytes += len(raw)
                    if total_bytes > max_total_bytes:
                        raise InvalidRequest("Selected table sample exceeds the 25 MB upload limit.")
                    files.append({
                        "name": f"{d.table_name}.csv",
                        "content_base64": base64.b64encode(raw).decode("ascii"),
                        "content_type": "text/csv",
                    })
    except InvalidRequest:
        raise
    except Exception as exc:
        raise InvalidRequest("Could not read table rows from the Superset database connection.") from exc

    return files, _scope_label(first)


def build(client, data) -> dict:
    allowed = {"name", "dataset_ids", "rules"}
    if not isinstance(data, dict) or data.keys() - allowed:
        raise InvalidRequest("Supply a model name and Superset tables.")
    name = data.get("name")
    rules = data.get("rules", "")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 128:
        raise InvalidRequest("Enter a model name of up to 128 characters.")
    if not isinstance(rules, str) or len(rules) > 16384:
        raise InvalidRequest("Enter up to 16,384 characters of business rules.")
    if is_demo_api_key(getattr(client, "api_key", None)):
        raise ByteGenieError("Demo key cannot discover custom models", status_code=403)

    files, scope_label = export_superset_tables(data.get("dataset_ids"))
    slug = re.sub(r"[^a-z0-9_-]+", "-", name.strip().lower()).strip("-")[:40] or "superset"
    dataset_id = f"{slug}-{secrets.token_hex(4)}"
    uploaded = client.upload_dataset(dataset_id, files, context=f"Superset source: {scope_label}")
    job = client.discover_semantic_model(
        name.strip(),
        dataset_id=uploaded["dataset_id"],
        version=uploaded.get("version"),
        rules=rules.strip(),
    )
    if job.get("status") != "accepted" or not job.get("task_id"):
        raise ValueError("Unexpected discovery response")
    return {
        "status": "accepted",
        "task_id": job["task_id"],
        "dataset_id": uploaded["dataset_id"],
        "version": uploaded.get("version"),
    }


def format_model_summary(raw: dict) -> dict:
    tables = []
    for t in raw.get("tables") or []:
        if not isinstance(t, dict) or not isinstance(t.get("name"), str):
            continue
        cols = [
            c["name"]
            for c in (t.get("columns") or [])
            if isinstance(c, dict) and isinstance(c.get("name"), str)
        ]
        pk = [k for k in (t.get("primary_key") or []) if isinstance(k, str)]
        if not pk:
            pk = [
                c["name"]
                for c in (t.get("columns") or [])
                if isinstance(c, dict) and c.get("isKey") and isinstance(c.get("name"), str)
            ]
        measures = [
            m["name"]
            for m in (t.get("measures") or [])
            if isinstance(m, dict) and isinstance(m.get("name"), str)
        ]
        if not measures and isinstance(t.get("key_resolution"), dict):
            measures = [
                m for m in (t["key_resolution"].get("measures") or [])
                if isinstance(m, str)
            ]
        calcs = [
            c["name"]
            for c in (t.get("calculated_columns") or [])
            if isinstance(c, dict) and isinstance(c.get("name"), str)
        ]
        tables.append({
            "name": t["name"],
            "column_count": len(cols),
            "columns": cols,
            "primary_key": pk,
            "measures": measures,
            "calculated_columns": calcs,
            **({"row_count": t["row_count"]} if isinstance(t.get("row_count"), int) else {}),
        })

    relationships = []
    for r in raw.get("relationships") or []:
        if not isinstance(r, dict):
            continue
        ft, tt = r.get("fromTable"), r.get("toTable")
        fc = r.get("fromColumns") or ([r["fromColumn"]] if isinstance(r.get("fromColumn"), str) else [])
        tc = r.get("toColumns") or ([r["toColumn"]] if isinstance(r.get("toColumn"), str) else [])
        if isinstance(ft, str) and isinstance(tt, str) and fc and tc:
            relationships.append({
                "from_table": ft,
                "from_columns": [str(x) for x in fc],
                "to_table": tt,
                "to_columns": [str(x) for x in tc],
                **({"cardinality": r["cardinality"]} if isinstance(r.get("cardinality"), str) else {}),
            })

    return {
        "model_id": raw.get("model_id", ""),
        "name": raw.get("name") or raw.get("model_id", ""),
        "status": raw.get("status") or "ready",
        "updated_at": raw.get("updated_at"),
        "tables": tables,
        "relationships": relationships,
        "review_url": review_url(),
    }


def model_summary(client, model_id: str) -> dict:
    if (
        not isinstance(model_id, str)
        or model_id in {".", ".."}
        or not re.fullmatch(r"[^,/\\\s]{1,256}", model_id)
    ):
        raise InvalidRequest("Choose a valid semantic model.")
    return format_model_summary(client.get_semantic_model(model_id))


def read_build(client, task_id: str) -> dict:
    job = poll(client, task_id)
    if job.get("status") != "completed":
        if job.get("status") == "failed" and job.get("code") == 402:
            return {**job, "error": discovery_credit_exhausted_message()}
        return job
    result = job.get("result") or {}
    progress = {"logs": job["logs"]} if "logs" in job else {}
    if not isinstance(result, dict) or not result.get("model_id"):
        return {**progress, "status": "failed", "error": "Semantic model discovery did not return a model."}
    return {**progress, "status": "completed", "result": format_model_summary(result)}

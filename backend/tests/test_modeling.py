import base64
from contextlib import contextmanager
from datetime import date, datetime
import sqlite3
from types import SimpleNamespace
from unittest.mock import Mock

from flask import Flask
import pytest

from byte_genie.superset_genie import modeling
from byte_genie.superset_genie.client import ByteGenieClient
from byte_genie.superset_genie.service import InvalidRequest


class _FakeConn:
    def __init__(self, db: sqlite3.Connection):
        self._db = db

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def exec_driver_sql(self, sql: str):
        return self._db.execute(sql)


class _FakeEngine:
    def __init__(self, db: sqlite3.Connection):
        self._db = db

    def connect(self):
        return _FakeConn(self._db)


def _make_dataset(
    db: sqlite3.Connection,
    *,
    ds_id: int,
    table_name: str,
    columns: list[str],
    database_id: int = 1,
    database_name: str = "ERP",
    schema: str | None = "main",
    catalog: str | None = None,
    sql: str | None = None,
    expose_in_sqllab: bool = True,
    backend: str = "sqlite",
):
    @contextmanager
    def get_sqla_engine(catalog=None, schema=None):
        yield _FakeEngine(db)

    return SimpleNamespace(
        id=ds_id,
        database_id=database_id,
        table_name=table_name,
        catalog=catalog,
        schema=schema,
        sql=sql,
        database=SimpleNamespace(
            backend=backend,
            database_name=database_name,
            expose_in_sqllab=expose_in_sqllab,
            get_sqla_engine=get_sqla_engine,
        ),
        columns=[
            SimpleNamespace(column_name=col, expression=None, is_active=True)
            for col in columns
        ],
    )


@pytest.fixture
def sqlite_sources(monkeypatch):
    db = sqlite3.connect(":memory:")
    db.executescript(
        """
        CREATE TABLE accounts(account_id TEXT, name TEXT, active INTEGER);
        INSERT INTO accounts VALUES('A1', 'Acme', 1), ('A2', NULL, 0);
        CREATE TABLE contracts(contract_id TEXT, account_id TEXT, amount REAL);
        INSERT INTO contracts VALUES('C1', 'A1', 1250.5), ('C2', 'A1', 500.0);
        """
    )
    d1 = _make_dataset(db, ds_id=10, table_name="accounts", columns=["account_id", "name", "active"])
    d2 = _make_dataset(db, ds_id=11, table_name="contracts", columns=["contract_id", "account_id", "amount"])
    d_other_db = _make_dataset(
        db, ds_id=12, table_name="contracts", columns=["contract_id"], database_id=2, database_name="Other"
    )
    d_virtual = _make_dataset(
        db, ds_id=13, table_name="v_accounts", columns=["account_id"], sql="SELECT account_id FROM accounts"
    )
    d_rls = _make_dataset(db, ds_id=14, table_name="accounts_rls", columns=["account_id"])

    monkeypatch.setattr(modeling, "datasets", lambda: [d2, d1, d_other_db, d_virtual, d_rls])
    monkeypatch.setattr(modeling, "permits_export", lambda d: d.id != 14)
    yield db, [d1, d2, d_other_db, d_virtual, d_rls]
    db.close()


def test_sources_lists_only_eligible_physical_unfiltered_datasets(sqlite_sources):
    listed = modeling.sources()["sources"]
    assert [item["id"] for item in listed] == [10, 11, 12]
    assert listed[0] == {
        "id": 10,
        "table": "accounts",
        "database_id": 1,
        "catalog": None,
        "schema": "main",
        "scope": "ERP / main",
    }


def test_export_and_build_uploads_superset_csvs_and_triggers_discovery(sqlite_sources):
    calls = []

    def transport(method, path, payload, headers):
        calls.append((method, path, payload))
        if path == "/v1/bi/datasets":
            return {"dataset_id": payload["dataset_id"], "version": 0, "file_count": len(payload["files"])}
        if path == "/v1/semantic-models/discover?async=true":
            return {"status": "accepted", "task_id": "buildtask123"}
        raise AssertionError(f"Unexpected call: {method} {path}")

    client = ByteGenieClient("http://localhost:8080", api_key="secret", transport=transport)
    res = modeling.build(
        client,
        {"name": "  Revenue Model  ", "dataset_ids": [10, 11], "rules": "  Active accounts have active = 1.  "},
    )
    assert res["status"] == "accepted"
    assert res["task_id"] == "buildtask123"
    assert res["dataset_id"].startswith("revenue-model-")
    assert res["version"] == 0

    assert len(calls) == 2
    up_method, up_path, up_payload = calls[0]
    assert (up_method, up_path) == ("POST", "/v1/bi/datasets")
    assert up_payload["context"] == "Superset source: ERP / main"
    assert [f["name"] for f in up_payload["files"]] == ["accounts.csv", "contracts.csv"]
    accounts_csv = base64.b64decode(up_payload["files"][0]["content_base64"]).decode("utf-8")
    assert accounts_csv == "account_id,name,active\nA1,Acme,1\nA2,,0\n"

    disc_method, disc_path, disc_payload = calls[1]
    assert (disc_method, disc_path) == ("POST", "/v1/semantic-models/discover?async=true")
    assert disc_payload == {
        "name": "Revenue Model",
        "dataset_id": res["dataset_id"],
        "version": 0,
        "publish": True,
        "rules": "Active accounts have active = 1.",
    }


@pytest.mark.parametrize("bad_ids", [
    [],
    [True],
    [10, 10],
    [10, 12],  # cross-database scope
    [13],      # virtual dataset
    [14],      # RLS-filtered dataset
    [999],     # unknown dataset
])
def test_export_rejects_invalid_or_cross_scope_selections(sqlite_sources, bad_ids):
    with pytest.raises(InvalidRequest):
        modeling.export_superset_tables(bad_ids)


def test_export_respects_row_and_byte_limits(sqlite_sources):
    files, _ = modeling.export_superset_tables([10], max_rows_per_table=1)
    csv_text = base64.b64decode(files[0]["content_base64"]).decode("utf-8")
    assert csv_text.splitlines() == ["account_id,name,active", "A1,Acme,1"]

    with pytest.raises(InvalidRequest, match="25 MB"):
        modeling.export_superset_tables([10], max_total_bytes=10)

    assert modeling._format_cell(True) == "true"
    assert modeling._format_cell(False) == "false"
    assert modeling._format_cell(date(2026, 5, 1)) == "2026-05-01"
    assert modeling._format_cell(datetime(2026, 5, 1, 12, 30)) == "2026-05-01T12:30:00"


def test_model_summary_and_read_build():
    app = Flask(__name__)
    app.config["BYTEGENIE_APP_URL"] = "https://app.example.com/"
    raw_catalog = {
        "model_id": "m1",
        "name": "ERP CRM",
        "status": "ready",
        "updated_at": "2026-12-26T00:00:00Z",
        "tables": [
            {
                "name": "accounts",
                "primary_key": ["account_id"],
                "row_count": 200,
                "columns": [{"name": "account_id", "isKey": True}, {"name": "name"}],
                "key_resolution": {"measures": ["revenue"]},
                "measures": [],
                "calculated_columns": [{"name": "is_enterprise"}],
            }
        ],
        "relationships": [
            {
                "fromTable": "contracts",
                "fromColumn": "account_id",
                "toTable": "accounts",
                "toColumn": "account_id",
                "cardinality": "many-to-one",
            }
        ],
    }
    client = Mock()
    client.get_semantic_model.return_value = raw_catalog
    client.get_analysis_task.side_effect = [
        {"status": "running", "logs": [{"message": "Discovering schema", "severity": "INFO", "timestamp": "t1"}]},
        {"status": "completed", "result": raw_catalog},
        {"status": "completed", "result": {}},
    ]

    with app.app_context():
        summary = modeling.model_summary(client, "m1")
        assert summary == {
            "model_id": "m1",
            "name": "ERP CRM",
            "status": "ready",
            "updated_at": "2026-12-26T00:00:00Z",
            "tables": [
                {
                    "name": "accounts",
                    "column_count": 2,
                    "columns": ["account_id", "name"],
                    "primary_key": ["account_id"],
                    "measures": ["revenue"],
                    "calculated_columns": ["is_enterprise"],
                    "row_count": 200,
                }
            ],
            "relationships": [
                {
                    "from_table": "contracts",
                    "from_columns": ["account_id"],
                    "to_table": "accounts",
                    "to_columns": ["account_id"],
                    "cardinality": "many-to-one",
                }
            ],
            "review_url": "https://app.example.com/#agent/semantic_modelling_agent",
        }

        running = modeling.read_build(client, "task1")
        assert running["status"] == "running"

        done = modeling.read_build(client, "task1")
        assert done["status"] == "completed"
        assert done["result"]["model_id"] == "m1"
        assert done["result"]["review_url"] == "https://app.example.com/#agent/semantic_modelling_agent"

        failed = modeling.read_build(client, "task1")
        assert failed["status"] == "failed"

        with pytest.raises(InvalidRequest):
            modeling.model_summary(client, "../bad")


def test_build_blocks_demo_key_before_exporting_superset_tables(monkeypatch):
    app = Flask(__name__)
    app.config.update(
        BYTEGENIE_API_KEYS={"admin": "bg_demo_dynamics_zoho_hrstop_v1"},
        BYTEGENIE_API_URL="https://api.byte-genie.com",
    )
    export = Mock(side_effect=AssertionError("export_superset_tables should not run for demo keys"))
    monkeypatch.setattr(modeling, "export_superset_tables", export)
    with app.test_request_context():
        from flask import g
        from byte_genie.superset_genie.service import respond

        g.user = SimpleNamespace(username="admin")
        res, status = respond(modeling.build, {"name": "Custom", "dataset_ids": [10]})
        assert status == 403
        assert "https://www.byte-genie.com/#get-api-key" in res.json["message"]
    export.assert_not_called()

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from byte_genie.superset_genie.client import ByteGenieClient
from byte_genie.superset_genie import local
from byte_genie.superset_genie.service import InvalidRequest, submit


def test_async_plan_uses_client_and_rejects_arbitrary_sql():
    transport = Mock(return_value={"status": "accepted", "task_id": "a1"})
    client = ByteGenieClient("http://localhost:8080", api_key="test", transport=transport)
    data = {"model_id": "sales", "question": " Units? ", "allow_assumptions": True}
    assert submit(client, data)["task_id"] == "a1"
    assert transport.call_args.args[:3] == (
        "POST", "/v1/bi/plan?async=true",
        {"model_id": "sales", "sql_target": "superset", "question": "Units?", "allow_assumptions": True},
    )
    with pytest.raises(InvalidRequest):
        submit(client, {**data, "sql": "SELECT 1"})
    assert transport.call_count == 1


@pytest.mark.parametrize("sql", [
    "DELETE FROM purchases", "SELECT * FROM purchases", "SELECT 1; SELECT 2",
    "SELECT SUM(quantity) FROM other.purchases", "SELECT SUM(quantity) FROM purchases JOIN x ON 1=1",
    "SELECT (SELECT 1) FROM purchases", "SELECT random() FROM purchases",
    "SELECT '{{current_user_id()}}' FROM purchases", "SELECT 1 INTO temp FROM purchases",
    "SELECT quantity FROM purchases FOR UPDATE", "SELECT 1 FROM purchases -- comment",
    "SELECT * FROM read_csv('file')", "WITH q AS (DELETE FROM purchases) SELECT 1 FROM q",
    "WITH q AS (SELECT * FROM purchases) SELECT quantity FROM q",
    "WITH q AS (SELECT quantity FROM purchases) SELECT * FROM q",
    "WITH s0 AS (SELECT quantity FROM purchases), s1 AS (SELECT s0.* FROM s0) SELECT quantity FROM s1",
])
def test_reject_unsupported_plans(sql):
    with pytest.raises(InvalidRequest):
        local.parse_plan(sql)


def test_accepts_compiler_intermediate_cte_passthrough_and_distinct(plan):
    import sqlite3

    client, result, dataset = plan
    dataset.columns.append(SimpleNamespace(column_name="country", expression=None, is_active=True))
    client.get_semantic_model.return_value["tables"][0]["columns"].append({"name": "country"})
    result["sql"] = """
        WITH s0 AS (SELECT "country" COLLATE "C" AS "country", "quantity" FROM "purchases"),
             s1 AS (SELECT * FROM s0 WHERE "quantity" > 0),
             s2 AS (SELECT *, CAST("quantity" AS DOUBLE PRECISION) AS "qty" FROM s1),
             s3 AS (SELECT "country" FROM s2),
             s4 AS (SELECT DISTINCT * FROM s3),
             s5 AS (SELECT "country", COALESCE(SUM("qty"), 0) AS "units" FROM s2 GROUP BY "country"),
             s6 AS (SELECT a."country" AS "left.country", b."units" AS "right.units"
                    FROM s4 a LEFT JOIN s5 b ON a."country" = b."country")
        SELECT "left.country" AS "country", "right.units" AS "units"
        FROM s6
        ORDER BY "country" ASC
        LIMIT 10
    """
    target, = local.read_plan(client, "abc")["result"]["targets"]
    with sqlite3.connect(":memory:") as db:
        db.executescript(
            "CREATE TABLE purchases(country TEXT, quantity INTEGER);"
            "INSERT INTO purchases VALUES('US', 3), ('US', 2), ('CA', 0);"
        )
        assert db.execute(target["sql"]).fetchall() == [("US", 5.0)]

    dataset.database.backend = "postgresql"
    dataset.schema = "public"
    pg_target, = local.read_plan(client, "abc")["result"]["targets"]
    assert "AS MATERIALIZED" in pg_target["sql"]


@pytest.fixture
def plan(monkeypatch):
    client = Mock()
    result = dict(model_id="sales", revision="v1", status="ready",
                  sql='SELECT SUM("quantity") AS "units" FROM "purchases"', assumptions=["All"])
    client.get_analysis_task.return_value = {"status": "completed", "result": result}
    client.get_semantic_model.return_value = {
        "revision": "v1", "tables": [{"name": "purchases", "columns": [{"name": "quantity"}]}],
    }
    dataset = SimpleNamespace(
        id=1, database_id=3, table_name="purchases", catalog=None, schema="main",
        database=SimpleNamespace(backend="sqlite", database_name="Hotel", expose_in_sqllab=True),
        columns=[SimpleNamespace(column_name="quantity", expression=None, is_active=True)],
    )
    monkeypatch.setattr(local, "datasets", lambda: [dataset])
    monkeypatch.setattr(local, "permits_sql_lab", lambda d: True)
    return client, result, dataset


def test_physical_sql_is_qualified_for_review(plan):
    client, result, _ = plan
    logs = [{"message": "Planning SQL.", "severity": "INFO", "timestamp": "2026-01-01T12:00:00Z"}]
    client.get_analysis_task.return_value["logs"] = logs
    job = local.read_plan(client, "abc")
    assert job["logs"] == logs
    assert job["result"]["assumptions"] == ["All"]
    assert job["result"]["targets"] == [{
        "id": 1, "label": "Hotel / main / purchases", "database_id": 3, "catalog": None,
        "schema": "main", "sql": 'SELECT\n  SUM("quantity") AS "units"\nFROM "main"."purchases"',
    }]
    assert "sql" not in job["result"]
    result["sql"] = 'SELECT "quantity" AS "n", COUNT(*) AS "c" FROM "purchases" WHERE "quantity" > 0 GROUP BY "quantity"'
    assert local.read_plan(client, "abc")["result"]["targets"]


@pytest.mark.parametrize("change", ["model", "revision", "missing", "calculated", "inactive", "hidden", "rls", "dialect"])
def test_never_guess_a_target(plan, change, monkeypatch):
    client, result, dataset = plan
    if change == "model":
        result["sql"] = "SELECT SUM(cost) FROM purchases"
    elif change == "revision":
        result["revision"] = "v0"
    elif change == "missing":
        dataset.table_name = "other"
    elif change == "calculated":
        dataset.columns[0].expression = "1"
    elif change == "inactive":
        dataset.columns[0].is_active = False
    elif change == "hidden":
        dataset.database.expose_in_sqllab = False
    elif change == "rls":
        monkeypatch.setattr(local, "permits_sql_lab", lambda d: False)
    else:
        dataset.database.backend = "unknown"
    assert local.read_plan(client, "abc")["status"] == "failed"


def test_clarification_and_running_jobs_do_not_resolve_sources(plan):
    client, _, _ = plan
    for job in [{"status": "running"}, {"status": "completed", "result": {
            "model_id": "sales", "status": "needs_clarification", "questions": ["Which year?"]}}]:
        client.get_analysis_task.return_value = job
        assert local.read_plan(client, "abc") == job
    client.get_semantic_model.assert_not_called()


@pytest.mark.parametrize("guest,filtered,enabled,schema,permitted", [
    (False, False, False, "main", True),
    (False, True, False, "main", False),
    (False, True, True, None, False),
    (False, True, True, "main", True),
    (True, False, True, "main", False),
])
def test_sql_lab_row_security(monkeypatch, guest, filtered, enabled, schema, permitted):
    import sys

    manager = Mock()
    manager.get_guest_rls_filters.return_value = [object()] if guest else []
    manager.get_rls_filters.return_value = [object()] if filtered else []
    superset = SimpleNamespace(
        is_feature_enabled=lambda flag: enabled and flag == "RLS_IN_SQLLAB",
        security_manager=manager,
    )
    monkeypatch.setitem(sys.modules, "superset", superset)
    assert local.permits_sql_lab(SimpleNamespace(schema=schema)) is permitted


@pytest.mark.parametrize("denied", [None, "database", "schema", "column", "rls", "model", "catalog"])
def test_join_authorizes_each_physical_scan_and_keeps_ctes_local(plan, monkeypatch, denied):
    import sqlite3

    client, result, purchases = plan
    result["sql"] = """
        WITH s0 AS (SELECT "quantity" FROM "purchases"),
             s1 AS (SELECT "id", "price" FROM "products")
        SELECT a."quantity" AS "units", CAST(b."price" AS NUMERIC) / NULLIF(a."quantity", 0) AS "ratio"
        FROM s0 AS a JOIN s1 AS b ON a."quantity" = b."id"
    """
    products = SimpleNamespace(**{**vars(purchases), "id": 2, "table_name": "products",
        "columns": [SimpleNamespace(column_name=c, expression=None, is_active=True)
                    for c in ("id", "price")]})
    if denied != "model":
        client.get_semantic_model.return_value["tables"].append(
            {"name": "products", "columns": [{"name": "id"}, {"name": "price"}]})
    if denied == "database":
        products.database_id = 42
    if denied == "schema":
        products.schema = "other"
    if denied == "catalog":
        products.catalog = "other"
    if denied == "column":
        products.columns.pop()
    monkeypatch.setattr(local, "datasets", lambda: [purchases, products])
    monkeypatch.setattr(local, "permits_sql_lab", lambda d: d is purchases or denied != "rls")
    logs = [{"message": "Planning SQL.", "severity": "INFO", "timestamp": "2026-01-01T12:00:00Z"}]
    client.get_analysis_task.return_value["logs"] = logs
    job = local.read_plan(client, "abc")
    assert job["logs"] == logs
    if denied:
        assert job["status"] == "failed"
        return
    target, = job["result"]["targets"]
    assert '"main"."purchases"' in target["sql"] and '"main"."products"' in target["sql"]
    assert '"main"."s0"' not in target["sql"]
    with sqlite3.connect(":memory:") as db:
        db.executescript("CREATE TABLE purchases(quantity INTEGER); INSERT INTO purchases VALUES(2);"
                         "CREATE TABLE products(id INTEGER, price INTEGER); INSERT INTO products VALUES(2,5);")
        assert db.execute(target["sql"]).fetchall() == [(2, 2.5)]


def test_dashboard_checks_every_projection_and_binding(plan):
    client, result, _ = plan
    related = {**result, "interpretation": "Second metric", "sql": result["sql"].replace("units", "other")}
    result.update(dashboard_spec={"version": 1, "charts": [{"query_index": 1}],
                                  "queries": [{"columns": ["units"]}, {"columns": ["other"]}]},
                  related_results=[related])
    output = local.read_plan(client, "abc")["result"]
    assert output["dashboard_spec"] == result["dashboard_spec"]
    assert output["related_results"] == [{"interpretation": "Second metric", "assumptions": ["All"]}]
    assert '"other"' in output["targets"][0]["related_sql"][0]
    for changes in [{"revision": "v2"}, {"sql": result["sql"]},
                    {"sql": 'SELECT "secret" AS "other" FROM "purchases"'}]:
        result["related_results"] = [{**related, **changes}]
        assert local.read_plan(client, "abc")["status"] == "failed"

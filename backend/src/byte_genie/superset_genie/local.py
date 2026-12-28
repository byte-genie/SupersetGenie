"""Resolve a ByteGenie plan to read-only SQL for permitted SQL Lab datasets."""
import re

from sqlglot import exp, parse
from sqlglot.errors import ErrorLevel, SqlglotError
from sqlglot.optimizer.scope import traverse_scope

from .service import InvalidRequest, poll, query_credit_exhausted_message


def datasets():
    from superset import security_manager
    from superset.daos.dataset import DatasetDAO

    if not security_manager.can_access("can_read", "Dataset"):
        return []
    return [d for d in DatasetDAO.find_all() if not d.sql and security_manager.can_access_datasource(d)]

# Accept only read-only expressions emitted by the ByteGenie SQL compiler.
_ALLOWED = (
    exp.With, exp.CTE, exp.TableAlias, exp.Join, exp.Cast, exp.DataType,
    exp.Case, exp.If, exp.Not, exp.Is, exp.Null, exp.Nullif, exp.Coalesce, exp.Div, exp.Collate,
    exp.Select, exp.Distinct, exp.From, exp.Table, exp.Column, exp.Identifier, exp.Alias,
    exp.Where, exp.Group, exp.Order, exp.Ordered, exp.Limit, exp.Paren, exp.Literal, exp.Boolean, exp.Neg,
    exp.Add, exp.Sub, exp.Mul, exp.EQ, exp.NEQ, exp.GT, exp.GTE, exp.LT, exp.LTE,
    exp.And, exp.Or, exp.Sum, exp.Count, exp.Avg, exp.Min, exp.Max, exp.Star,
)
_DIALECTS = {"postgresql": "postgres", "sqlite": "sqlite", "mysql": "mysql"}


def parse_plan(sql):
    """Identify physical scans separately from ByteGenie's intermediate CTEs."""
    invalid = InvalidRequest("Expected one read-only ByteGenie query over physical datasets.")
    if not isinstance(sql, str) or any(t in sql for t in ("{{", "{%", "{#", "%(", "\\", "\x00")):
        raise invalid
    try:
        trees = parse(sql, read="postgres")
        if len(trees) != 1 or not isinstance(trees[0], exp.Select):
            raise invalid
        tree = trees[0]
        for node in tree.walk():
            if type(node) not in _ALLOWED or node.comments:
                raise invalid
            if isinstance(node, exp.Identifier) and not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9.]*", node.name):
                raise invalid
            if isinstance(node, exp.Star) and not (
                isinstance(node.parent, exp.Count)
                or (isinstance(node.parent, exp.Select) and isinstance(node.parent.parent, exp.CTE))
            ):
                raise invalid
            if isinstance(node, exp.Table) and (node.db or node.catalog or not isinstance(node.this, exp.Identifier)):
                raise invalid
            if isinstance(node, exp.With) and node.args.get("recursive"):
                raise invalid
            if isinstance(node, exp.Collate) and node.expression.name != "C":
                raise invalid

        fields = {}
        for scope in traverse_scope(tree):
            sources = scope.selected_sources
            if not scope.expression.expressions or not sources:
                raise invalid
            if any(isinstance(s, exp.Table) for _, s in sources.values()) and any(
                isinstance(e, exp.Star) for e in scope.expression.expressions
            ):
                raise invalid
            for _, source in sources.values():
                if isinstance(source, exp.Table):
                    fields.setdefault(source.name, set())
            for column in scope.columns:
                alias = column.table or (next(iter(sources)) if len(sources) == 1 else None)
                if alias not in sources:
                    raise invalid
                source = sources[alias][1]
                if isinstance(source, exp.Table):
                    fields[source.name].add(column.name)
        if not fields or any("." in name for name in fields):
            raise invalid
        return tree, fields
    except (SqlglotError, RecursionError, ValueError) as exc:
        raise invalid from exc


def permits_sql_lab(dataset):
    from superset import is_feature_enabled, security_manager

    if security_manager.get_guest_rls_filters(dataset):
        return False
    # SQL Lab applies row filters only when its RLS feature is enabled.
    return not security_manager.get_rls_filters(dataset) or (
        bool(dataset.schema) and is_feature_enabled("RLS_IN_SQLLAB")
    )


def _render_target(tree, dialect, schema):
    query = tree.copy()
    for scope in traverse_scope(query):
        for _, source in scope.selected_sources.values():
            if schema and isinstance(source, exp.Table):
                source.set("db", exp.to_identifier(schema, quoted=True))
    # Map PostgreSQL's bytewise text ordering to the target database.
    for collate in query.find_all(exp.Collate):
        if dialect == "sqlite":
            collate.set("expression", exp.to_identifier("BINARY", quoted=True))
        elif dialect == "mysql":
            collate.set("expression", exp.to_identifier("utf8mb4_bin", quoted=True))
    # Materialize shared CTEs on PostgreSQL so multi-branch aggregates do not
    # trigger exponential CTE re-inlining across joins.
    if dialect == "postgres":
        ref_counts = {}
        for tbl in query.find_all(exp.Table):
            if not tbl.db and not tbl.catalog:
                ref_counts[tbl.name] = ref_counts.get(tbl.name, 0) + 1
        for cte in query.find_all(exp.CTE):
            if ref_counts.get(cte.alias, 0) > 1 or len(list(query.find_all(exp.CTE))) > 8:
                cte.set("materialized", True)
    sql = query.sql(dialect=dialect, identify=True, pretty=True, unsupported_level=ErrorLevel.RAISE)
    if any(token in sql for token in ("{{", "{%", "{#", "%(")):
        raise InvalidRequest("Unsafe SQL template.")
    return sql


def targets(client, result, *, saving=False):
    spec = result.get("dashboard_spec")
    related = result.get("related_results", []) if spec else []
    if spec and (spec.get("version") != 1 or not spec.get("charts")
                 or len(spec.get("queries", [])) != 1 + len(related) or len(related) > 3):
        raise InvalidRequest("Unexpected visualization plan.")
    trees, fields = [], {}
    for i, item in enumerate([result, *related]):
        if any(item.get(k) != result.get(k) for k in ("model_id", "revision", "status")):
            raise InvalidRequest("The visualization queries belong to different models or revisions.")
        tree, used_fields = parse_plan(item.get("sql"))
        if spec:
            projected = tree.named_selects
            if (len(set(projected)) != len(projected)
                    or set(projected) != set(spec["queries"][i]["columns"])):
                raise InvalidRequest("Visualization fields differ from the SQL output.")
        trees.append(tree)
        for name, columns in used_fields.items():
            fields.setdefault(name, set()).update(columns)

    model = client.get_semantic_model(result["model_id"])
    if not result.get("revision") or result["revision"] != model.get("revision"):
        raise InvalidRequest("The model changed. Generate SQL again.")
    for name, used in fields.items():
        tables = [t for t in model.get("tables", []) if t["name"] == name]
        if len(tables) != 1 or not used <= {c["name"] for c in tables[0]["columns"]}:
            raise InvalidRequest("The plan uses a table or field outside this model.")

    groups = {}
    for dataset in datasets():
        name = dataset.table_name
        if name not in fields or not dataset.database.expose_in_sqllab:
            continue
        dialect = _DIALECTS.get(dataset.database.backend)
        columns = {c.column_name for c in dataset.columns if not c.expression and c.is_active is not False}
        if not dialect or not fields[name] <= columns or not permits_sql_lab(dataset):
            continue
        if saving:
            from superset import security_manager
            # SQL Lab row filters do not transfer to separately saved virtual datasets.
            if security_manager.get_rls_filters(dataset):
                continue
        key = (dataset.database_id, dataset.catalog, dataset.schema, dialect)
        groups.setdefault(key, {})[name] = dataset

    options = []
    names = ", ".join(fields)
    for (database_id, catalog, schema, dialect), matches in groups.items():
        if matches.keys() != fields.keys():
            continue
        first = matches[next(iter(fields))]
        try:
            statements = [_render_target(tree, dialect, schema) for tree in trees]
        except SqlglotError:
            continue
        label = " / ".join(filter(None, (first.database.database_name, catalog, schema, names)))
        options.append({
            "id": first.id, "label": label, "database_id": database_id,
            "catalog": catalog, "schema": schema, "sql": statements[0],
            **({"related_sql": statements[1:]} if related else {}),
        })
    if not options:
        raise InvalidRequest(
            f"No accessible SQL Lab connection matches all required tables ({names}) and fields "
            "in one catalog and schema. Check dataset permissions, row filters and database support."
        )
    return options


def read_plan(client, task_id):
    job = poll(client, task_id)
    if job.get("status") != "completed":
        if job.get("status") == "failed" and job.get("code") == 402:
            return {**job, "error": query_credit_exhausted_message()}
        return job
    result = job.get("result") or {}
    if result.get("status") == "needs_clarification":
        return job
    progress = {"logs": job["logs"]} if "logs" in job else {}
    if result.get("status") != "ready" or not result.get("model_id"):
        return {**progress, "status": "failed", "error": "No executable local plan returned."}
    try:
        options = targets(client, result)
    except InvalidRequest as exc:
        return {**progress, "status": "failed", "error": str(exc)}
    return {**progress, "status": "completed", "result": {
        "status": "ready", "model_id": result["model_id"], "targets": options,
        "interpretation": result.get("interpretation"), "assumptions": result.get("assumptions"),
        **({"dashboard_spec": result["dashboard_spec"], "related_results": [
            {key: item.get(key) for key in ("interpretation", "assumptions")}
            for item in result.get("related_results", [])
        ]} if result.get("dashboard_spec") else {}),
    }}

"""Convert portable ByteGenie plans into native Superset objects as the signed-in user."""
import hashlib
import json
import logging

from .local import targets
from .service import InvalidRequest, poll

logger = logging.getLogger(__name__)
_SERIES = {
    "bar": "echarts_timeseries_bar", "grouped_bar": "echarts_timeseries_bar",
    "stacked_bar": "echarts_timeseries_bar", "horizontal_bar": "echarts_timeseries_bar",
    "line": "echarts_timeseries_line", "area": "echarts_area",
}
_CATEGORIES = {"pie": "pie", "donut": "pie", "treemap": "treemap_v2", "funnel": "funnel"}


def chart_form(chart, dataset_id, columns):
    kind = chart["chart_type"]
    x, color, ys = chart.get("x"), chart.get("color_by"), chart.get("y", [])
    form = {"datasource": f"{dataset_id}__table", "adhoc_filters": [],
            "row_limit": chart.get("top_n") or 10000, "time_range": "No filter"}
    if kind == "table_only":
        return dict(form, viz_type="table", query_mode="raw", all_columns=columns)
    if (not ys or any(field not in columns for field in [x, color, *ys] if field is not None)
            or chart.get("size_by") or len(set(ys)) != len(ys)):
        raise InvalidRequest("Check the dimensions and measures for the requested visualization.")
    # A non-aggregated measure is already at the chart grain. Check uniqueness before saving.
    aggregate = {"none": "MAX", "mean": "AVG", "count": "COUNT", "sum": "SUM"}[chart["aggregation"]]
    metrics = [{"expressionType": "SIMPLE", "column": {"column_name": y},
                "aggregate": aggregate, "hasCustomLabel": True, "label": y,
                "optionName": f"metric_{i}"} for i, y in enumerate(ys)]
    if not x:
        if len(metrics) == 1 and not color:
            return dict(form, viz_type="big_number_total", metric=metrics[0])
        raise InvalidRequest("Choose a dimension or request one measure per KPI.")
    if chart.get("top_n"):
        form.update(orderby=[metrics[0]], order_desc=chart["sort_desc"])
    groups = [color] if color and color != x else []
    if kind in _SERIES:
        return dict(form, viz_type=_SERIES[kind], x_axis=x, metrics=metrics, groupby=groups,
                    stack="Stack" if kind == "stacked_bar" else None,
                    orientation="horizontal" if kind == "horizontal_bar" else "vertical",
                    show_legend=True, x_axis_sort="name", x_axis_sort_asc=True)
    if kind in _CATEGORIES and len(metrics) == 1 and not groups:
        return dict(form, viz_type=_CATEGORIES[kind], groupby=[x], metric=metrics[0],
                    donut=kind == "donut", show_legend=True)
    raise InvalidRequest("Unsupported chart configuration. Try a line, bar, area, pie, KPI or table.")


def layout(board, charts, datasets, spec):
    root, grid = "ROOT_ID", "GRID_ID"
    positions = {
        "DASHBOARD_VERSION_KEY": "v2",
        root: {"type": "ROOT", "id": root, "children": [grid]},
        grid: {"type": "GRID", "id": grid, "children": [], "parents": [root]},
        "HEADER_ID": {"type": "HEADER", "id": "HEADER_ID", "meta": {"text": board["title"]}},
    }
    selected = []
    for number, row in enumerate(board["rows"]):
        row_id = f"ROW-{number}"
        positions[grid]["children"].append(row_id)
        positions[row_id] = {"type": "ROW", "id": row_id, "children": [], "parents": [root, grid],
                             "meta": {"background": "BACKGROUND_TRANSPARENT"}}
        for tile in row:
            index = tile["chart_index"]
            chart = charts[index]
            selected.append((chart.id, spec["charts"][index]["query_index"]))
            key = f"CHART-{chart.id}"
            positions[row_id]["children"].append(key)
            positions[key] = {
                "id": key, "type": "CHART", "children": [], "parents": [root, grid, row_id],
                "meta": {"chartId": chart.id, "sliceName": chart.slice_name, "uuid": str(chart.uuid),
                         "width": tile["width"], "height": 32 if chart.viz_type == "big_number_total" else 50},
            }
    filters = []
    for column in board["filters"]:
        eligible = [q for _, q in selected if column in spec["queries"][q]["columns"]]
        if not eligible:
            raise InvalidRequest("A dashboard filter is missing its source column.")
        filters.append({
            "id": f"NATIVE_FILTER-{len(filters)}", "name": column, "filterType": "filter_select",
            "type": "NATIVE_FILTER", "defaultDataMask": {}, "cascadeParentIds": [],
            "controlValues": {"multiSelect": True, "enableEmptyFilter": False},
            "targets": [{"datasetId": datasets[eligible[0]].id, "column": {"name": column}}],
            "scope": {"rootPath": [root], "excluded": [cid for cid, q in selected if q not in eligible]},
            "chartsInScope": [cid for cid, q in selected if q in eligible],
        })
    return json.dumps(positions), json.dumps({
        "native_filter_configuration": filters, "cross_filters_enabled": board["cross_filter"],
        "global_chart_configuration": {"scope": {"rootPath": [root], "excluded": []},
                                       "chartsInScope": [cid for cid, _ in selected]},
    })


def _check_grain(dataset, form):
    """Avoid silently collapsing distinct rows into MAX when no aggregation was requested."""
    dimensions = list(dict.fromkeys([*form.get("groupby", []), *([form["x_axis"]] if "x_axis" in form else [])]))
    database = dataset.database
    with database.get_sqla_engine(catalog=dataset.catalog, schema=dataset.schema) as engine:
        quote = engine.dialect.identifier_preparer.quote_identifier
        group = " GROUP BY " + ", ".join(map(quote, dimensions)) if dimensions else ""
        sql = f"SELECT COUNT(*) FROM ({dataset.sql}) AS bg_rows{group} HAVING COUNT(*) > 1 LIMIT 1"
        with engine.connect() as connection:
            if connection.exec_driver_sql(sql).first():
                raise InvalidRequest("Multiple rows share a chart value. Specify an aggregation or more dimensions.")


def _save(spec, target, token):
    from superset import db
    from superset.commands.chart.create import CreateChartCommand
    from superset.commands.dashboard.create import CreateDashboardCommand
    from superset.commands.dataset.create import CreateDatasetCommand

    datasets, charts, boards = [], [], []
    for index, sql in enumerate([target["sql"], *target.get("related_sql", [])]):
        dataset = CreateDatasetCommand({
            "database": target["database_id"], "schema": target["schema"], "catalog": target["catalog"],
            "table_name": f"ByteGenie_{token}_{index + 1}", "sql": sql,
        }).run()
        db.session.flush()
        if set(spec["queries"][index]["columns"]) != {col.column_name for col in dataset.columns}:
            raise InvalidRequest("Superset returned different columns for this visualization.")
        datasets.append(dataset)
    for board in spec["dashboards"]:
        boards.append(CreateDashboardCommand({"dashboard_title": board["title"], "published": False}).run())
        db.session.flush()
    for index, chart in enumerate(spec["charts"]):
        q = chart["query_index"]
        dataset = datasets[q]
        form = chart_form(chart, dataset.id, spec["queries"][q]["columns"])
        if chart["chart_type"] != "table_only" and chart["aggregation"] == "none":
            _check_grain(dataset, form)
        memberships = [b.id for b, plan in zip(boards, spec["dashboards"])
                       if any(t["chart_index"] == index for row in plan["rows"] for t in row)]
        saved = CreateChartCommand({
            "slice_name": chart["title"], "viz_type": form["viz_type"], "params": json.dumps(form),
            "datasource_id": dataset.id, "datasource_type": "table", "dashboards": memberships,
        }).run()
        db.session.flush()
        charts.append(saved)
    for board, plan in zip(boards, spec["dashboards"]):
        board.position_json, board.json_metadata = layout(plan, charts, datasets, spec)
    return {"charts": [{"id": c.id, "title": c.slice_name} for c in charts],
            "dashboards": [{"id": b.id, "title": b.dashboard_title} for b in boards]}


def _matches_run(query, target):
    # SQL Lab can add LIMIT to executed_sql. Compare the actual submitted selection instead.
    return bool(query and query.status == "success" and not query.select_as_cta
                and query.database_id == target["database_id"]
                and query.schema == target["schema"] and query.catalog == target["catalog"]
                and query.sql.strip() == target["sql"].strip())


def _require_run(client_id, target):
    from flask import g
    from superset import db
    from superset.models.sql_lab import Query

    if not isinstance(client_id, str) or not client_id:
        raise InvalidRequest("Run the generated SQL in SQL Lab before saving visualizations.")
    query = db.session.query(Query).filter_by(client_id=client_id, user_id=g.user.id).one_or_none()
    if not _matches_run(query, target):
        raise InvalidRequest("Run the full, unchanged query on its original Superset connection.")


def _named_dashboards(spec, names):
    """Only dashboard titles may be edited on the reviewed server-side plan."""
    boards = spec["dashboards"]
    if not isinstance(names, list) or len(names) != len(boards):
        raise InvalidRequest("Provide one name per dashboard.")
    if any(not isinstance(name, str) or not name.strip() or len(name) > 255
           or any(ord(c) < 32 for c in name) for name in names):
        raise InvalidRequest("Dashboard names must contain 1 to 255 printable characters.")
    return {**spec, "dashboards": [
        {**board, "title": name.strip()} for board, name in zip(boards, names)
    ]}


def create_visuals(client, data):
    from superset import security_manager
    from superset.utils.decorators import transaction

    if (not isinstance(data, dict) or set(data) - {"client_id", "dashboard_names"} != {"task_id", "target_id"}
            or not isinstance(data["task_id"], str) or type(data["target_id"]) is not int):
        raise InvalidRequest("Select a completed task and a Superset dataset.")
    job = poll(client, data["task_id"])
    result = job.get("result") or {}
    spec = result.get("dashboard_spec")
    if job.get("status") != "completed" or result.get("status") != "ready" or not spec:
        raise InvalidRequest("No completed visualization plan for this task.")
    if "dashboard_names" in data:
        spec = _named_dashboards(spec, data["dashboard_names"])
    resources = ["Dataset", "Chart"] + (["Dashboard"] if spec["dashboards"] else [])
    if not all(security_manager.can_access("can_write", resource) for resource in resources):
        raise InvalidRequest("Superset write access is required for " + ", ".join(resources) + ".")
    # Re-read the owner-scoped plan and check every physical source on this write request.
    options = targets(client, result, saving=True)
    target = next((t for t in options if t["id"] == data["target_id"]), None)
    if not target:
        raise InvalidRequest("Select an authorized dataset without row filters for saved visualizations.")
    _require_run(data.get("client_id"), target)
    token = hashlib.sha256(data["task_id"].encode()).hexdigest()[:16]
    try:
        return transaction(on_error=None)(_save)(spec, target, token)
    except InvalidRequest:
        raise
    except Exception as exc:
        logger.exception("Superset visualization creation failed")
        raise InvalidRequest("Superset could not save these visualizations. Check the connection and permissions.") from exc

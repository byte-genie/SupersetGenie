import json
from types import SimpleNamespace

import pytest

from byte_genie.superset_genie.visuals import InvalidRequest, _matches_run, _named_dashboards, chart_form, layout


@pytest.mark.parametrize("kind,expected", [
    ("line", "echarts_timeseries_line"), ("stacked_bar", "echarts_timeseries_bar"),
    ("horizontal_bar", "echarts_timeseries_bar"), ("area", "echarts_area"),
    ("donut", "pie"), ("table_only", "table"), ("funnel", "funnel"),
])
def test_native_chart_forms(kind, expected):
    spec = dict(chart_type=kind, x="year", y=["sales"], aggregation="sum")
    result = chart_form(spec, 4, ["year", "sales"])
    assert result["viz_type"] == expected and result["datasource"] == "4__table"
    if kind != "table_only":
        metric = result.get("metric") or result["metrics"][0]
        assert metric["aggregate"] == "SUM" and metric["column"]["column_name"] == "sales"
        with pytest.raises(InvalidRequest):
            chart_form(spec, 4, ["year"])


def test_layout_uses_saved_ids_and_filters_only_compatible_queries():
    charts = [SimpleNamespace(id=i, uuid=str(i), viz_type="pie", slice_name=str(i)) for i in (4, 9)]
    board = dict(title="Sales", filters=["year"], cross_filter=True,
                 rows=[[dict(chart_index=1, width=8), dict(chart_index=0, width=4)]])
    spec = dict(charts=[dict(query_index=0), dict(query_index=1)],
                queries=[dict(columns=["year"]), dict(columns=["month"])])
    pos, meta = map(json.loads, layout(board, charts, [SimpleNamespace(id=20)], spec))
    assert pos["ROW-0"]["children"] == ["CHART-9", "CHART-4"]
    assert pos["CHART-4"]["meta"]["width"] == 4
    f = meta["native_filter_configuration"][0]
    assert f["targets"][0]["datasetId"] == 20 and f["scope"]["excluded"] == [9]
    assert meta["cross_filters_enabled"]

@pytest.mark.parametrize("change", [
    {"status": "failed"}, {"select_as_cta": True}, {"database_id": 2}, {"catalog": "other"},
    {"schema": "private"}, {"sql": "SELECT a FROM sales"}, {"sql": "SELECT a, b FROM sales LIMIT 1"},
])
def test_visuals_require_original_successful_sql_lab_run(change):
    target = dict(database_id=1, schema="main", catalog=None, sql="SELECT a, b FROM sales")
    row = dict(**target, executed_sql=target["sql"] + " LIMIT 1001", status="success", select_as_cta=False)
    assert _matches_run(SimpleNamespace(**row), target)
    assert not _matches_run(None, target)
    assert not _matches_run(SimpleNamespace(**{**row, **change}), target)


def test_names_only_change_the_planned_dashboard_titles():
    spec = {"dashboards": [{"title": "First", "rows": [[1]]}, {"title": "Second"}], "charts": [1]}
    edited = _named_dashboards(spec, ["  Annual income  ", "Assets"])
    assert edited["dashboards"] == [{"title": "Annual income", "rows": [[1]]}, {"title": "Assets"}]
    assert edited["charts"] == spec["charts"]
    assert spec["dashboards"][0]["title"] == "First"


@pytest.mark.parametrize("names", [None, "a", [], ["A", "B"], [3], ["   "], ["a" * 256], ["a\x00b"]])
def test_invalid_dashboard_names(names):
    with pytest.raises(InvalidRequest):
        _named_dashboards({"dashboards": [{"title": "Original"}]}, names)

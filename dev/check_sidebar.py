"""Run the built extension inside SQL Lab with simulated BI responses."""
import os
import re
import sys

from playwright.sync_api import expect, sync_playwright


def check(page):
    base = os.getenv("SUPERSET_URL", "http://localhost:8088").rstrip("/")
    endpoint = base + "/extensions/byte-genie/superset-genie/"
    logs = [{"message": "Checking the question.", "severity": "INFO",
             "timestamp": "2026-12-19T07:02:00Z"}]
    guidance = "Two charts side by side on a sales dashboard."
    saved = []
    charts = [{"id": 44, "title": "Sales"}, {"id": 45, "title": "Orders"}]
    dashboards = [{"id": 17, "title": "Sales overview"}]
    catalog = [{"model_id": "sales", "name": "Sales"}]
    builds = []
    submissions = []
    executions = []
    query = 'SELECT SUM("amount") AS "revenue" FROM "public"."orders"'
    targets = [
        {"id": i, "database_id": 1, "schema": "public", "catalog": None,
         "label": f"Sales {i} / public / orders", "sql": query}
        for i in (1, 2)
    ]
    requests = []

    def handle(route):
        path = route.request.url.removeprefix(endpoint)
        requests.append(path)
        if path == "models":
            route.fulfill(json={"models": catalog})
        elif path == "models/sales":
            route.fulfill(json={
                "model_id": "sales",
                "name": "Sales",
                "status": "ready",
                "tables": [{
                    "name": "orders",
                    "column_count": 3,
                    "columns": ["order_id", "account_id", "amount"],
                    "primary_key": ["order_id"],
                    "measures": ["paid_revenue"],
                    "calculated_columns": [],
                }],
                "relationships": [{
                    "from_table": "orders",
                    "from_columns": ["account_id"],
                    "to_table": "accounts",
                    "to_columns": ["account_id"],
                    "cardinality": "many-to-one",
                }],
                "review_url": "https://app.byte-genie.com/#agent/semantic_modelling_agent",
            })
        elif path == "sources":
            route.fulfill(json={"sources": [
                {"id": 10, "table": "accounts", "database_id": 1, "catalog": None, "schema": "public", "scope": "Sales 1 / public"},
                {"id": 11, "table": "orders", "database_id": 1, "catalog": None, "schema": "public", "scope": "Sales 1 / public"},
            ]})
        elif path == "build":
            assert route.request.method == "POST"
            assert route.request.headers.get("x-csrftoken")
            builds.append(route.request.post_data_json)
            catalog.append({"model_id": "ops", "name": "Customer Ops"})
            route.fulfill(json={"status": "accepted", "task_id": "build1", "dataset_id": "customer-ops-1", "version": 0})
        elif path == "builds/build1":
            if requests.count(path) == 1:
                route.fulfill(json={"status": "running", "logs": [{
                    "message": "Discovering schema, keys and relationships.",
                    "severity": "INFO",
                    "timestamp": "2026-12-19T07:03:00Z",
                }]})
            else:
                route.fulfill(json={"status": "completed", "result": {
                    "model_id": "ops",
                    "name": "Customer Ops",
                    "status": "ready",
                    "tables": [
                        {"name": "accounts", "column_count": 2, "columns": ["account_id", "name"],
                         "primary_key": ["account_id"], "measures": [], "calculated_columns": []},
                        {"name": "orders", "column_count": 3, "columns": ["order_id", "account_id", "amount"],
                         "primary_key": ["order_id"], "measures": ["total_amount"], "calculated_columns": []},
                    ],
                    "relationships": [{
                        "from_table": "orders",
                        "from_columns": ["account_id"],
                        "to_table": "accounts",
                        "to_columns": ["account_id"],
                        "cardinality": "many-to-one",
                    }],
                    "review_url": "https://app.byte-genie.com/#agent/semantic_modelling_agent",
                }})
        elif path == "plan":
            assert route.request.method == "POST"
            assert route.request.headers.get("x-csrftoken")
            body = route.request.post_data_json
            submissions.append(body)
            if body.get("presentation_guidance") == guidance:
                route.fulfill(json={"status": "accepted", "task_id": "guided"})
            elif body["question"] == "Revenue?":
                route.fulfill(json={"status": "accepted", "task_id": "clarify1"})
            elif body["question"] == "Unknown measure?":
                route.fulfill(json={"status": "accepted", "task_id": "fail1"})
            else:
                route.fulfill(json={"status": "accepted", "task_id": "local1"})
        elif path == "plans/clarify1":
            route.fulfill(json={"status": "completed", "result": {
                "model_id": "sales", "status": "needs_clarification", "questions": ["Which year?"],
            }})
        elif path == "plans/fail1":
            route.fulfill(json={"status": "failed", "error": "Analysis failed."})
        elif path == "plans/guided":
            route.fulfill(json={"status": "completed", "result": {
                "model_id": "sales", "status": "ready", "targets": [targets[1]],
                "dashboard_spec": {"charts": [{"title": "Sales"}, {"title": "Orders"}],
                                   "dashboards": dashboards},
            }})
        elif path == "visuals":
            assert route.request.headers.get("x-csrftoken")
            saved.append(route.request.post_data_json)
            route.fulfill(json={"charts": charts, "dashboards": dashboards})
        elif path == "plans/local1":
            if requests.count(path) == 1:
                route.fulfill(json={"status": "running", "logs": logs})
            else:
                route.fulfill(json={"status": "completed", "logs": logs, "result": {
                    "model_id": "sales", "status": "ready", "targets": targets,
                    "assumptions": ["Paid orders only"],
                    "interpretation": "Summed paid order revenue.",
                }})
        else:
            route.abort()

    def execute(route):
        assert route.request.headers.get("x-csrftoken")
        body = route.request.post_data_json
        executions.append(body)
        if len(executions) == 1:
            route.fulfill(status=403, json={"message": "denied"})
        else:
            columns = [{"name": "revenue", "column_name": "revenue", "type": "INT",
                        "type_generic": 0, "is_dttm": False}]
            route.fulfill(json={
                "query_id": 42, "status": "success", "data": [{"revenue": 135}],
                "columns": columns, "selected_columns": columns, "expanded_columns": [],
                "query": {
                    "id": body["client_id"], "state": "success", "rows": 1,
                    "dbId": body["database_id"], "tab": body["tab"], "sql": body["sql"],
                    "sqlEditorId": body["sql_editor_id"], "progress": 100,
                    "schema": body["schema"], "executedSql": body["sql"] + "\nLIMIT 1001",
                    "queryId": 42, "serverId": 42, "extra": {},
                },
            })

    page.set_default_timeout(30000)
    expect.set_options(timeout=15000)
    popups = []
    page.on("popup", popups.append)

    def visual(route):
        route.fulfill(content_type="text/html", body="Test visual")

    for url in ("/superset/dashboard/17/", "/explore/?slice_id=44*", "/explore/?slice_id=45*"):
        page.context.route(base + url, visual)
    page.route(base + "/api/v1/sqllab/execute/", execute)
    page.route(endpoint + "**", handle)
    login = page.request.get(base + "/login/", timeout=60000)
    csrf = re.search('name="csrf_token"[^>]*value="([^"]+)"', login.text())[1]
    signed_in = page.request.post(base + "/login/", form={
        "csrf_token": csrf, "username": "admin", "password": sys.stdin.readline().strip(),
    }, max_redirects=0, timeout=60000)
    assert signed_in.status == 302 and "/login" not in signed_in.headers.get("location", "")
    page.goto(base + "/sqllab/")
    panel = page.get_by_role("complementary", name="ByteGenie")
    question = panel.get_by_label("Question", exact=True)
    generate = panel.get_by_role("button", name="Generate SQL")
    expect(panel.get_by_label("Semantic model")).to_have_value("sales", timeout=20000)
    expect(generate).to_be_disabled()
    expect(panel.get_by_role("button", name="Build semantic model")).to_be_enabled()
    summary_btn = panel.get_by_role("button", name="Model summary")
    expect(summary_btn).to_have_attribute("aria-expanded", "false")
    allow = panel.get_by_label("Allow assumptions")
    expect(allow).to_be_checked()
    allow.uncheck()
    question.fill("Revenue?")
    question.press("Control+Enter")
    expect(panel).to_contain_text("Which year?")
    question.fill("Unknown measure?")
    generate.click()
    expect(panel).to_contain_text("Analysis failed.")
    assert submissions == [
        {"model_id": "sales", "question": "Revenue?", "allow_assumptions": False},
        {"model_id": "sales", "question": "Unknown measure?", "allow_assumptions": False},
    ]
    assert requests.count("models") == 1 and "build" not in requests and "sources" not in requests and "models/sales" not in requests
    summary_btn.click()
    expect(summary_btn).to_have_attribute("aria-expanded", "true")
    expect(panel.get_by_text("1 table(s) · 1 relationship(s) · 1 measure(s)")).to_be_visible()
    expect(panel.get_by_role("link", name="Review in ByteGenie ↗")).to_have_attribute(
        "href", "https://app.byte-genie.com/#agent/semantic_modelling_agent")
    summary_btn.click()
    expect(summary_btn).to_have_attribute("aria-expanded", "false")

    panel.get_by_role("button", name="Build semantic model").click()
    expect(panel.get_by_label("Superset connection")).to_have_value("Sales 1 / public")
    create_btn = panel.get_by_role("button", name="Create semantic model")
    expect(create_btn).to_be_disabled()
    panel.get_by_role("button", name="Select all").click()
    panel.get_by_label("Model name").fill("Customer Ops")
    panel.get_by_label("Business rules", exact=False).fill("Paid orders have amount > 0.")
    with page.expect_response(endpoint + "builds/build1"):
        create_btn.click()
    expect(panel.get_by_role("log", name="Discovery events")).to_contain_text(
        "Discovering schema, keys and relationships.")
    expect(panel.get_by_text("Semantic model ready: Customer Ops")).to_be_visible()
    expect(panel.get_by_text("2 table(s) · 1 relationship(s) · 1 measure(s)")).to_be_visible()
    expect(panel.get_by_role("link", name="Review in ByteGenie ↗")).to_be_visible()
    assert builds == [{
        "name": "Customer Ops",
        "dataset_ids": [10, 11],
        "rules": "Paid orders have amount > 0.",
    }]
    panel.get_by_role("button", name="Use this model").click()
    expect(panel.get_by_label("Semantic model")).to_have_value("ops")
    panel.get_by_label("Semantic model").select_option("sales")
    question.fill("Total amount?")
    with page.expect_response(endpoint + "plans/local1"):
        generate.click()
    expect(panel).to_contain_text("Analyzing your question… (")
    expect(panel.get_by_role("button", name="Cancel")).to_be_visible()
    events = panel.get_by_role("log", name="Query events")
    expect(events).to_contain_text("Checking the question.")
    toggle = panel.get_by_role("button", name="Query Progress Logs")
    toggle.click()
    expect(events).to_be_hidden()
    toggle.click()
    expect(events.get_by_text("Checking the question.")).to_have_count(1)
    expect(events).to_contain_text("SQL ready for review.")
    dataset = panel.get_by_label("Superset dataset", exact=True)
    expect(dataset).to_have_value("")
    review_btn = panel.get_by_role("button", name="Review assumptions")
    interp_btn = panel.get_by_role("button", name="How ByteGenie interpreted your question")
    expect(review_btn).to_have_attribute("aria-expanded", "false")
    expect(interp_btn).to_have_attribute("aria-expanded", "false")
    expect(panel.get_by_text("Paid orders only")).to_be_hidden()
    expect(panel.get_by_text("Summed paid order revenue.")).to_be_hidden()
    assert panel.evaluate("""el => {
        const execSec = el.querySelector('[aria-label="Local execution"]');
        const revSec = el.querySelector('[aria-label="Review assumptions"]');
        const intSec = el.querySelector('[aria-label="How ByteGenie interpreted your question"]');
        return Boolean(
            execSec && revSec && intSec &&
            (execSec.compareDocumentPosition(revSec) & Node.DOCUMENT_POSITION_FOLLOWING) &&
            (revSec.compareDocumentPosition(intSec) & Node.DOCUMENT_POSITION_FOLLOWING)
        );
    }""")
    review_btn.click()
    expect(review_btn).to_have_attribute("aria-expanded", "true")
    expect(panel.get_by_text("Paid orders only")).to_be_visible()
    expect(panel.get_by_text("Summed paid order revenue.")).to_be_hidden()
    interp_btn.click()
    expect(interp_btn).to_have_attribute("aria-expanded", "true")
    expect(panel.get_by_text("Summed paid order revenue.")).to_be_visible()
    review_btn.click()
    interp_btn.click()
    expect(panel.get_by_text("Paid orders only")).to_be_hidden()
    expect(panel.get_by_text("Summed paid order revenue.")).to_be_hidden()
    run = panel.get_by_text("Run in Superset", exact=True)
    expect(run).to_have_count(0)
    tabs_before = page.evaluate("() => window.superset.sqlLab.getTabs().map(t => t.id)")
    new_tabs = []

    def choose_target(target_id):
        dataset.select_option(str(target_id))
        expect(run).to_be_enabled()
        tab = page.evaluate("""async () => {
            const tab = window.superset.sqlLab.getCurrentTab();
            return {id: tab.id, database: tab.databaseId, schema: tab.schema,
                    sql: (await tab.getEditor()).getValue()};
        }""")
        assert tab["id"] not in tabs_before + new_tabs
        new_tabs.append(tab["id"])
        expect(events.get_by_text("Opened the query in SQL Lab.")).to_have_count(len(new_tabs))
        assert tab["sql"] == query and tab["database"] == 1 and tab["schema"] == "public"
        expect(panel.get_by_text(query)).to_have_count(0)

    try:
        choose_target(1)
        assert not executions
        with page.expect_response(base + "/api/v1/sqllab/execute/") as denied:
            run.click()
        assert denied.value.status == 403
        expect(events).to_contain_text("Query failed. See SQL Lab for details.")
        choose_target(2)
        page.evaluate("() => window.superset.sqlLab.setActivePanel('History')")
        with page.expect_response(base + "/api/v1/sqllab/execute/"):
            run.click()
        expect(page.get_by_text("135", exact=True).first).to_be_visible()
        expect(events.get_by_text("Running query in SQL Lab.")).to_have_count(2)
        expect(events).to_contain_text("Query completed in SQL Lab.")
        expect(panel.get_by_text("135", exact=True)).to_have_count(0)
        expect(panel.get_by_role("table")).to_have_count(0)
        assert page.evaluate("() => window.superset.sqlLab.getActivePanel().id") == "Results"
        assert [e["database_id"] for e in executions] == [1, 1]
        assert [e["sql_editor_id"] for e in executions] == new_tabs
        assert all(e["sql"] == query and e["schema"] == "public" and not e.get("catalog")
                   for e in executions)
        assert set(tabs_before) <= set(page.evaluate("() => window.superset.sqlLab.getTabs().map(t => t.id)"))
    finally:
        for tab_id in reversed(new_tabs):
            page.evaluate("id => window.superset.sqlLab.closeTab(id)", tab_id)
    assert requests.count("plan") == 3
    question.fill("Another question")
    expect(panel.get_by_text("135", exact=True)).to_have_count(0)
    expect(panel.get_by_label("Visualization Instructions", exact=False)).to_have_value("")
    panel.get_by_label("Visualization Instructions", exact=False).fill(guidance)
    with page.expect_response(lambda r: r.url == base + "/tabstateview/" and r.request.method == "POST",
                              timeout=30000) as persisted:
        generate.click()
    assert persisted.value.ok
    guided_run = panel.get_by_role("button", name="Visualize data")
    expect(guided_run).to_be_enabled()
    guided_tab = page.evaluate("() => window.superset.sqlLab.getCurrentTab().id")
    try:
        name = panel.get_by_label("Dashboard name", exact=True)
        expect(name).to_have_value("Sales overview")
        name.fill("   ")
        expect(guided_run).to_be_disabled()
        name.fill("Sales by region")
        assert not saved
        guided_run.click()
        expect(events).to_contain_text("Visualizations saved in Superset.")
        assert str(executions[-1]["sql_editor_id"]) != guided_tab
        open_btn = panel.get_by_role("link", name="Open Sales overview ↗")
        expect(open_btn).to_have_attribute("href", "/superset/dashboard/17/")
        expect(open_btn).to_have_attribute("target", "_blank")
        with page.context.expect_page(timeout=10000) as new_tab:
            open_btn.click()
        new_tab.value.close()
        expect(panel.get_by_role("link", name="Sales overview", exact=True)).to_have_attribute("href", "/superset/dashboard/17/")
        expect(panel.get_by_role("link", name="Orders", exact=True)).to_have_attribute("href", "/explore/?slice_id=45")
        assert saved == [{"dashboard_names": ["Sales by region"], "task_id": "guided", "target_id": 2, "client_id": executions[-1]["client_id"]}]
    finally:
        if guided_tab not in tabs_before:
            page.evaluate("id => window.superset.sqlLab.closeTab(id)", guided_tab)
    question.fill("Sales by month?")
    generate.click()
    expect(guided_run).to_be_enabled()
    native_tab = page.evaluate("() => window.superset.sqlLab.getCurrentTab().id")
    try:
        page.evaluate("() => window.superset.sqlLab.executeQuery({sql: 'SELECT 1'})")
        expect(events).to_contain_text("Visualizations skipped.")
        assert len(saved) == 1
        with page.expect_response(endpoint + "visuals"):
            page.evaluate("() => window.superset.sqlLab.executeQuery()")
        expect(panel.get_by_role("link", name="Open Sales overview ↗")).to_be_visible()
        assert saved[1] == {"dashboard_names": ["Sales overview"], "task_id": "guided", "target_id": 2, "client_id": executions[-1]["client_id"]}
        page.evaluate("() => window.superset.sqlLab.executeQuery()")
        expect(events.get_by_text("Query completed in SQL Lab.")).to_have_count(3)
        assert len(saved) == 2
    finally:
        if native_tab not in tabs_before:
            page.evaluate("id => window.superset.sqlLab.closeTab(id)", native_tab)
    assert len(page.context.pages) == 1
    dashboards.clear()
    for count in [2, 1]:
        del charts[count:]
        question.fill(f"Show {count} charts")
        generate.click()
        expect(guided_run).to_be_enabled()
        chart_tab = page.evaluate("() => window.superset.sqlLab.getCurrentTab().id")
        try:
            guided_run.click()
            if count == 1:
                expect(panel.get_by_role("link", name="Open Sales ↗")).to_have_attribute("href", "/explore/?slice_id=44")
            else:
                expect(panel.locator("iframe")).to_have_count(2)
                for chart in charts:
                    expect(panel.get_by_title(chart["title"])).to_have_attribute(
                        "src", f"/explore/?slice_id={chart['id']}&standalone=1")
            expect(panel.get_by_role("link", name="Sales", exact=True)).to_be_visible()
        finally:
            if chart_tab not in tabs_before:
                page.evaluate("id => window.superset.sqlLab.closeTab(id)", chart_tab)
    page.reload()
    expect(panel.get_by_label("Question", exact=True)).to_have_value("Show 1 charts", timeout=20000)
    print("SQL Lab sidebar checks passed")


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        try:
            check(browser.new_page())
        finally:
            browser.close()

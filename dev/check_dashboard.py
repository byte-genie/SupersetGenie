"""Live dynamics-zoho-hrstop smoke test. Creates a draft dashboard and two charts."""
import os
import re
import sys

from playwright.sync_api import expect, sync_playwright


def check(page):
    base = os.getenv("SUPERSET_URL", "http://localhost:8088").rstrip("/")
    login = page.request.get(base + "/login/")
    csrf = re.search('name="csrf_token"[^>]*value="([^"]+)"', login.text())[1]
    signed_in = page.request.post(base + "/login/", form={
        "csrf_token": csrf, "username": "admin", "password": sys.stdin.readline().strip(),
    })
    assert "/login" not in signed_in.url
    page.on("pageerror", lambda e: print("Page error", str(e)[:180]))
    page.goto(base + "/sqllab/")
    panel = page.get_by_role("complementary", name="ByteGenie")
    try:
        models = panel.get_by_label("Semantic model")
        demo = models.locator("option").filter(has_text=re.compile("dynamics-zoho-hrstop", re.I))
        expect(demo).to_have_count(1, timeout=45000)
        models.select_option(value=demo.get_attribute("value"))
        panel.get_by_label("Question", exact=True).fill(
            "Show active account count and total revenue by country in dynamics_accounts."
        )
        panel.get_by_label("Visualization Instructions").fill(
            "Make a dashboard with active account count bars and total revenue bars side by side. "
            "Add an address1_country filter."
        )
        # Superset assigns a separate tabViewId on persistence. Reproduce a user
        # who reviews the SQL before running rather than clicking immediately.
        with page.expect_response(lambda r: r.url == base + "/tabstateview/" and r.request.method == "POST",
                                  timeout=300000) as persisted:
            panel.get_by_text("Generate SQL", exact=True).click()
            print("dynamics-zoho-hrstop submitted")
        assert persisted.value.ok
        run = panel.get_by_role("button", name="Visualize data")
        run.or_(panel.get_by_role("alert")).or_(
            panel.get_by_label("Superset dataset")
        ).first.wait_for(timeout=300000)
        dataset = panel.get_by_label("Superset dataset")
        if dataset.is_visible() and not dataset.input_value():
            dataset.select_option(index=1)
        expect(run).to_be_enabled(timeout=12000)
        title = "Dynamics Accounts by Country"
        name = panel.get_by_label("Dashboard name", exact=True)
        expect(name).not_to_have_value("")
        name.fill(title)
        print("Running SQL Lab query")
        editor = page.evaluate("() => window.superset.sqlLab.getCurrentTab().id")
        with page.expect_response("**/superset-genie/visuals", timeout=90000) as saved:
            with page.expect_request("**/sqllab/execute/") as query:
                run.click()
            persisted_id = query.value.post_data_json["sql_editor_id"]
            print("Editor", editor, "persisted as", persisted_id)
            assert str(persisted_id) != editor
        assert saved.value.ok, saved.value.status
        data = saved.value.json()
        board_id = data["dashboards"][0]["id"]
        assert data["dashboards"][0]["title"] == title
        assert len(data["charts"]) == 2
        with page.expect_popup(timeout=30000) as popup_info:
            panel.get_by_role("link", name=f"Open {title} ↗").click()
        board_page = popup_info.value
        expect(board_page).to_have_url(re.compile(rf".*/superset/dashboard/{board_id}/.*"), timeout=30000)
        expect(board_page.get_by_text(title, exact=True).first).to_be_visible(timeout=30000)
        print("Opened dashboard in new tab", board_page.url, title)
        for chart in data["charts"]:
            container = board_page.locator(f'#chart-id-{chart["id"]}')
            expect(container.locator("canvas, svg").first).to_be_visible(timeout=45000)
            print("Rendered", chart["id"], chart["title"])
    except Exception:
        print("Last state", page.url, (panel if panel.is_visible() else page.locator("body")).inner_text()[-1250:])
        raise


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        try:
            check(browser.new_page(viewport={"width": 1440, "height": 950}))
        finally:
            browser.close()

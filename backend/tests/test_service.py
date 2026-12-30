import io
from types import SimpleNamespace
from urllib.error import HTTPError, URLError

import pytest
from flask import Flask, g

from byte_genie.superset_genie import client as http_client
from byte_genie.superset_genie.client import ByteGenieClient, ByteGenieError
from byte_genie.superset_genie.service import poll, respond, submit


@pytest.fixture
def api(monkeypatch):
    app = Flask(__name__)
    app.config.update(BYTEGENIE_API_KEYS={"alice": "alice-key", "bob": "bob-key"},
                      BYTEGENIE_API_URL="http://localhost:8080")
    calls = []

    def send(self, method, path, payload=None, **kwargs):
        calls.append((self.api_key, method, path, payload))
        if method == "POST":
            return {"status": "accepted", "task_id": "abc"}
        return {"status": "completed", "result": {"assumptions": ["Active only"]}}

    monkeypatch.setattr(ByteGenieClient, "_request", send)
    with app.test_request_context():
        g.user = SimpleNamespace(username="alice")
        yield calls


@pytest.mark.parametrize("allow", [None, False, True])
def test_submit_once_and_poll(api, allow):
    body = {"question": "  Count orders  ", "model_id": "sales"}
    if allow is not None:
        body["allow_assumptions"] = allow
    accepted = respond(submit, body)
    assert accepted.json["status"] == "accepted"
    response = respond(poll, accepted.json["task_id"])
    assert response.json["result"]["assumptions"] == ["Active only"]
    assert response.cache_control.no_store
    expected = {"question": "Count orders", "model_id": "sales", "sql_target": "superset"}
    if allow:
        expected["allow_assumptions"] = True
    assert api == [
        ("alice-key", "POST", "/v1/bi/plan?async=true", expected),
        ("alice-key", "GET", "/v1/tasks/abc", None),
    ]


def test_credentials_follow_current_user(api):
    g.user.username = "bob"
    respond(ByteGenieClient.list_semantic_models)
    assert api == [("bob-key", "GET", "/v1/semantic-models", None)]
    g.user.username = "carol"
    assert respond(poll, "abc")[1] == 403
    assert len(api) == 1


@pytest.mark.parametrize("override", [
    {"question": " "}, {"model_id": "../a"}, {"question": "q" * 8193},
    {"allow_assumptions": "true"}, {"include_sql": True},
    {"api_key": "foreign"}, {"base_url": "http://other"},
])
def test_reject_invalid_requests_before_network(api, override):
    data = dict({"model_id": "abc", "question": "How many?"}, **override)
    assert respond(submit, data)[1] == 400
    assert respond(poll, "../models")[1] == 400
    assert not api


@pytest.mark.parametrize("status, expected", [(401, 403), (404, 404), (429, 429), (500, 502)])
def test_strip_upstream_errors(api, status, expected):
    def failure(client):
        raise ByteGenieError("private", status_code=status)

    response, code = respond(failure)
    assert code == expected
    assert "private" not in response.get_data(as_text=True)


def test_demo_key_surfaces_actionable_signup_and_rate_limit_messages():
    app = Flask(__name__)
    app.config.update(
        BYTEGENIE_API_KEYS={"admin": "bg_demo_dynamics_zoho_hrstop_v1"},
        BYTEGENIE_API_URL="https://api.byte-genie.com",
    )
    with app.test_request_context():
        g.user = SimpleNamespace(username="admin")

        def forbidden(_client):
            raise ByteGenieError("upstream detail", status_code=403)

        def throttled(_client):
            raise ByteGenieError("upstream detail", status_code=429)

        def unauthorized(_client):
            raise ByteGenieError("upstream detail", status_code=401)

        res_403, code_403 = respond(forbidden)
        assert code_403 == 403
        assert "dynamics-zoho-hrstop" in res_403.json["message"]
        assert "https://www.byte-genie.com/#get-api-key" in res_403.json["message"]
        assert "upstream detail" not in res_403.json["message"]

        res_429, code_429 = respond(throttled)
        assert code_429 == 429
        assert "https://www.byte-genie.com/#get-api-key" in res_429.json["message"]
        assert "upstream detail" not in res_429.json["message"]

        res_401, code_401 = respond(unauthorized)
        assert code_401 == 403
        assert res_401.json["message"] == "Check your ByteGenie access and API key."


def test_credit_exhaustion_402_maps_discovery_and_query_messages():
    from byte_genie.superset_genie.local import read_plan
    from byte_genie.superset_genie.modeling import read_build

    app = Flask(__name__)
    app.config.update(
        BYTEGENIE_API_KEYS={"alice": "bg_free_key_123"},
        BYTEGENIE_API_URL="https://api.byte-genie.com",
    )
    with app.test_request_context():
        g.user = SimpleNamespace(username="alice")

        def build(_client):
            raise ByteGenieError("raw internal ledger payload", status_code=402)

        def query_op(_client):
            raise ByteGenieError("raw internal ledger payload", status_code=402)

        res_discover, code_discover = respond(build)
        assert code_discover == 402
        assert res_discover.json["message"] == (
            "You have used all your free semantic model builds. "
            "Upgrade your plan at https://app.byte-genie.com/#subscriptions "
            "to build more custom semantic models."
        )
        assert "raw internal ledger payload" not in res_discover.json["message"]

        res_query, code_query = respond(query_op)
        assert code_query == 402
        assert res_query.json["message"] == (
            "You have used all your free BI query credits. "
            "Upgrade your plan at https://app.byte-genie.com/#subscriptions "
            "to continue asking new questions."
        )
        assert "raw internal ledger payload" not in res_query.json["message"]

        class FailedTaskClient:
            def get_analysis_task(self, _task_id):
                return {"status": "failed", "code": 402, "error": "internal upstream 402"}

        assert read_build(FailedTaskClient(), "task123")["error"] == (
            "You have used all your free semantic model builds. "
            "Upgrade your plan at https://app.byte-genie.com/#subscriptions "
            "to build more custom semantic models."
        )
        assert read_plan(FailedTaskClient(), "task123")["error"] == (
            "You have used all your free BI query credits. "
            "Upgrade your plan at https://app.byte-genie.com/#subscriptions "
            "to continue asking new questions."
        )


def test_visualization_guidance(api):
    data = {"model_id": "sales", "question": "Sales by year?",
            "presentation_guidance": "  Two charts.  "}
    respond(submit, data)
    assert api[0][-1]["presentation_guidance"] == "Two charts."
    assert respond(submit, {**data, "presentation_guidance": "x" * 2001})[1] == 400


def test_http_client_headers_and_error_mapping(monkeypatch):
    seen = {}

    class DummyResp:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return b'{"models": []}'

    def fake_urlopen(req, timeout):
        seen["url"] = req.full_url
        seen["method"] = req.get_method()
        seen["headers"] = dict(req.header_items())
        seen["timeout"] = timeout
        return DummyResp()

    monkeypatch.setattr(http_client, "urlopen", fake_urlopen)
    c = ByteGenieClient("http://localhost:8080/", api_key="secret-key", timeout=30)
    assert c.list_semantic_models() == {"models": []}
    assert seen["url"] == "http://localhost:8080/v1/semantic-models"
    assert seen["headers"]["Authorization"] == "Bearer secret-key"
    assert seen["headers"]["X-api-key"] == "secret-key"

    def raise_http(req, timeout):
        raise HTTPError(req.full_url, 429, "Too Many Requests", {}, io.BytesIO(b"rate limit"))

    monkeypatch.setattr(http_client, "urlopen", raise_http)
    with pytest.raises(ByteGenieError) as exc_info:
        c.list_semantic_models()
    assert exc_info.value.status_code == 429 and exc_info.value.retryable is True

    def raise_url(req, timeout):
        raise URLError("connection refused")

    monkeypatch.setattr(http_client, "urlopen", raise_url)
    with pytest.raises(ByteGenieError) as exc_info2:
        c.list_semantic_models()
    assert exc_info2.value.status_code is None and exc_info2.value.retryable is True

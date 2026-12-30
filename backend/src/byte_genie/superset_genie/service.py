"""Per-user ByteGenie API access, SQL planning and asynchronous tasks."""
import re

from flask import current_app, g, jsonify

from .client import ByteGenieClient, ByteGenieError


DEMO_KEY_PREFIX = "bg_demo_"
DEMO_SCOPE_MESSAGE = (
    "The bundled demo key only supports the dynamics-zoho-hrstop starter model. "
    "Get a free API key at https://www.byte-genie.com/#get-api-key to build or query custom semantic models."
)
DEMO_RATE_LIMIT_MESSAGE = (
    "Public demo rate limit reached. Wait a moment or get a free API key at https://www.byte-genie.com/#get-api-key."
)


def _subscriptions_url() -> str:
    base = str(current_app.config.get("BYTEGENIE_APP_URL") or "https://app.byte-genie.com").strip().rstrip("/")
    if not base.startswith(("https://", "http://")):
        base = "https://app.byte-genie.com"
    return f"{base}/#subscriptions"


def discovery_credit_exhausted_message() -> str:
    return (
        "You have used all your free semantic model builds. "
        f"Upgrade your plan at {_subscriptions_url()} to build more custom semantic models."
    )


def query_credit_exhausted_message() -> str:
    return (
        "You have used all your free BI query credits. "
        f"Upgrade your plan at {_subscriptions_url()} to continue asking new questions."
    )


class InvalidRequest(ValueError):
    pass


def is_demo_api_key(api_key: str | None) -> bool:
    return isinstance(api_key, str) and api_key.strip().startswith(DEMO_KEY_PREFIX)


def submit(client, data):
    allowed = {"question", "model_id", "allow_assumptions", "presentation_guidance"}
    if not isinstance(data, dict) or data.keys() - allowed:
        raise InvalidRequest("Supply a model and a question.")
    question = data.get("question")
    model = data.get("model_id")
    allow = data.get("allow_assumptions", False)
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 8192:
        raise InvalidRequest("Enter a question of up to 8,192 characters.")
    if (not isinstance(model, str) or model in {".", ".."}
            or not re.fullmatch(r"[^,/\\\s]{1,256}", model)):
        raise InvalidRequest("Choose a valid semantic model.")
    if not isinstance(allow, bool):
        raise InvalidRequest("Allow assumptions must be a boolean.")
    options = {}
    if "presentation_guidance" in data:
        guidance = data["presentation_guidance"]
        if not isinstance(guidance, str) or not 1 <= len(guidance.strip()) <= 2000:
            raise InvalidRequest("Enter up to 2,000 characters of visualization instructions.")
        options["presentation_guidance"] = guidance.strip()
    return client.plan_data(
        question.strip(), model_id=model, wait=False, sql_target="superset",
        allow_assumptions=allow, **options,
    )


def poll(client, task_id):
    if not re.fullmatch("[a-zA-Z0-9]{1,128}", task_id):
        raise InvalidRequest("Invalid task ID.")
    return client.get_analysis_task(task_id)


def respond(operation, *args):
    config = current_app.config
    key = config.get("BYTEGENIE_API_KEYS", {}).get(g.user.username)
    base_url = config.get("BYTEGENIE_API_URL")
    if not key or not base_url:
        return jsonify(message="ByteGenie is not configured for this Superset user."), 403
    client = ByteGenieClient(base_url, api_key=key, timeout=45)
    try:
        data = operation(client, *args)
    except InvalidRequest as exc:
        return jsonify(message=str(exc)), 400
    except ByteGenieError as exc:
        # Upstream HTTP errors can include raw server responses. Never relay them.
        status = exc.status_code
        demo = is_demo_api_key(key)
        if status == 402:
            is_discovery = (
                getattr(operation, "__name__", "") == "build"
                or "semantic model builds" in str(exc)
            )
            message = (
                discovery_credit_exhausted_message()
                if is_discovery
                else query_credit_exhausted_message()
            )
            return jsonify(message=message), 402
        if status == 403 and demo:
            return jsonify(message=DEMO_SCOPE_MESSAGE), 403
        if status in (401, 403):
            return jsonify(message="Check your ByteGenie access and API key."), 403
        if status == 404:
            return jsonify(message="Dataset, model or task unavailable. The task may have expired."), 404
        if status == 429:
            message = DEMO_RATE_LIMIT_MESSAGE if demo else "ByteGenie is busy. Try again shortly."
            return jsonify(message=message), 429
        if status in (400, 422):
            return jsonify(message="ByteGenie could not process this request."), 400
        return jsonify(message="ByteGenie is temporarily unavailable."), 502
    except (OSError, ValueError):
        return jsonify(message="Could not read the ByteGenie response."), 502
    if not isinstance(data, dict):
        return jsonify(message="Unexpected ByteGenie response."), 502
    response = jsonify(data)
    response.headers["Cache-Control"] = "private, no-store"
    return response

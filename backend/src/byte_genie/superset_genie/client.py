"""Lightweight stdlib HTTP client for ByteGenie v1 BI and semantic-model endpoints."""
from __future__ import annotations

import json
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

Transport = Callable[[str, str, dict[str, Any] | None, dict[str, str]], dict[str, Any]]


class ByteGenieError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None, retryable: bool = False):
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


class ByteGenieClient:
    def __init__(
        self,
        base_url: str,
        *,
        api_key: str | None = None,
        timeout: float = 45.0,
        transport: Transport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout
        self._transport = transport

    def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        *,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        headers = {"Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
            headers["X-API-Key"] = self.api_key
        if self._transport:
            return self._transport(method, path, payload, headers)
        body = None
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = Request(f"{self.base_url}{path}", data=body, headers=headers, method=method)
        try:
            with urlopen(req, timeout=self.timeout if timeout is None else timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise ByteGenieError(
                f"ByteGenie returned HTTP {exc.code}: {detail}",
                status_code=exc.code,
                retryable=exc.code in {429, 502, 503, 504},
            ) from exc
        except URLError as exc:
            raise ByteGenieError(f"Could not reach ByteGenie: {exc.reason}", retryable=True) from exc

    def list_semantic_models(self) -> dict[str, Any]:
        return self._request("GET", "/v1/semantic-models")

    def get_semantic_model(self, model_id: str) -> dict[str, Any]:
        model_id = model_id.strip()
        if not model_id or model_id in {".", ".."} or "/" in model_id:
            raise ValueError("Invalid model ID")
        return self._request("GET", "/v1/semantic-models/" + quote(model_id, safe=""))

    def get_analysis_task(self, task_id: str) -> dict[str, Any]:
        if not task_id.isalnum():
            raise ValueError("Invalid analytics job ID")
        return self._request("GET", "/v1/tasks/" + task_id)

    def upload_dataset(
        self,
        dataset_id: str,
        files: list[dict[str, Any]],
        *,
        version: int | None = None,
        context: str = "",
    ) -> dict[str, Any]:
        dataset_id = dataset_id.strip()
        if not dataset_id or dataset_id in {".", ".."} or "/" in dataset_id:
            raise ValueError("Invalid dataset ID")
        payload: dict[str, Any] = {"dataset_id": dataset_id, "files": files}
        if version is not None:
            payload["version"] = version
        if context.strip():
            payload["context"] = context.strip()
        return self._request(
            "POST",
            "/v1/bi/datasets",
            payload,
            timeout=max(self.timeout, 120.0),
        )

    def discover_semantic_model(
        self,
        name: str,
        *,
        dataset_id: str,
        version: int | None = None,
        rules: str = "",
        publish: bool = True,
        agent_type: str | None = None,
        agent_model: str | None = None,
    ) -> dict[str, Any]:
        dataset_id = dataset_id.strip()
        if not dataset_id or dataset_id in {".", ".."} or "/" in dataset_id:
            raise ValueError("Invalid dataset ID")
        payload: dict[str, Any] = {
            "name": name.strip(),
            "dataset_id": dataset_id,
            "publish": publish,
        }
        if version is not None:
            payload["version"] = version
        if rules.strip():
            payload["rules"] = rules.strip()
        if agent_type is not None:
            payload["agent_type"] = agent_type
        if agent_model is not None:
            payload["agent_model"] = agent_model
        return self._request("POST", "/v1/semantic-models/discover?async=true", payload)

    def plan_data(
        self,
        question: str,
        *,
        model_id: str,
        allow_assumptions: bool = False,
        wait: bool = False,
        sql_target: str = "superset",
        presentation_guidance: str | None = None,
    ) -> dict[str, Any]:
        if wait:
            raise ValueError("Synchronous wait is not supported")
        payload: dict[str, Any] = {"model_id": model_id.strip(), "question": question.strip()}
        if presentation_guidance is not None:
            payload["presentation_guidance"] = presentation_guidance.strip()
        if sql_target != "wren":
            payload["sql_target"] = sql_target
        if allow_assumptions:
            payload["allow_assumptions"] = True
        return self._request("POST", "/v1/bi/plan?async=true", payload)

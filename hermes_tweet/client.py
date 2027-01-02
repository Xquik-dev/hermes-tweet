# SPDX-FileCopyrightText: 2026 Xquik Contributors
# SPDX-License-Identifier: MIT

from __future__ import annotations

import json
import os
import re
import time
import uuid
from math import isfinite
from typing import TYPE_CHECKING, TypeAlias, TypeGuard

import httpx

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

JsonValue: TypeAlias = str | int | float | bool | list["JsonValue"] | dict[str, "JsonValue"] | None

API_V1_PREFIX = "/api/v1/"
DEFAULT_BASE_URL = "https://xquik.com"
TIMEOUT_SECONDS = 30.0
DEFAULT_MAX_RETRIES = 2
RETRY_BASE_DELAY_SECONDS = 0.25
MAX_RETRY_DELAY_SECONDS = 5.0
RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({408, 429, 500, 502, 503, 504})
IDEMPOTENCY_KEY_PATTERN = re.compile(r"^[!-~]{1,255}$")
INVALID_IDEMPOTENCY_KEY_ERROR = "Invalid idempotency key. Use 1 to 255 visible ASCII characters."

_decode_json: Callable[[bytes], JsonValue] = json.loads
_sleep: Callable[[float], None] = time.sleep


def _env_text(name: str, default: str = "") -> str:
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip()
    return normalized or default


def _request_text(value: object) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip()


def is_mapping(value: object) -> TypeGuard[Mapping[object, object]]:
    return isinstance(value, dict)


def normalize_query_params(value: object) -> dict[str, str] | None:
    if not is_mapping(value):
        return None
    output: dict[str, str] = {}
    for key, item in value.items():
        if not isinstance(key, str):
            continue
        normalized_key = key.strip()
        if not normalized_key:
            continue
        if isinstance(item, bool):
            output[normalized_key] = str(item).lower()
        elif isinstance(item, (str, int)) or (isinstance(item, float) and isfinite(item)):
            output[normalized_key] = str(item)
    return output or None


def normalize_idempotency_key(value: object) -> tuple[str | None, str]:
    if value is None:
        return None, ""
    if not isinstance(value, str) or not IDEMPOTENCY_KEY_PATTERN.fullmatch(value):
        return None, INVALID_IDEMPOTENCY_KEY_ERROR
    return value, ""


def generate_idempotency_key() -> str:
    return str(uuid.uuid4())


def _resolve_idempotency_key(method: str, value: object) -> tuple[str | None, str]:
    provided, error = normalize_idempotency_key(value)
    if error:
        return None, error
    if provided is not None:
        return provided, ""
    if method != "GET":
        return generate_idempotency_key(), ""
    return None, ""


def base_url() -> str:
    return _env_text("XQUIK_BASE_URL", DEFAULT_BASE_URL).rstrip("/") + "/"


def api_key() -> str:
    return _env_text("XQUIK_API_KEY")


def check_api_available() -> bool:
    return bool(api_key())


def action_enabled() -> bool:
    return check_api_available() and _env_text("HERMES_TWEET_ENABLE_ACTIONS").lower() == "true"


def build_headers(
    key: str,
    *,
    has_body: bool,
    idempotency_key: str | None = None,
) -> dict[str, str]:
    headers: dict[str, str] = {}
    if key.startswith("xq_"):
        headers["x-api-key"] = key
    elif key:
        headers["authorization"] = f"Bearer {key}"
    if has_body:
        headers["content-type"] = "application/json"
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    return headers


def _content_type(response: httpx.Response) -> str:
    headers: Mapping[str, str] = response.headers
    return headers.get("content-type", "")


def _agent_readable_response(response: httpx.Response) -> bool:
    content_type = _content_type(response).split(";", 1)[0].lower()
    return (
        not content_type
        or content_type.startswith("text/")
        or content_type == "application/json"
        or content_type.endswith("+json")
    )


def _response_payload(response: httpx.Response) -> JsonValue:
    if response.is_success and not _agent_readable_response(response):
        return {
            "success": False,
            "error": "Binary response unavailable. Use the Xquik REST API to download it.",
            "status_code": response.status_code,
            "content_type": _content_type(response),
        }
    try:
        payload: JsonValue = _decode_json(response.content)
    except ValueError:
        payload = {"text": response.text}
    if not response.is_success:
        return {
            "success": False,
            "error": "API request failed. Review the status and response.",
            "status_code": response.status_code,
            "response": payload,
        }
    return payload


def _should_retry(response: httpx.Response) -> bool:
    headers: Mapping[str, str] = response.headers
    directive = headers.get("x-should-retry", "").strip().lower()
    if directive == "true":
        return True
    if directive == "false":
        return False
    return response.status_code in RETRYABLE_STATUS_CODES


def _retry_delay(attempt: int, response: httpx.Response | None) -> float:
    if response is not None:
        headers: Mapping[str, str] = response.headers
        raw_after = headers.get("retry-after", "").strip()
        if raw_after:
            try:
                parsed = float(raw_after)
            except ValueError:
                parsed = -1.0
            if isfinite(parsed) and parsed >= 0.0:
                return min(parsed, MAX_RETRY_DELAY_SECONDS)
    return min(RETRY_BASE_DELAY_SECONDS * (1 << attempt), MAX_RETRY_DELAY_SECONDS)


def _send_with_retries(
    method: str,
    url: str,
    params: dict[str, str] | None,
    body: object,
    headers: dict[str, str],
) -> JsonValue:
    attempt = 0
    with httpx.Client(timeout=TIMEOUT_SECONDS) as client:
        while True:
            try:
                response = client.request(
                    method=method,
                    url=url,
                    params=params,
                    json=body,
                    headers=headers,
                )
            except httpx.HTTPError:
                if attempt >= DEFAULT_MAX_RETRIES:
                    return {
                        "success": False,
                        "error": "Network request failed. Check the connection and retry.",
                    }
                _sleep(_retry_delay(attempt, None))
                attempt += 1
                continue
            if response.is_success or attempt >= DEFAULT_MAX_RETRIES or not _should_retry(response):
                return _response_payload(response)
            _sleep(_retry_delay(attempt, response))
            attempt += 1


def request(
    method: object,
    path: object,
    query: object = None,
    body: object = None,
    *,
    idempotency_key: object = None,
) -> JsonValue:
    normalized_method = _request_text(method).upper() or "GET"
    normalized_path = _request_text(path)
    params = normalize_query_params(query)
    if not normalized_path.startswith(API_V1_PREFIX):
        return {
            "success": False,
            "error": f"Invalid path. Start it with {API_V1_PREFIX}",
        }
    if "?" in normalized_path or "#" in normalized_path:
        return {
            "success": False,
            "error": "Query parameters misplaced. Pass them through the query object.",
        }

    key = api_key()
    if not key:
        return {
            "success": False,
            "error": "API key missing. Set XQUIK_API_KEY in the runtime environment.",
        }

    resolved_key, key_error = _resolve_idempotency_key(normalized_method, idempotency_key)
    if key_error:
        return {
            "success": False,
            "error": key_error,
        }

    url = base_url() + normalized_path.lstrip("/")
    headers = build_headers(key, has_body=body is not None, idempotency_key=resolved_key)
    return _send_with_retries(normalized_method, url, params, body, headers)


def dumps(data: object) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))

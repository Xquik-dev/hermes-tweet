# SPDX-FileCopyrightText: 2026 Xquik Contributors
# SPDX-License-Identifier: MIT

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from hermes_tweet import tools
from hermes_tweet.tools import call_action, call_read, explore

if TYPE_CHECKING:
    from collections.abc import Callable

    from hermes_tweet.client import JsonValue

_decode_json: Callable[[str], JsonValue] = json.loads
OK_RESPONSE = '{"ok": true}'
OTHER_PATH_IDS = [
    ".",
    "..",
    "%2e",
    "%2e%2e",
    "%2E%2e",
    ".%2e",
    "%252e%252e",
    "%25252e%25252e",
    "..%2f..",
    "a%2F..",
    "a%252f..",
    "..%5c..",
    "a%5C..",
    "a\\..",
    "..%20",
    ".;",
    "..;",
    "..;x",
    "%2e%2e;",
    "..%3b",
]
PRIVATE_READ_PATHS: tuple[str, ...] = (
    "/api/v1/account",
    "/api/v1/activity",
    "/api/v1/activity/act_123",
    "/api/v1/credits",
    "/api/v1/drafts",
    "/api/v1/drafts/drf_123",
    "/api/v1/draws",
    "/api/v1/draws/drw_123",
    "/api/v1/extractions",
    "/api/v1/extractions/ext_123",
    "/api/v1/monitors",
    "/api/v1/monitors/keywords",
    "/api/v1/monitors/keywords/kw_123",
    "/api/v1/monitors/mon_123",
    "/api/v1/monitors/posts",
    "/api/v1/monitors/posts/pm_123",
    "/api/v1/monitors/posts/pm_123/metrics",
    "/api/v1/styles",
    "/api/v1/styles/compare",
    "/api/v1/styles/nasa",
    "/api/v1/styles/nasa/performance",
    "/api/v1/x/dm/123/history",
    "/api/v1/x/tweets/123/favoriters",
    "/api/v1/x/users/123/followers-you-know",
    "/api/v1/x/users/123/likes",
    "/api/v1/x/write-actions/wa_123",
)


def decode_object(text: str) -> dict[str, JsonValue]:
    result = _decode_json(text)
    assert isinstance(result, dict)
    return result


def test_read_rejects_action_endpoint() -> None:
    result = decode_object(call_read({"path": "/api/v1/x/accounts"}))
    error = result["error"]
    assert result["success"] is False
    assert isinstance(error, str)
    assert "tweet_action" in error


@pytest.mark.parametrize("path", PRIVATE_READ_PATHS)
def test_read_rejects_private_account_endpoints(
    monkeypatch: pytest.MonkeyPatch,
    path: str,
) -> None:
    monkeypatch.delenv("HERMES_TWEET_ENABLE_ACTIONS", raising=False)
    monkeypatch.setattr(tools, "request", None)

    assert _decode_json(call_read({"path": path})) == {
        "success": False,
        "error": "Read blocked. Use tweet_action for private or write-like endpoints.",
    }


def test_action_is_disabled_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("HERMES_TWEET_ENABLE_ACTIONS", raising=False)
    expected = {"success": False, "error": tools.ACTION_DISABLED_ERROR}

    assert (
        _decode_json(
            call_action(
                {
                    "path": "/api/v1/x/tweets",
                    "method": "POST",
                    "body": {"text": "hello"},
                    "reason": "test",
                }
            )
        )
        == expected
    )
    assert _decode_json(call_action({"path": "/api/v1/missing", "reason": "test"})) == expected


def test_explore_returns_json_string() -> None:
    result = decode_object(explore({"query": "search"}))
    assert result["success"] is True
    assert result["endpoints"]


def test_explore_returns_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_args: dict[str, object]) -> list[dict[str, object]]:
        raise ValueError("simulated failure")

    monkeypatch.setattr(tools, "explore_catalog", fail)

    assert _decode_json(explore({})) == {
        "success": False,
        "error": tools.TOOL_FAILURE_ERROR,
    }


def test_handlers_reject_non_object_arguments() -> None:
    error = {"success": False, "error": "Invalid tool arguments. Pass a JSON object."}

    assert _decode_json(explore([])) == error
    assert _decode_json(call_read(None)) == error
    assert _decode_json(call_action("bad")) == error


def test_read_missing_endpoint() -> None:
    result = _decode_json(call_read({"path": "/api/v1/missing"}))
    assert result == {
        "success": False,
        "error": "Endpoint unavailable. Choose a catalog-listed route: GET /api/v1/missing",
    }


def test_read_success(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_request(
        method: str,
        path: str,
        query: dict[str, str] | None = None,
        body: object | None = None,
    ) -> dict[str, object]:
        return {"method": method, "path": path, "query": query, "body": body}

    monkeypatch.setattr(tools, "request", fake_request)

    result = _decode_json(
        call_read(
            {
                "path": "/api/v1/x/tweets/search",
                "query": {
                    1: "ignored",
                    "  ": "ignored",
                    "bad": [],
                    "bad_inf": float("inf"),
                    "bad_nan": float("nan"),
                    "include": True,
                    "limit": 2,
                    " q ": "ai",
                    "ratio": 1.5,
                    "verified": False,
                },
            }
        )
    )

    assert result == {
        "body": None,
        "method": "GET",
        "path": "/api/v1/x/tweets/search",
        "query": {
            "include": "true",
            "limit": "2",
            "q": "ai",
            "ratio": "1.5",
            "verified": "false",
        },
    }


def test_read_normalizes_path_values(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_request(
        method: str,
        path: str,
        query: dict[str, str] | None = None,
        body: object | None = None,
    ) -> dict[str, object]:
        return {"method": method, "path": path, "query": query, "body": body}

    monkeypatch.setattr(tools, "request", fake_request)

    assert _decode_json(call_read({"path": " /api/v1/radar "})) == {
        "body": None,
        "method": "GET",
        "path": "/api/v1/radar",
        "query": None,
    }
    assert _decode_json(call_read({"path": None})) == {
        "success": False,
        "error": "Endpoint unavailable. Choose a catalog-listed route: GET ",
    }


def test_read_normalizes_copied_endpoint_url_before_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_request(
        method: str,
        path: str,
        query: dict[str, str] | None = None,
        body: object | None = None,
    ) -> dict[str, object]:
        return {"method": method, "path": path, "query": query, "body": body}

    monkeypatch.setattr(tools, "request", fake_request)

    assert _decode_json(call_read({"path": "https://xquik.com/api/v1/radar"})) == {
        "body": None,
        "method": "GET",
        "path": "/api/v1/radar",
        "query": None,
    }


def test_read_rejects_query_or_fragment_in_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tools, "request", None)

    expected = {
        "success": False,
        "error": "Query parameters misplaced. Pass them through the query object.",
    }
    assert (
        _decode_json(call_read({"path": "https://xquik.com/api/v1/radar?ignored=true"})) == expected
    )
    assert _decode_json(call_read({"path": "/api/v1/radar#section"})) == expected


def test_read_rejects_non_catalog_copied_url_before_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tools, "request", None)

    assert _decode_json(call_read({"path": "https://xquik.com/not-api/account"})) == {
        "success": False,
        "error": (
            "Endpoint unavailable. Choose a catalog-listed route: "
            "GET https://xquik.com/not-api/account"
        ),
    }


def test_read_success_without_query_dict(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_request(
        method: str,
        path: str,
        query: dict[str, str] | None = None,
        body: object | None = None,
    ) -> dict[str, object]:
        return {"method": method, "path": path, "query": query, "body": body}

    monkeypatch.setattr(tools, "request", fake_request)

    assert _decode_json(call_read({"path": "/api/v1/radar", "query": []})) == {
        "body": None,
        "method": "GET",
        "path": "/api/v1/radar",
        "query": None,
    }


def test_read_ignores_empty_query_after_normalization(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_request(
        method: str,
        path: str,
        query: dict[str, str] | None = None,
        body: object | None = None,
    ) -> dict[str, object]:
        return {"method": method, "path": path, "query": query, "body": body}

    monkeypatch.setattr(tools, "request", fake_request)

    assert _decode_json(
        call_read(
            {
                "path": "/api/v1/radar",
                "query": {
                    1: "ignored",
                    "  ": "ignored",
                    "bad": [],
                    "bad_inf": float("inf"),
                    "bad_nan": float("nan"),
                },
            }
        )
    ) == {
        "body": None,
        "method": "GET",
        "path": "/api/v1/radar",
        "query": None,
    }


def test_read_returns_handler_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_method: str, _path: str) -> object:
        raise ValueError("simulated catalog failure")

    monkeypatch.setattr(tools, "find_endpoint", fail)

    assert _decode_json(call_read({"path": "/api/v1/radar"})) == {
        "success": False,
        "error": tools.TOOL_FAILURE_ERROR,
    }


@pytest.mark.parametrize("path_id", OTHER_PATH_IDS)
def test_read_checks_path_ids(monkeypatch: pytest.MonkeyPatch, path_id: str) -> None:
    monkeypatch.setattr(tools, "request", None)
    path = f"/api/v1/x/lists/{path_id}/tweets"

    assert _decode_json(call_read({"path": path})) == {
        "success": False,
        "error": f"Endpoint unavailable. Choose a catalog-listed route: GET {path}",
    }


@pytest.mark.parametrize("path_id", OTHER_PATH_IDS)
def test_action_checks_path_ids(monkeypatch: pytest.MonkeyPatch, path_id: str) -> None:
    monkeypatch.setattr(tools, "action_enabled", lambda: True)
    monkeypatch.setattr(tools, "request", None)
    path = f"/api/v1/x/users/{path_id}/follow"

    assert _decode_json(call_action({"method": "POST", "path": path, "reason": "test"})) == {
        "success": False,
        "error": f"Endpoint unavailable. Choose a catalog-listed route: POST {path}",
    }


def test_action_missing_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tools, "action_enabled", lambda: True)

    result = _decode_json(
        call_action(
            {
                "method": "POST",
                "path": "/api/v1/missing",
                "reason": "test",
            }
        )
    )

    assert result == {
        "success": False,
        "error": "Endpoint unavailable. Choose a catalog-listed route: POST /api/v1/missing",
    }


def test_action_rejects_query_or_fragment_in_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tools, "action_enabled", lambda: True)
    monkeypatch.setattr(tools, "request", None)

    expected = {
        "success": False,
        "error": "Query parameters misplaced. Pass them through the query object.",
    }
    assert (
        _decode_json(
            call_action(
                {
                    "method": "POST",
                    "path": "https://xquik.com/api/v1/x/tweets?debug=true",
                    "reason": "test",
                }
            )
        )
        == expected
    )
    assert (
        _decode_json(
            call_action(
                {
                    "method": "POST",
                    "path": "/api/v1/x/tweets#section",
                    "reason": "test",
                }
            )
        )
        == expected
    )


def test_action_blocks_account_connection_challenge(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tools, "action_enabled", lambda: True)
    monkeypatch.setattr(tools, "request", None)

    result = _decode_json(
        call_action(
            {
                "method": "POST",
                "path": "/api/v1/x/account-connection-challenges/abc/submit",
                "body": {"code": "123456"},
                "reason": "connect account",
            }
        )
    )

    assert result == {
        "success": False,
        "error": tools.BLOCKED_ACTION_ERROR,
    }


def test_action_requires_reason_when_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tools, "action_enabled", lambda: True)

    error = {
        "success": False,
        "error": "Action reason missing. Add a user-visible reason.",
    }

    assert _decode_json(call_action({"path": "/api/v1/x/tweets", "method": "POST"})) == error
    assert (
        _decode_json(call_action({"path": "/api/v1/x/tweets", "method": "POST", "reason": "  "}))
        == error
    )
    assert (
        _decode_json(call_action({"path": "/api/v1/x/tweets", "method": "POST", "reason": None}))
        == error
    )


def test_action_success(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_request(
        method: str,
        path: str,
        query: dict[str, str] | None = None,
        body: object | None = None,
        *,
        idempotency_key: object = None,
    ) -> dict[str, object]:
        return {
            "method": method,
            "path": path,
            "query": query,
            "body": body,
            "idempotency_key": idempotency_key,
        }

    monkeypatch.setattr(tools, "action_enabled", lambda: True)
    monkeypatch.setattr(tools, "request", fake_request)

    result = _decode_json(
        call_action(
            {
                "body": {"text": "hello"},
                "method": "POST",
                "path": "/api/v1/x/tweets",
                "query": {"dry": True, "preview": False},
                "reason": "test",
            }
        )
    )

    assert result == {
        "body": {"text": "hello"},
        "idempotency_key": None,
        "method": "POST",
        "path": "/api/v1/x/tweets",
        "query": {"dry": "true", "preview": "false"},
    }


def test_action_defaults_missing_or_malformed_method_to_post(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_request(
        method: str,
        path: str,
        query: dict[str, str] | None = None,
        body: object | None = None,
        *,
        idempotency_key: object = None,
    ) -> dict[str, object]:
        return {
            "method": method,
            "path": path,
            "query": query,
            "body": body,
            "idempotency_key": idempotency_key,
        }

    monkeypatch.setattr(tools, "action_enabled", lambda: True)
    monkeypatch.setattr(tools, "request", fake_request)

    assert _decode_json(
        call_action(
            {
                "body": {"text": "hello"},
                "path": "/api/v1/compose",
                "reason": "test",
            }
        )
    ) == {
        "body": {"text": "hello"},
        "idempotency_key": None,
        "method": "POST",
        "path": "/api/v1/compose",
        "query": None,
    }

    result = _decode_json(
        call_action(
            {
                "body": {"text": "hello"},
                "method": None,
                "path": "/api/v1/compose",
                "reason": "test",
            }
        )
    )

    assert result == {
        "body": {"text": "hello"},
        "idempotency_key": None,
        "method": "POST",
        "path": "/api/v1/compose",
        "query": None,
    }


def test_action_normalizes_path_values(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_request(
        method: str,
        path: str,
        query: dict[str, str] | None = None,
        body: object | None = None,
        *,
        idempotency_key: object = None,
    ) -> dict[str, object]:
        return {
            "method": method,
            "path": path,
            "query": query,
            "body": body,
            "idempotency_key": idempotency_key,
        }

    monkeypatch.setattr(tools, "action_enabled", lambda: True)
    monkeypatch.setattr(tools, "request", fake_request)

    result = _decode_json(
        call_action(
            {
                "body": {"text": "hello"},
                "idempotency_key": "post-1",
                "method": "POST",
                "path": " /api/v1/x/tweets ",
                "reason": "test",
            }
        )
    )

    assert result == {
        "body": {"text": "hello"},
        "idempotency_key": "post-1",
        "method": "POST",
        "path": "/api/v1/x/tweets",
        "query": None,
    }


def test_action_normalizes_copied_endpoint_url_before_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_request(
        method: str,
        path: str,
        query: dict[str, str] | None = None,
        body: object | None = None,
        *,
        idempotency_key: object = None,
    ) -> dict[str, object]:
        return {
            "method": method,
            "path": path,
            "query": query,
            "body": body,
            "idempotency_key": idempotency_key,
        }

    monkeypatch.setattr(tools, "action_enabled", lambda: True)
    monkeypatch.setattr(tools, "request", fake_request)

    assert _decode_json(
        call_action(
            {
                "body": {"text": "hello"},
                "method": "POST",
                "path": "https://dashboard.xquik.com/api/v1/x/tweets",
                "reason": "test",
            }
        )
    ) == {
        "body": {"text": "hello"},
        "idempotency_key": None,
        "method": "POST",
        "path": "/api/v1/x/tweets",
        "query": None,
    }


def test_action_rejects_non_catalog_copied_url_before_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tools, "action_enabled", lambda: True)
    monkeypatch.setattr(tools, "request", None)

    assert _decode_json(
        call_action(
            {
                "method": "POST",
                "path": "https://dashboard.xquik.com/not-api/tweet",
                "reason": "test",
            }
        )
    ) == {
        "success": False,
        "error": (
            "Endpoint unavailable. Choose a catalog-listed route: "
            "POST https://dashboard.xquik.com/not-api/tweet"
        ),
    }


def test_action_returns_handler_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail() -> bool:
        raise ValueError("simulated environment failure")

    monkeypatch.setattr(tools, "action_enabled", fail)

    assert _decode_json(call_action({"path": "/api/v1/x/tweets", "method": "POST"})) == {
        "success": False,
        "error": tools.TOOL_FAILURE_ERROR,
    }


def test_action_allows_private_get_endpoints_when_enabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_request(
        method: str,
        path: str,
        query: dict[str, str] | None = None,
        body: object | None = None,
        *,
        idempotency_key: object = None,
    ) -> dict[str, object]:
        return {
            "method": method,
            "path": path,
            "query": query,
            "body": body,
            "idempotency_key": idempotency_key,
        }

    monkeypatch.setattr(tools, "action_enabled", lambda: True)
    monkeypatch.setattr(tools, "request", fake_request)

    assert _decode_json(
        call_action({"method": "GET", "path": "/api/v1/drafts", "reason": "review drafts"})
    ) == {
        "body": None,
        "idempotency_key": None,
        "method": "GET",
        "path": "/api/v1/drafts",
        "query": None,
    }


def test_slash_commands(monkeypatch: pytest.MonkeyPatch) -> None:
    read_calls: list[dict[str, object]] = []
    request_calls: list[tuple[str, str]] = []

    def fake_call_read(args: dict[str, object]) -> str:
        read_calls.append(args)
        return OK_RESPONSE

    def fake_request(method: str, path: str) -> dict[str, object]:
        request_calls.append((method, path))
        return {"ok": True}

    monkeypatch.delenv("HERMES_TWEET_ENABLE_ACTIONS", raising=False)
    monkeypatch.setattr(tools, "call_read", fake_call_read)
    monkeypatch.setattr(tools, "request", fake_request)

    assert _decode_json(tools.xstatus(None)) == {"ok": True}
    assert tools.xtrends(" tech ") == OK_RESPONSE
    assert tools.xtrends(None) == OK_RESPONSE
    assert request_calls == [("GET", "/api/v1/account")]
    assert read_calls == [
        {"path": "/api/v1/x/trends", "query": {"category": "tech"}},
        {"path": "/api/v1/x/trends", "query": None},
    ]


def test_xstatus_returns_handler_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_method: str, _path: str) -> dict[str, object]:
        raise ValueError("simulated status failure")

    monkeypatch.setattr(tools, "request", fail)

    assert _decode_json(tools.xstatus(None)) == {
        "success": False,
        "error": tools.TOOL_FAILURE_ERROR,
    }

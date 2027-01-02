# SPDX-FileCopyrightText: 2026 Xquik Contributors
# SPDX-License-Identifier: MIT

from __future__ import annotations

import json
import re
import socketserver
import threading
from dataclasses import dataclass, field
from http.server import ThreadingHTTPServer
from typing import TYPE_CHECKING, Self

import httpx
from typing_extensions import override

from hermes_tweet import client
from hermes_tweet.tools import call_action, call_read

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import TracebackType

    import pytest

    from hermes_tweet.client import JsonValue

_decode_json: Callable[[str], JsonValue] = json.loads
UUID_V4_PATTERN = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
VISIBLE_ASCII_KEY = re.compile(r"^[!-~]{1,255}$")


@dataclass(frozen=True)
class RecordedRequest:
    method: str
    path: str
    idempotency_key: str | None
    body: bytes


@dataclass(frozen=True)
class ScriptedResponse:
    status: int
    payload: dict[str, JsonValue]
    headers: dict[str, str] = field(default_factory=dict)
    record_before_error: bool = False
    drop_connection: bool = False


class StandInState:
    def __init__(self) -> None:
        self.requests: list[RecordedRequest] = []
        self.created_tweets: list[dict[str, JsonValue]] = []
        self.stored_by_key: dict[str, tuple[bytes, dict[str, JsonValue]]] = {}
        self.scripted: list[ScriptedResponse] = []

    def _record_tweet(self, idempotency_key: str, body: bytes) -> dict[str, JsonValue]:
        tweet: dict[str, JsonValue] = {
            "id": str(len(self.created_tweets) + 1),
            "body": body.decode("utf-8"),
        }
        self.created_tweets.append(tweet)
        self.stored_by_key[idempotency_key] = (body, tweet)
        return tweet

    def _handle_write(
        self,
        idempotency_key: str,
        body: bytes,
    ) -> tuple[int, dict[str, str], dict[str, JsonValue]] | None:
        if self.scripted:
            step = self.scripted.pop(0)
            if step.record_before_error and idempotency_key not in self.stored_by_key:
                self._record_tweet(idempotency_key, body)
            if step.drop_connection:
                return None
            return step.status, step.headers, step.payload
        existing = self.stored_by_key.get(idempotency_key)
        if existing is not None:
            prior_body, prior_tweet = existing
            if prior_body != body:
                return (
                    409,
                    {"x-should-retry": "false"},
                    {"error": "idempotency_conflict"},
                )
            return 201, {}, {**prior_tweet, "idempotent": True}
        return 201, {}, self._record_tweet(idempotency_key, body)

    def handle(
        self,
        method: str,
        path: str,
        headers: dict[str, str],
        body: bytes,
    ) -> tuple[int, dict[str, str], dict[str, JsonValue]] | None:
        idempotency_key = headers.get("idempotency-key")
        self.requests.append(RecordedRequest(method, path, idempotency_key, body))
        if method == "GET":
            return 200, {}, {"tweets": []}
        if idempotency_key is None or not VISIBLE_ASCII_KEY.fullmatch(idempotency_key):
            return 400, {}, {"error": "missing_or_invalid_idempotency_key"}
        return self._handle_write(idempotency_key, body)


def _make_handler(state: StandInState) -> type[socketserver.StreamRequestHandler]:
    class Handler(socketserver.StreamRequestHandler):
        @override
        def handle(self) -> None:
            request_line = self.rfile.readline().decode("iso-8859-1").strip()
            parts = request_line.split(" ", 2)
            method = parts[0]
            path = parts[1].split("?", 1)[0]
            headers: dict[str, str] = {}
            while True:
                raw_header = self.rfile.readline().decode("iso-8859-1")
                if raw_header in {"", "\r\n", "\n"}:
                    break
                name, _, value = raw_header.partition(":")
                headers[name.strip().lower()] = value.strip()
            content_length = int(headers.get("content-length", "0"))
            body = self.rfile.read(content_length) if content_length > 0 else b""
            outcome = state.handle(method, path, headers, body)
            if outcome is None:
                return
            status, response_headers, payload = outcome
            encoded = json.dumps(payload).encode("utf-8")
            lines = [
                f"HTTP/1.1 {status} Status",
                "Content-Type: application/json",
                f"Content-Length: {len(encoded)}",
                "Connection: close",
            ]
            lines.extend(f"{name}: {value}" for name, value in response_headers.items())
            self.wfile.write(("\r\n".join(lines) + "\r\n\r\n").encode("iso-8859-1") + encoded)
            self.wfile.flush()

    return Handler


class StandInServer:
    def __init__(self) -> None:
        self.state = StandInState()
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _make_handler(self.state))
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_port}"

    def __enter__(self) -> Self:
        self._thread.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        _ = (exc_type, exc_val, exc_tb)
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5.0)


def _decode_object(raw: str) -> dict[str, JsonValue]:
    parsed = _decode_json(raw)
    assert isinstance(parsed, dict)
    return parsed


def _configure(monkeypatch: pytest.MonkeyPatch, base_url: str) -> list[float]:
    sleeps: list[float] = []
    monkeypatch.setenv("XQUIK_BASE_URL", base_url)
    monkeypatch.setenv("XQUIK_API_KEY", "xq_test")
    monkeypatch.setenv("HERMES_TWEET_ENABLE_ACTIONS", "true")
    monkeypatch.setattr(client, "_sleep", sleeps.append)
    return sleeps


def test_post_retry_reuses_same_idempotency_key_and_creates_one_tweet(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with StandInServer() as server:
        sleeps = _configure(monkeypatch, server.base_url)
        server.state.scripted.append(
            ScriptedResponse(
                status=503,
                payload={"error": "service_unavailable"},
                headers={"Retry-After": "0"},
                record_before_error=True,
            )
        )

        result = _decode_object(
            call_action(
                {
                    "path": "/api/v1/x/tweets",
                    "method": "POST",
                    "body": {"text": "Launch day"},
                    "reason": "Post launch tweet",
                }
            )
        )

        assert result["id"] == "1"
        assert result["idempotent"] is True
        assert sleeps == [0.0]
        assert len(server.state.created_tweets) == 1
        assert len(server.state.requests) == 2
        first_key = server.state.requests[0].idempotency_key
        second_key = server.state.requests[1].idempotency_key
        assert first_key is not None
        assert UUID_V4_PATTERN.fullmatch(first_key)
        assert second_key == first_key


def test_connection_drop_retry_reuses_same_idempotency_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with StandInServer() as server:
        sleeps = _configure(monkeypatch, server.base_url)
        server.state.scripted.append(
            ScriptedResponse(
                status=500,
                payload={},
                record_before_error=True,
                drop_connection=True,
            )
        )

        result = _decode_object(
            call_action(
                {
                    "path": "/api/v1/x/tweets",
                    "method": "POST",
                    "body": {"text": "Dropped once"},
                    "reason": "Post despite dropped connection",
                }
            )
        )

        assert result["id"] == "1"
        assert result["idempotent"] is True
        assert sleeps == [0.25]
        assert len(server.state.created_tweets) == 1
        assert len(server.state.requests) == 2
        assert server.state.requests[0].idempotency_key == server.state.requests[1].idempotency_key


def test_caller_key_reused_on_retry_and_stops_on_conflict(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with StandInServer() as server:
        _configure(monkeypatch, server.base_url)
        server.state.scripted.append(
            ScriptedResponse(
                status=409,
                payload={"error": "idempotency_in_progress"},
                headers={"Retry-After": "0", "x-should-retry": "true"},
            )
        )

        first = _decode_object(
            call_action(
                {
                    "path": "/api/v1/x/tweets",
                    "method": "POST",
                    "body": {"text": "Exact post"},
                    "idempotency_key": "caller-key-1",
                    "reason": "Post with caller key",
                }
            )
        )
        replay = _decode_object(
            call_action(
                {
                    "path": "/api/v1/x/tweets",
                    "method": "POST",
                    "body": {"text": "Exact post"},
                    "idempotency_key": "caller-key-1",
                    "reason": "Retry with same caller key",
                }
            )
        )
        conflict = _decode_object(
            call_action(
                {
                    "path": "/api/v1/x/tweets",
                    "method": "POST",
                    "body": {"text": "Different post"},
                    "idempotency_key": "caller-key-1",
                    "reason": "Reuse key with different body",
                }
            )
        )

        assert first["id"] == "1"
        assert replay["id"] == "1"
        assert replay["idempotent"] is True
        assert conflict["status_code"] == 409
        assert len(server.state.created_tweets) == 1
        assert [req.idempotency_key for req in server.state.requests] == [
            "caller-key-1",
            "caller-key-1",
            "caller-key-1",
            "caller-key-1",
        ]


def test_distinct_posts_generate_distinct_keys_and_reads_omit_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with StandInServer() as server:
        _configure(monkeypatch, server.base_url)

        raw_missing = httpx.post(
            f"{server.base_url}/api/v1/x/tweets",
            content=b'{"text": "Missing key"}',
            headers={"content-type": "application/json"},
            timeout=5.0,
        )
        read_result = _decode_object(
            call_read({"path": "/api/v1/x/tweets/search", "query": {"q": "xquik"}})
        )
        private_get = _decode_object(
            call_action({"path": "/api/v1/drafts", "method": "GET", "reason": "List drafts"})
        )
        first_post = _decode_object(
            call_action(
                {
                    "path": "/api/v1/x/tweets",
                    "method": "POST",
                    "body": {"text": "First post"},
                    "reason": "Post first tweet",
                }
            )
        )
        patch_action = _decode_object(
            call_action(
                {
                    "path": "/api/v1/x/profile",
                    "method": "PATCH",
                    "body": {"bio": "Updated"},
                    "reason": "Update bio",
                }
            )
        )
        delete_action = _decode_object(
            call_action(
                {
                    "path": "/api/v1/x/tweets/1",
                    "method": "DELETE",
                    "reason": "Delete tweet 1",
                }
            )
        )
        invalid_key = _decode_object(
            call_action(
                {
                    "path": "/api/v1/x/tweets",
                    "method": "POST",
                    "body": {"text": "Bad key"},
                    "idempotency_key": "has space",
                    "reason": "Invalid caller key",
                }
            )
        )

        assert raw_missing.status_code == 400
        assert read_result == {"tweets": []}
        assert private_get == {"tweets": []}
        assert first_post["id"] == "1"
        assert patch_action["id"] == "2"
        assert delete_action["id"] == "3"
        assert invalid_key == {
            "success": False,
            "error": client.INVALID_IDEMPOTENCY_KEY_ERROR,
        }
        assert len(server.state.requests) == 6
        assert server.state.requests[1].idempotency_key is None
        assert server.state.requests[2].idempotency_key is None
        write_keys = [req.idempotency_key for req in server.state.requests[3:]]
        assert all(key is not None and UUID_V4_PATTERN.fullmatch(key) for key in write_keys)
        assert len(set(write_keys)) == 3

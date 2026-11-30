# SPDX-FileCopyrightText: 2026 Xquik Contributors
# SPDX-License-Identifier: MIT

from __future__ import annotations

import json
from dataclasses import dataclass

import httpx
import pytest
from scripts import check_hermes_agent_compat as compat


@dataclass(frozen=True)
class FakeResponse:
    text: str = ""

    @property
    def content(self) -> bytes:
        return self.text.encode()

    def raise_for_status(self) -> None:
        return None


class FakeClient:
    def __init__(self, responses: list[FakeResponse]) -> None:
        self._responses = responses
        self.urls: list[str] = []
        self.authorized_urls: list[str] = []

    def get(self, url: str, headers: dict[str, str] | None = None) -> FakeResponse:
        self.urls.append(url)
        if headers is not None and "Authorization" in headers:
            self.authorized_urls.append(url)
        return self._responses.pop(0)


def test_missing_terms_reports_only_absent_terms() -> None:
    missing = compat.missing_terms(
        "plugin.yaml ctx.register_skill", ("plugin.yaml", "requires_env")
    )

    assert missing == ["requires_env"]


def test_github_headers_adds_optional_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setenv("GH_TOKEN", "test-token")

    headers = compat.github_headers()

    assert headers == {
        "Accept": "application/vnd.github+json",
        "Authorization": "Bearer test-token",
        "User-Agent": compat.USER_AGENT,
    }


def test_source_checks_track_reviewed_hermes_agent_locks() -> None:
    locks = {check.path: check.expected_sha for check in compat.SOURCE_CHECKS}

    assert compat.REVIEWED_RELEASE == "v0.23.5"
    assert locks == {
        "hermes_cli/plugins.py": "ccbd4ac93f32efcc0d48922fc16bcaca4c5fe814",
        "hermes_cli/plugins_context.py": "165d4304db36b2a9c72cef06a6a038ff20f8e0a9",
        "hermes_cli/plugins_content.py": "eee86d6ad0ee3c5e4a42cdf7bafeb06066a76520",
        "tools/registry.py": "525cad5a0fb8c6fa5bd8b469da46c3050046d9db",
        "hermes_cli/plugins_cmd.py": "7f3fd89d4763b755908322c7f4a7a438cb7d79de",
        "hermes_cli/plugins_cmd_install.py": "396876ce10b42e8be610a11e24a48f284d0a074e",
        "hermes_cli/subcommands/plugins.py": "e732c65b0f9e84803472536061ca4510926352cb",
        "pm/plugin_declarations.py": "e081e79b806137ce38dee919184af360910d2386",
    }


HELLO = "hello\n"
HELLO_SHA = "ce013625030ba8dba906f756967f9e9ca394464a"
EMPTY_SHA = "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"
SOURCE = "https://raw.githubusercontent.com/NousResearch/hermes-agent"
LATEST = "https://api.github.com/repos/NousResearch/hermes-agent/releases/latest"
HTTPX_MOVED = (
    "Hermes Agent core no longer pins httpx 0.28. "
    "Review the httpx range in pyproject.toml and python_runtime in plugin.yaml."
)
PIN = '"httpx[socks]==0.28.'


def release(tag: str) -> FakeResponse:
    payload = {"tag_name": tag}
    return FakeResponse(text=json.dumps(payload))


def locked(path: str, expected_sha: str, *terms: str) -> compat.SourceCheck:
    return compat.SourceCheck(path=path, expected_sha=expected_sha, required_terms=terms)


def pin_checks(
    monkeypatch: pytest.MonkeyPatch,
    source_checks: tuple[compat.SourceCheck, ...],
    *,
    core_pins: bool,
) -> None:
    monkeypatch.setattr(compat, "PAGE_CHECKS", ())
    monkeypatch.setattr(compat, "SOURCE_CHECKS", source_checks)
    monkeypatch.setattr(compat, "CORE_PIN_CHECKS", compat.CORE_PIN_CHECKS if core_pins else ())


@pytest.mark.parametrize(("content", "sha"), [(HELLO.encode(), HELLO_SHA), (b"", EMPTY_SHA)])
def test_blob_sha_matches_git(content: bytes, sha: str) -> None:
    assert compat.blob_sha(content) == sha


def test_read_source_fetches_the_file_at_a_ref() -> None:
    client = FakeClient([FakeResponse(text=HELLO)])

    content, errors = compat.read_source(client, "hermes_cli/plugins.py", "v1.2.3")

    assert errors == []
    assert content == compat.SourceContent(sha=HELLO_SHA, text=HELLO)
    assert client.urls == [f"{SOURCE}/v1.2.3/hermes_cli/plugins.py"]


def test_latest_release_reads_the_tag_and_alone_carries_the_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    client = FakeClient([release("v1.2.3"), FakeResponse(text=HELLO)])

    assert compat.latest_release(client) == ("v1.2.3", [])
    compat.read_source(client, "tools/registry.py", "v1.2.3")

    assert client.urls == [LATEST, f"{SOURCE}/v1.2.3/tools/registry.py"]
    assert client.authorized_urls == [LATEST]


@pytest.mark.parametrize("payload", [[], {}, {"tag_name": ""}, {"tag_name": 7}])
def test_latest_release_reports_an_unusable_answer(payload: object) -> None:
    client = FakeClient([FakeResponse(text=json.dumps(payload))])

    assert compat.latest_release(client) == (
        None,
        ["Invalid GitHub response for the latest release. Expected tag_name."],
    )


def test_check_source_reports_sha_drift() -> None:
    client = FakeClient([FakeResponse(text=HELLO)])

    errors = compat.check_source(client, locked("tools/registry.py", "old-sha"), "v1.2.3")

    assert errors == [
        (
            f"Source changed for tools/registry.py in Hermes Agent v1.2.3: old-sha to {HELLO_SHA}. "
            "Review the official Hermes Agent diff before updating this lock."
        )
    ]


def test_check_source_reports_missing_terms_after_sha_match() -> None:
    client = FakeClient([FakeResponse(text=HELLO)])
    check = locked("tools/registry.py", HELLO_SHA, "hello", "check_fn")

    errors = compat.check_source(client, check, "v1.2.3")

    assert errors == ["tools/registry.py is outdated. Add these terms: check_fn"]


def test_core_pin_check_passes_while_hermes_ships_the_httpx_line(
    capsys: pytest.CaptureFixture[str],
) -> None:
    client = FakeClient([FakeResponse(text='dependencies = ["httpx[socks]==0.28.1"]')])

    assert compat.check_core_pin(client, compat.CORE_PIN_CHECKS[0], "v1.2.3") == []
    assert capsys.readouterr().out == f"Core pin verified. pyproject.toml v1.2.3 {PIN}\n"
    assert client.urls == [f"{SOURCE}/v1.2.3/pyproject.toml"]


def test_core_pin_check_fails_when_hermes_moves_httpx() -> None:
    client = FakeClient([FakeResponse(text='dependencies = ["httpx[socks]==0.29.0"]')])

    assert compat.check_core_pin(client, compat.CORE_PIN_CHECKS[0], "v1.2.3") == [HTTPX_MOVED]


def test_run_checks_gates_on_the_latest_release_and_only_warns_about_main(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    pin_checks(monkeypatch, (locked("tools/registry.py", HELLO_SHA, "hello"),), core_pins=True)
    client = FakeClient(
        [
            release("v9.9.9"),
            FakeResponse(text=HELLO),
            FakeResponse(text=f'dependencies = [{PIN}1"]'),
            FakeResponse(text="changed after the release\n"),
            FakeResponse(text='dependencies = ["httpx[socks]==0.29.0"]'),
        ]
    )

    errors, warnings = compat.run_checks(client)

    assert errors == []
    assert warnings == [
        (
            "Upstream main changed tools/registry.py to "
            "746c21705532133a692d4a96009362b31b4612e7. "
            "The next Hermes Agent release may need a review."
        ),
        (f"Upstream main dropped the pin {PIN}. The next Hermes Agent release may need a review."),
    ]
    assert client.urls == [
        LATEST,
        f"{SOURCE}/v9.9.9/tools/registry.py",
        f"{SOURCE}/v9.9.9/pyproject.toml",
        f"{SOURCE}/main/tools/registry.py",
        f"{SOURCE}/main/pyproject.toml",
    ]
    assert capsys.readouterr().out.splitlines()[0] == (
        "Hermes Agent v9.9.9 is newer than the reviewed v0.23.5."
    )


def test_run_checks_fails_when_the_latest_release_changes_a_locked_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pin_checks(monkeypatch, (locked("tools/registry.py", HELLO_SHA, "hello"),), core_pins=False)
    client = FakeClient([release("v0.22.0"), FakeResponse(text=""), FakeResponse(text=HELLO)])

    errors, warnings = compat.run_checks(client)

    assert errors == [
        (
            f"Source changed for tools/registry.py in Hermes Agent v0.22.0: {HELLO_SHA} to "
            f"{EMPTY_SHA}. Review the official Hermes Agent diff before updating this lock."
        )
    ]
    assert warnings == []


def test_run_checks_stops_when_the_release_lookup_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    pin_checks(monkeypatch, (locked("tools/registry.py", HELLO_SHA),), core_pins=False)
    client = FakeClient([FakeResponse(text="[]")])

    assert compat.run_checks(client) == (
        ["Invalid GitHub response for the latest release. Expected tag_name."],
        [],
    )
    assert client.urls == [LATEST]


class StatusClient:
    def __init__(self, outcomes: list[int | httpx.HTTPError]) -> None:
        self._outcomes = outcomes
        self.urls: list[str] = []

    def get(self, url: str, headers: dict[str, str] | None = None) -> httpx.Response:
        self.urls.append(url)
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, httpx.HTTPError):
            raise outcome
        return httpx.Response(
            outcome, text=HELLO, request=httpx.Request("GET", url, headers=headers)
        )


def record_sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    recorded: list[float] = []
    monkeypatch.setattr(compat, "_sleep", recorded.append, raising=False)
    return recorded


REGISTRY_AT_V1 = f"{SOURCE}/v1.0.0/tools/registry.py"


@pytest.mark.parametrize("first", [429, 503, httpx.ConnectError("refused")])
def test_read_source_retries_a_transient_failure(
    monkeypatch: pytest.MonkeyPatch, first: int | httpx.HTTPError
) -> None:
    sleeps = record_sleeps(monkeypatch)
    client = StatusClient([first, 200])

    assert compat.read_source(client, "tools/registry.py", "v1.0.0") == (
        compat.SourceContent(sha=HELLO_SHA, text=HELLO),
        [],
    )
    assert sleeps == [2.0]
    assert client.urls == [REGISTRY_AT_V1, REGISTRY_AT_V1]


def test_read_source_names_the_last_status_once_retries_run_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sleeps = record_sleeps(monkeypatch)
    client = StatusClient([429, 502, 500])

    assert compat.read_source(client, "tools/registry.py", "v1.0.0") == (
        None,
        ["Source fetch failed for tools/registry.py at v1.0.0. Retry after HTTP 500."],
    )
    assert sleeps == [2.0, 8.0]


def test_read_source_does_not_retry_a_missing_file(monkeypatch: pytest.MonkeyPatch) -> None:
    sleeps = record_sleeps(monkeypatch)
    client = StatusClient([404])

    assert compat.read_source(client, "tools/registry.py", "v1.0.0") == (
        None,
        ["Source fetch failed for tools/registry.py at v1.0.0. Retry after HTTP 404."],
    )
    assert sleeps == []
    assert client.urls == [REGISTRY_AT_V1]

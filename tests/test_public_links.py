# SPDX-FileCopyrightText: 2026 Xquik Contributors
# SPDX-License-Identifier: MIT

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import httpx
import pytest
from scripts import check_public_links

ROOT = Path(__file__).parents[1]


@dataclass(frozen=True)
class FakeResponse:
    status_code: int
    headers: dict[str, str] = field(default_factory=dict)


class FakeClient:
    def __init__(self, responses: list[int | FakeResponse | httpx.HTTPError]) -> None:
        self._responses = responses
        self.requests: list[tuple[str, str]] = []

    def request(self, method: str, url: str) -> FakeResponse:
        self.requests.append((method, url))
        response = self._responses.pop(0)
        if isinstance(response, httpx.HTTPError):
            raise response

        if isinstance(response, FakeResponse):
            return response

        return FakeResponse(response)


def test_strip_trailing_url_punctuation_keeps_url_body() -> None:
    url = "https://github.com/Xquik-dev/hermes-tweet#readme)."

    stripped_url = check_public_links.strip_trailing_url_punctuation(url)

    assert stripped_url == "https://github.com/Xquik-dev/hermes-tweet#readme"


def test_collect_public_urls_deduplicates_and_strips_punctuation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    public_doc = tmp_path / "README.md"
    public_doc.write_text(
        (
            "See https://github.com/Xquik-dev/hermes-tweet#readme).\n"
            "Duplicate https://github.com/Xquik-dev/hermes-tweet#readme\n"
            "Docs https://hermes-agent.nousresearch.com/docs/developer-guide/plugins"
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(check_public_links, "ROOT", tmp_path)

    urls = check_public_links.collect_public_urls(("README.md",))

    assert urls == [
        "https://github.com/Xquik-dev/hermes-tweet#readme",
        "https://hermes-agent.nousresearch.com/docs/developer-guide/plugins",
    ]


def test_public_link_scan_includes_github_community_docs() -> None:
    expected_files = {
        ".github/CONTRIBUTING.md",
        ".github/ISSUE_TEMPLATE/bug_report.md",
        ".github/ISSUE_TEMPLATE/feature_request.md",
        ".github/PULL_REQUEST_TEMPLATE.md",
        ".github/SECURITY.md",
        "CODE_OF_CONDUCT.md",
    }

    assert expected_files <= set(check_public_links.PUBLIC_LINK_FILES)


def test_public_link_scan_includes_github_repository_config() -> None:
    expected_files = {
        ".github/FUNDING.yml",
        ".github/dependabot.yml",
        "bin/check-local",
        "bin/release-local",
        "scripts/plugin-scan",
        ".clusterfuzzlite/Dockerfile",
        ".clusterfuzzlite/build.sh",
        ".clusterfuzzlite/project.yaml",
        ".dockerignore",
    }

    assert expected_files <= set(check_public_links.PUBLIC_LINK_FILES)


def test_main_accepts_targeted_public_files(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    public_doc = tmp_path / "README.md"
    public_doc.write_text("Docs https://example.com/readme", encoding="utf-8")
    ignored_doc = tmp_path / "after-install.md"
    ignored_doc.write_text("Docs https://example.com/ignored", encoding="utf-8")
    checked_urls: list[str] = []

    def fake_check_public_links(urls: list[str]) -> list[check_public_links.LinkFailure]:
        checked_urls.extend(urls)
        return []

    monkeypatch.setattr(check_public_links, "ROOT", tmp_path)
    monkeypatch.setattr(check_public_links, "check_public_links", fake_check_public_links)

    result = check_public_links.main(("README.md",))
    captured = capsys.readouterr()

    assert result == 0
    assert checked_urls == ["https://example.com/readme"]
    assert captured.out == "checked=1 failures=0\n"
    assert captured.err == ""


def test_main_reports_targeted_link_failures(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    public_doc = tmp_path / "README.md"
    public_doc.write_text("Docs https://example.com/missing", encoding="utf-8")

    def fake_check_public_links(urls: list[str]) -> list[check_public_links.LinkFailure]:
        assert urls == ["https://example.com/missing"]
        return [
            check_public_links.LinkFailure(
                url="https://example.com/missing",
                reason="HTTP 404",
            ),
        ]

    monkeypatch.setattr(check_public_links, "ROOT", tmp_path)
    monkeypatch.setattr(check_public_links, "check_public_links", fake_check_public_links)

    result = check_public_links.main(("README.md",))
    captured = capsys.readouterr()

    assert result == 1
    assert captured.out == "checked=1 failures=1\nHTTP 404 https://example.com/missing\n"
    assert captured.err == ""


def test_main_rejects_unregistered_targets(
    capsys: pytest.CaptureFixture[str],
) -> None:
    result = check_public_links.main(("private-notes.md",))
    captured = capsys.readouterr()

    assert result == 1
    assert captured.out == "unregistered public files: private-notes.md\n"
    assert captured.err == ""


def test_main_rejects_absolute_targets_outside_repo(
    capsys: pytest.CaptureFixture[str],
) -> None:
    outside_path = ROOT.parent / "private-notes.md"

    result = check_public_links.main((str(outside_path),))
    captured = capsys.readouterr()

    assert result == 1
    assert captured.out == f"unregistered public files: {outside_path}\n"
    assert captured.err == ""


def test_check_public_url_falls_back_from_head_405_to_get_success() -> None:
    client = FakeClient([405, 200])

    failure = check_public_links.check_public_url(client, "https://example.com")

    assert failure is None
    assert client.requests == [("HEAD", "https://example.com"), ("GET", "https://example.com")]


def test_check_public_url_falls_back_from_head_error_to_get_success() -> None:
    client = FakeClient([httpx.ConnectError("head failed"), 200])

    failure = check_public_links.check_public_url(client, "https://example.com")

    assert failure is None
    assert client.requests == [("HEAD", "https://example.com"), ("GET", "https://example.com")]


def test_check_public_url_reports_last_request_error() -> None:
    client = FakeClient(
        [
            httpx.ConnectError("head failed"),
            httpx.ConnectError("get failed"),
        ],
    )

    failure = check_public_links.check_public_url(client, "https://example.com")

    assert failure == check_public_links.LinkFailure(
        url="https://example.com",
        reason="ConnectError",
    )
    assert client.requests == [("HEAD", "https://example.com"), ("GET", "https://example.com")]


@pytest.mark.parametrize("status", [403, 429])
def test_check_public_url_accepts_a_live_host_that_refuses_the_scanner(status: int) -> None:
    client = FakeClient([status])

    failure = check_public_links.check_public_url(client, "https://example.com/private")

    assert failure is None
    assert client.requests == [("HEAD", "https://example.com/private")]


def test_check_public_url_accepts_known_bearer_challenge() -> None:
    client = FakeClient(
        [
            FakeResponse(
                401,
                headers={
                    "www-authenticate": (
                        'Bearer realm="OAuth", '
                        'resource_metadata="https://xquik.com/.well-known/'
                        'oauth-protected-resource/mcp"'
                    )
                },
            )
        ]
    )

    failure = check_public_links.check_public_url(client, "https://xquik.com/mcp")

    assert failure is None
    assert client.requests == [("HEAD", "https://xquik.com/mcp")]


@pytest.mark.parametrize(
    ("url", "failure"),
    [
        ("https://xquik.com/mcp", None),
        (
            "https://example.com/other",
            check_public_links.LinkFailure(url="https://example.com/other", reason="HTTP 405"),
        ),
    ],
)
def test_check_public_url_accepts_405_only_from_the_mcp_endpoint(
    url: str, failure: check_public_links.LinkFailure | None
) -> None:
    client = FakeClient([FakeResponse(405), FakeResponse(405)])

    assert check_public_links.check_public_url(client, url) == failure
    assert client.requests == [("HEAD", url), ("GET", url)]


def test_check_public_url_rejects_unexpected_unauthorized_response() -> None:
    client = FakeClient([FakeResponse(401)])

    failure = check_public_links.check_public_url(client, "https://xquik.com/mcp")

    assert failure == check_public_links.LinkFailure(
        url="https://xquik.com/mcp",
        reason="HTTP 401",
    )


def test_check_public_url_reports_http_failure() -> None:
    client = FakeClient([404])

    failure = check_public_links.check_public_url(client, "https://example.com/missing")

    assert failure == check_public_links.LinkFailure(
        url="https://example.com/missing",
        reason="HTTP 404",
    )

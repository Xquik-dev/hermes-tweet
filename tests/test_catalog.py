# SPDX-FileCopyrightText: 2026 Xquik Contributors
# SPDX-License-Identifier: MIT

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from hermes_tweet.catalog import (
    ENDPOINTS,
    Endpoint,
    explore,
    find_endpoint,
    matches_path,
    normalize_limit,
    normalize_method,
)

if TYPE_CHECKING:
    from hermes_tweet.client import JsonValue

ROOT = Path(__file__).parents[1]


def mpp_price(endpoint: dict[str, JsonValue]) -> JsonValue:
    mpp = endpoint["mpp"]
    assert isinstance(mpp, dict)
    return mpp["price"]


def test_readme_endpoint_count_matches_bundled_catalog() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    match = re.search(r"Explore (\d+) OpenAPI-generated endpoints", readme)

    assert match is not None
    assert int(match.group(1)) == len(ENDPOINTS)


def test_matches_openapi_path_parameters() -> None:
    assert matches_path("/api/v1/x/tweets/{id}", "/api/v1/x/tweets/123") is True
    assert matches_path("/api/v1/x/tweets/{id}", "/api/v1/x/tweets/123?expand=author") is True
    assert matches_path(" /api/v1/x/tweets/{id} ", " /api/v1/x/tweets/123 ") is True
    assert matches_path("/api/v1/x/tweets/:id", "/api/v1/x/tweets/123") is True
    assert (
        matches_path(
            "/api/v1/x/tweets/:id",
            "https://api.xquik.com/api/v1/x/tweets/123#metrics",
        )
        is True
    )
    assert matches_path("/api/v1/x/tweets/{id}/extra", "/api/v1/x/tweets//extra") is False
    assert matches_path("/api/v1/x/tweets/:id/extra", "/api/v1/x/tweets//extra") is False
    assert matches_path("/api/v1/x/tweets/{id}", "/api/v1/x/tweets/") is False
    assert matches_path("/api/v1/x/tweets/{id}", "/api/v1/x/tweets/123/extra") is False
    assert matches_path("/api/v1/x/tweets/{id}", "/api/v1/x/users/123") is False
    assert matches_path("/api/v1/x/tweets/{id}", "/api/v1/x/tweets") is False


@pytest.mark.parametrize("template", ["/api/v1/x/lists/{id}/tweets", "/api/v1/x/lists/:id/tweets"])
@pytest.mark.parametrize(
    "path_id",
    [
        "44196397",
        "nasa",
        "user.name",
        "a..b",
        "...",
        ".name",
        "name.",
        "a%20b",
        "100%25",
        "a%2Fb",
        "a;b",
        "123;",
        "https%3A%2F%2Fx.com%2Fi%2Flists%2F20",
    ],
)
def test_matches_usual_path_ids(template: str, path_id: str) -> None:
    assert matches_path(template, f"/api/v1/x/lists/{path_id}/tweets") is True


def test_catalog_contains_tweet_search() -> None:
    endpoint = find_endpoint("GET", "/api/v1/x/tweets/search")
    assert endpoint is not None
    assert endpoint.action is False
    assert find_endpoint(" get ", " /api/v1/x/tweets/search ") == endpoint
    assert find_endpoint("GET", "/api/v1/x/tweets/search?q=ai") == endpoint
    assert find_endpoint("GET", "https://api.xquik.com/api/v1/x/tweets/search?q=ai") == endpoint
    assert find_endpoint("GET", "/api/v1/missing") is None


def test_catalog_excludes_api_key_admin() -> None:
    assert find_endpoint("POST", "/api/v1/api-keys") is None


def test_catalog_excludes_account_connection_challenges() -> None:
    assert find_endpoint("POST", "/api/v1/x/account-connection-challenges/abc/submit") is None
    results = explore(
        {
            "include_actions": True,
            "query": "account-connection-challenges",
            "limit": 100,
        }
    )

    assert results == []


def test_catalog_excludes_account_connection_attempts() -> None:
    assert find_endpoint("GET", "/api/v1/x/account-connection-attempts/xatt_123") is None
    results = explore(
        {
            "include_actions": True,
            "query": "account-connection-attempts",
            "limit": 100,
        }
    )

    assert results == []


def test_catalog_excludes_binary_support_downloads() -> None:
    assert find_endpoint("GET", "/api/v1/support/attachments/att_123") is None


def test_explore_hides_actions_by_default() -> None:
    results = explore({"query": "post tweet", "limit": 100})
    assert all(item["action"] is False for item in results)
    assert explore({"query": "saved drafts", "limit": 100}) == []
    assert any(
        item["path"] == "/api/v1/drafts"
        for item in explore({"include_actions": True, "query": "saved drafts", "limit": 100})
    )


def test_catalog_marks_only_public_reads_as_non_action() -> None:
    public_reads = [endpoint for endpoint in ENDPOINTS if not endpoint.action]
    assert public_reads
    assert all(
        endpoint.method == "GET"
        and (
            endpoint.path in {"/api/v1/radar", "/api/v1/trends"}
            or endpoint.path.startswith("/api/v1/x/")
        )
        for endpoint in public_reads
    )
    for private_path in (
        "/api/v1/account",
        "/api/v1/activity",
        "/api/v1/activity/{id}",
        "/api/v1/credits",
        "/api/v1/drafts",
        "/api/v1/drafts/{id}",
        "/api/v1/draws",
        "/api/v1/draws/{id}",
        "/api/v1/extractions",
        "/api/v1/extractions/{id}",
        "/api/v1/monitors",
        "/api/v1/monitors/keywords",
        "/api/v1/monitors/posts",
        "/api/v1/styles",
        "/api/v1/styles/{id}/performance",
        "/api/v1/x/tweets/{id}/favoriters",
        "/api/v1/x/users/{id}/followers-you-know",
        "/api/v1/x/users/{id}/likes",
        "/api/v1/x/write-actions/{id}",
    ):
        endpoint = find_endpoint("GET", private_path)
        assert endpoint is not None
        assert endpoint.action is True


def test_explore_parses_string_boolean_filters() -> None:
    hidden_actions = explore({"include_actions": "false", "query": "compose", "limit": 100})
    visible_actions = explore({"include_actions": "true", "query": "compose", "limit": 100})
    paid = explore({"free": "false", "include_actions": "true", "limit": 100})
    mpp_disabled = explore({"include_actions": "true", "limit": 100, "mpp": "false"})

    assert all(item["action"] is False for item in hidden_actions)
    assert any(item["action"] is True for item in visible_actions)
    assert paid
    assert all(item["free"] is False for item in paid)
    assert mpp_disabled
    assert all("mpp" not in item for item in mpp_disabled)


def test_explore_ignores_unknown_boolean_filter_strings() -> None:
    unfiltered = explore({"category": "tweets", "include_actions": True, "limit": 100})
    unknown_free = explore(
        {
            "category": "tweets",
            "free": "maybe",
            "include_actions": True,
            "limit": 100,
        }
    )

    assert unknown_free == unfiltered


def test_explore_ignores_malformed_optional_text_filters() -> None:
    unfiltered = explore({"include_actions": True, "limit": 100})
    malformed = explore(
        {
            "category": 123,
            "include_actions": True,
            "limit": 100,
            "method": True,
            "path": False,
            "query": [],
        }
    )
    blank_method = explore({"include_actions": True, "limit": 100, "method": "  "})

    assert malformed == unfiltered
    assert blank_method == unfiltered


def test_explore_filters_catalog() -> None:
    results = explore(
        {
            "category": "tweets",
            "free": False,
            "include_actions": True,
            "method": "GET",
            "mpp": True,
            "path": "/api/v1/x/tweets/{id}",
            "query": "tweet",
        }
    )

    assert results
    assert results[0]["path"] == "/api/v1/x/tweets/{id}"


def test_catalog_matches_paid_read_and_direct_mpp_contract() -> None:
    paid_reads = explore(
        {
            "free": False,
            "include_actions": True,
            "method": "GET",
            "limit": 100,
        }
    )
    direct_mpp = explore(
        {
            "include_actions": True,
            "method": "GET",
            "mpp": True,
            "limit": 100,
        }
    )

    assert len(paid_reads) == 96
    assert {item["path"]: mpp_price(item) for item in direct_mpp} == {
        "/api/v1/trends": "$0.00015/call",
        "/api/v1/x/articles/{tweetId}": "$0.00075/call",
        "/api/v1/x/broadcasts/{id}": "$0.00015/call",
        "/api/v1/x/communities/{id}/analytics": "$0.00015/call",
        "/api/v1/x/communities/{id}/info": "$0.00015/call",
        "/api/v1/x/followers/check": "$0.00015/call",
        "/api/v1/x/lists/{id}": "$0.00015/call",
        "/api/v1/x/spaces/{id}": "$0.00015/call",
        "/api/v1/x/spaces/{id}/replay": "$0.00015/call",
        "/api/v1/x/sports/{league}/games": "$0.00015/call",
        "/api/v1/x/sports/{league}/games/{id}": "$0.00015/call",
        "/api/v1/x/sports/{league}/games/{id}/audience": "$0.00015/call",
        "/api/v1/x/sports/{league}/games/{id}/box-score": "$0.00015/call",
        "/api/v1/x/sports/{league}/games/{id}/player-props": "$0.00015/call",
        "/api/v1/x/sports/{league}/games/{id}/plays": "$0.00015/call",
        "/api/v1/x/sports/{league}/games/{id}/roster": "$0.00015/call",
        "/api/v1/x/trends": "$0.00015/call",
        "/api/v1/x/tweets/{id}": "$0.00015/call",
        "/api/v1/x/tweets/{id}/embed": "$0.00015/call",
        "/api/v1/x/tweets/{id}/translation": "$0.00015/call",
        "/api/v1/x/users/{id}": "$0.00015/call",
    }


def test_explore_filters_catalog_with_copied_url_path() -> None:
    results = explore(
        {
            "include_actions": True,
            "path": "https://api.xquik.com/api/v1/x/tweets/search?q=ai#results",
        }
    )

    assert results
    assert results[0]["path"] == "/api/v1/x/tweets/search"


def test_normalizers() -> None:
    truthy_limit = True
    falsey_limit = False

    assert normalize_method(None) == "GET"
    assert normalize_method("post") == "POST"
    assert normalize_method(" post ") == "POST"
    assert normalize_method("") == "GET"
    assert normalize_method(123) == "GET"
    assert normalize_method(None, default="POST") == "POST"
    assert normalize_limit(None) == 25
    assert normalize_limit(truthy_limit) == 25
    assert normalize_limit(falsey_limit) == 25
    assert normalize_limit(0) == 1
    assert normalize_limit("0") == 1
    assert normalize_limit(" 7 ") == 7
    assert normalize_limit(101) == 100
    assert normalize_limit("101") == 100
    assert normalize_limit(7) == 7
    assert normalize_limit("seven") == 25


def test_endpoint_to_dict_includes_optional_fields() -> None:
    endpoint = Endpoint(
        action=True,
        category="tweets",
        free=False,
        method="GET",
        mpp={"intent": "charge", "price": "$0.00015/call"},
        parameters=({"name": "q", "in": "query", "required": True, "type": "string"},),
        path="/api/v1/x/tweets/search",
        response_shape="OK",
        summary="Search tweets",
    )

    assert endpoint.to_dict() == {
        "action": True,
        "category": "tweets",
        "free": False,
        "method": "GET",
        "mpp": {"intent": "charge", "price": "$0.00015/call"},
        "parameters": [{"name": "q", "in": "query", "required": True, "type": "string"}],
        "path": "/api/v1/x/tweets/search",
        "responseShape": "OK",
        "summary": "Search tweets",
    }

# SPDX-FileCopyrightText: 2026 Xquik Contributors
# SPDX-License-Identifier: MIT

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
import yaml
from scripts import build_catalog

if TYPE_CHECKING:
    from pathlib import Path


def write_openapi(tmp_path: Path, paths: dict[str, object]) -> Path:
    source = tmp_path / "openapi.yaml"
    document: dict[str, object] = {"paths": paths}
    source.write_text(yaml.safe_dump(document), encoding="utf-8")
    return source


def test_build_skips_prohibited_account_and_support_endpoints(tmp_path: Path) -> None:
    source = write_openapi(
        tmp_path,
        {
            "/account": {"patch": {"summary": "Update account"}},
            "/support/tickets": {"get": {"summary": "List tickets"}},
            "/support/attachments/{id}": {"get": {"summary": "Download support attachment"}},
            "/credits/topup/redirect": {"get": {"summary": "Start checkout"}},
            "/guest-wallets": {"post": {"summary": "Create guest wallet"}},
            "/guest-wallets/status": {"get": {"summary": "Get guest wallet"}},
            "/guest-wallets/topups": {"post": {"summary": "Top up guest wallet"}},
            "/x/account-connection-challenges/{id}/submit": {
                "post": {"summary": "Submit account challenge"}
            },
            "/x/account-connection-attempts/{id}": {
                "get": {"summary": "Get account connection status"}
            },
            "/x/tweets/search": {"get": {"summary": "Search tweets"}},
        },
    )

    endpoints = build_catalog.build(source)

    assert [endpoint["path"] for endpoint in endpoints] == ["/api/v1/x/tweets/search"]


def test_build_marks_non_get_and_action_prefix_gets_as_actions(tmp_path: Path) -> None:
    source = write_openapi(
        tmp_path,
        {
            "/events": {"get": {"summary": "List events"}},
            "/x/tweets": {"post": {"summary": "Create tweet"}},
            "/x/tweets/search": {"get": {"summary": "Search tweets"}},
        },
    )

    endpoints = build_catalog.build(source)
    actions_by_path = {endpoint["path"]: endpoint["action"] for endpoint in endpoints}

    assert actions_by_path == {
        "/api/v1/events": True,
        "/api/v1/x/tweets": True,
        "/api/v1/x/tweets/search": False,
    }


def test_build_extracts_parameters_request_body_response_and_payment(
    tmp_path: Path,
) -> None:
    source = write_openapi(
        tmp_path,
        {
            "/x/tweets/search": {
                "parameters": [
                    {
                        "name": "cursor",
                        "in": "query",
                        "schema": {"type": "string"},
                    }
                ],
                "get": {
                    "summary": "Search tweets",
                    "tags": ["Tweets"],
                    "parameters": [
                        {
                            "name": "q",
                            "in": "query",
                            "required": True,
                            "description": "Search query",
                            "schema": {"type": "string"},
                        }
                    ],
                    "requestBody": {"required": True, "description": "Optional JSON body"},
                    "responses": {"200": {"description": "Search result contract"}},
                    "x-payment-info": {"offers": [{"amount": "750", "intent": "charge"}]},
                },
            }
        },
    )

    [endpoint] = build_catalog.build(source)

    assert endpoint == {
        "action": False,
        "category": "tweets",
        "free": False,
        "method": "GET",
        "mpp": {"intent": "charge", "price": "$0.00075/call"},
        "parameters": [
            {
                "name": "cursor",
                "in": "query",
                "required": False,
                "type": "string",
                "description": "",
            },
            {
                "name": "q",
                "in": "query",
                "required": True,
                "type": "string",
                "description": "Search query",
            },
            {
                "name": "body",
                "in": "body",
                "required": True,
                "type": "object",
                "description": "Optional JSON body",
            },
        ],
        "path": "/api/v1/x/tweets/search",
        "responseShape": "Search result contract",
        "summary": "Search tweets",
    }


def test_build_resolves_referenced_parameters_and_skips_unnamed_entries(
    tmp_path: Path,
) -> None:
    source = tmp_path / "openapi.yaml"
    document: dict[str, object] = {
        "components": {
            "parameters": {
                "Cursor": {
                    "name": "cursor",
                    "in": "query",
                    "description": "Pagination cursor",
                    "schema": {"type": "string"},
                }
            }
        },
        "paths": {
            "/x/tweets/search": {
                "get": {
                    "summary": "Search tweets",
                    "parameters": [
                        {"$ref": "#/components/parameters/Cursor"},
                        {"$ref": "#/components/parameters/Missing"},
                        {},
                    ],
                }
            }
        },
    }
    source.write_text(yaml.safe_dump(document), encoding="utf-8")

    [endpoint] = build_catalog.build(source)

    assert endpoint["parameters"] == [
        {
            "name": "cursor",
            "in": "query",
            "required": False,
            "type": "string",
            "description": "Pagination cursor",
        }
    ]


def test_build_rejects_payment_metadata_without_a_valid_offer(tmp_path: Path) -> None:
    source = write_openapi(
        tmp_path,
        {
            "/x/trends": {
                "get": {
                    "summary": "X trends",
                    "x-payment-info": {"offers": []},
                }
            }
        },
    )

    with pytest.raises(
        ValueError,
        match=r"Invalid x-payment-info\. Add a valid first offer amount\.",
    ):
        build_catalog.build(source)


def test_build_defaults_empty_metadata(tmp_path: Path) -> None:
    source = write_openapi(
        tmp_path,
        {
            "credits": {
                "get": {
                    "description": "Trend lookup",
                    "parameters": [{"name": "limit", "schema": {"schema": {"type": "integer"}}}],
                }
            }
        },
    )

    [endpoint] = build_catalog.build(source)

    assert endpoint["category"] == "uncategorized"
    assert endpoint["free"] is True
    assert endpoint["method"] == "GET"
    assert endpoint["mpp"] is None
    assert endpoint["parameters"] == [
        {
            "name": "limit",
            "in": "query",
            "required": False,
            "type": "integer",
            "description": "",
        }
    ]
    assert endpoint["path"] == "/api/v1/credits"
    assert endpoint["responseShape"] == ""
    assert endpoint["summary"] == "Trend lookup"


def test_build_marks_operations_that_can_answer_402_as_paid(tmp_path: Path) -> None:
    source = write_openapi(
        tmp_path,
        {
            "/x/bookmarks": {
                "get": {
                    "responses": {
                        "200": {"description": "Page"},
                        "402": {"description": "No credits"},
                    }
                }
            },
            "/x/media/download": {"post": {"responses": {402: {"description": "No credits"}}}},
            "/radar": {"get": {"responses": {"200": {"description": "Page"}}}},
        },
    )

    endpoints = build_catalog.build(source)

    assert {(endpoint["method"], endpoint["path"]): endpoint["free"] for endpoint in endpoints} == {
        ("GET", "/api/v1/radar"): True,
        ("GET", "/api/v1/x/bookmarks"): False,
        ("POST", "/api/v1/x/media/download"): False,
    }


def test_build_reads_status_codes_that_yaml_parses_as_numbers(tmp_path: Path) -> None:
    source = write_openapi(
        tmp_path,
        {"/radar": {"get": {"responses": {200: {"description": "Radar page"}}}}},
    )

    [endpoint] = build_catalog.build(source)

    assert endpoint["responseShape"] == "Radar page"


def test_build_skips_operations_the_spec_keeps_from_agents(tmp_path: Path) -> None:
    source = write_openapi(
        tmp_path,
        {
            "/api/oauth/token": {
                "post": {"x-mcp-exclusion-reason": "OAuth sign-in stays in the browser."}
            },
            "/x/account-connection-links": {
                "get": {"x-mcp-exclusion-reason": "A connect link works like a password."},
            },
            "/x/tweets/search": {"get": {"summary": "Search tweets"}},
        },
    )

    endpoints = build_catalog.build(source)

    assert [endpoint["path"] for endpoint in endpoints] == ["/api/v1/x/tweets/search"]


def test_build_skips_path_keys_that_are_not_text(tmp_path: Path) -> None:
    source = tmp_path / "openapi.yaml"
    source.write_text(
        "paths:\n"
        "  1:\n    get:\n      summary: Numbered path\n"
        "  /x/trends:\n    get:\n      summary: X trends\n",
        encoding="utf-8",
    )

    [endpoint] = build_catalog.build(source)

    assert endpoint["path"] == "/api/v1/x/trends"

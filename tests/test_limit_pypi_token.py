# SPDX-FileCopyrightText: 2026 Xquik Contributors
# SPDX-License-Identifier: MIT

from __future__ import annotations

import io
import runpy
import sys
import time

import pytest
from scripts import limit_pypi_token
from tests import pypi_tokens

NOW = 1_800_000_000
PROJECT = b'[1, ["hermes-tweet"]]'
EXPIRY = b"[0, 1800000300, 1799999940]"
LONG_CAVEAT = b'[1, ["' + b"a" * 200 + b'"]]'


def swap(data: bytes, old: bytes, new: bytes) -> str:
    assert data.count(old) == 1
    return pypi_tokens.encode(data.replace(old, new))


def test_mint_adds_the_project_and_the_expiry_to_a_wide_token() -> None:
    limited = limit_pypi_token.mint(pypi_tokens.fake(), NOW)
    assert pypi_tokens.verified_caveats(limited) == (PROJECT, EXPIRY)


def test_mint_keeps_every_caveat_the_token_already_has() -> None:
    limited = limit_pypi_token.mint(pypi_tokens.fake(b'[3, "fake-user"]', LONG_CAVEAT), NOW)
    assert pypi_tokens.verified_caveats(limited) == (
        b'[3, "fake-user"]',
        LONG_CAVEAT,
        PROJECT,
        EXPIRY,
    )


def test_check_accepts_a_minted_token_until_it_expires() -> None:
    limited = limit_pypi_token.mint(pypi_tokens.fake(), NOW)
    limit_pypi_token.check(limited, NOW)
    limit_pypi_token.check(limited, NOW + 299)


@pytest.mark.parametrize(
    ("caveats", "now", "reason"),
    [
        ((), NOW, "The token is not limited to hermes-tweet."),
        ((EXPIRY,), NOW, "The token is not limited to hermes-tweet."),
        ((b'[1, ["other-project"]]', EXPIRY), NOW, "The token is not limited to hermes-tweet."),
        (
            (b'[1, ["hermes-tweet", "other-project"]]', EXPIRY),
            NOW,
            "The token is not limited to hermes-tweet.",
        ),
        ((PROJECT,), NOW, "The token does not expire."),
        ((PROJECT, b"[0, 1800000300]"), NOW, "The token does not expire."),
        ((PROJECT, b"[0, later, 1799999940]"), NOW, "The token does not expire."),
        ((PROJECT, b"[0, " + b"9" * 5000 + b", 0]"), NOW, "The token does not expire."),
        ((PROJECT, b"[0, 1800000300, sooner]"), NOW, "The token does not expire."),
        (
            (PROJECT, b"[0, 1800000301, 1799999940]"),
            NOW,
            "The token lasts longer than 300 seconds.",
        ),
        ((PROJECT, EXPIRY), NOW + 300, "The token is not valid now."),
        ((PROJECT, EXPIRY, b"[0, 1800000100, 1800000050]"), NOW, "The token is not valid now."),
    ],
)
def test_check_refuses_a_token_that_is_wider_or_longer(
    caveats: tuple[bytes, ...], now: int, reason: str
) -> None:
    with pytest.raises(limit_pypi_token.TokenError, match=f"^{reason}$"):
        limit_pypi_token.check(pypi_tokens.fake(*caveats), now)


@pytest.mark.parametrize(
    "token",
    [
        "",
        "pypi-",
        "fake-token",
        "pypi-not base64!",
        pypi_tokens.encode(pypi_tokens.raw(version=1)),
        pypi_tokens.encode(pypi_tokens.raw(location=b"test.pypi.org")),
        pypi_tokens.encode(pypi_tokens.raw()[:-1]),
        pypi_tokens.encode(pypi_tokens.raw()[:20]),
        pypi_tokens.encode(pypi_tokens.raw() + b"\0"),
        pypi_tokens.encode(b"\x02\x01\xff\xff\xff\xff\xff\x01"),
        swap(pypi_tokens.raw(PROJECT), b"\x02\x15" + PROJECT, b"\x01\x15" + PROJECT),
        swap(pypi_tokens.raw(PROJECT), PROJECT + b"\0", PROJECT + b"\x04"),
        swap(pypi_tokens.raw(), b"\x06\x20", b"\x06\x1f"),
    ],
)
def test_no_damaged_or_foreign_token_is_limited(token: str) -> None:
    with pytest.raises(limit_pypi_token.TokenError) as refusal:
        limit_pypi_token.mint(token, NOW)
    assert not token or token not in str(refusal.value)


def test_the_command_limits_and_then_accepts_a_token(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(pypi_tokens.fake() + "\n"))
    assert limit_pypi_token.main(["mint"]) == 0
    limited, errors = capsys.readouterr()
    assert errors == ""
    limit_pypi_token.check(limited, int(time.time()))
    monkeypatch.setattr("sys.stdin", io.StringIO(limited))
    assert limit_pypi_token.main(["check"]) == 0
    assert capsys.readouterr() == ("", "")


def test_the_command_refuses_a_wide_token_and_prints_no_token(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(pypi_tokens.fake()))
    assert limit_pypi_token.main(["check"]) == 1
    assert capsys.readouterr() == (
        "",
        "limit_pypi_token: The token is not limited to hermes-tweet.\n",
    )


def test_the_command_refuses_an_input_that_is_not_text(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    damaged = io.TextIOWrapper(io.BytesIO(b"pypi-\xff\n"), encoding="utf-8")
    monkeypatch.setattr("sys.stdin", damaged)
    assert limit_pypi_token.main(["mint"]) == 1
    assert capsys.readouterr() == ("", "limit_pypi_token: The token is not a PyPI token.\n")


@pytest.mark.parametrize("command", ["mint", "check"])
def test_the_command_refuses_an_empty_input(
    command: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert limit_pypi_token.main([command]) == 1
    assert capsys.readouterr() == ("", "limit_pypi_token: The token is not a PyPI token.\n")


def test_the_script_exits_with_the_result_of_its_command(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.argv", ["limit_pypi_token.py", "print"])
    monkeypatch.delitem(sys.modules, "scripts.limit_pypi_token")
    with pytest.raises(SystemExit) as end:
        runpy.run_module("scripts.limit_pypi_token", run_name="__main__")
    assert end.value.code == 2
    assert capsys.readouterr() == ("", f"{limit_pypi_token.USAGE}\n")


@pytest.mark.parametrize("arguments", [[], ["print"], ["mint", "check"]])
def test_the_command_takes_mint_or_check(
    arguments: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert limit_pypi_token.main(arguments) == 2
    assert capsys.readouterr() == ("", f"{limit_pypi_token.USAGE}\n")

# SPDX-FileCopyrightText: 2026 Xquik Contributors
# SPDX-License-Identifier: MIT

"""Fake PyPI macaroons. Their root key is known here, so a test can verify a signature."""

from __future__ import annotations

import base64
import hmac

from scripts import limit_pypi_token

ROOT_KEY = b"fake-root-key"
IDENTIFIER = b"fake-identifier"


def sign(caveats: tuple[bytes, ...]) -> bytes:
    key = hmac.digest(b"macaroons-key-generator", ROOT_KEY, "sha256")
    signature = hmac.digest(key, IDENTIFIER, "sha256")
    for caveat in caveats:
        signature = hmac.digest(signature, caveat, "sha256")
    return signature


def field(kind: int, value: bytes) -> bytes:
    size = bytearray()
    length = len(value)
    while length > 0x7F:
        size.append(length & 0x7F | 0x80)
        length >>= 7
    size.append(length)
    return bytes([kind]) + bytes(size) + value


def encode(data: bytes) -> str:
    return "pypi-" + base64.urlsafe_b64encode(data).decode().rstrip("=")


def raw(*caveats: bytes, location: bytes = b"pypi.org", version: int = 2) -> bytes:
    data = bytes([version]) + field(1, location) + field(2, IDENTIFIER) + b"\0"
    for caveat in caveats:
        data += field(2, caveat) + b"\0"
    return data + b"\0" + field(6, sign(caveats))


def fake(*caveats: bytes) -> str:
    return encode(raw(*caveats))


def verified_caveats(token: str) -> tuple[bytes, ...]:
    macaroon = limit_pypi_token.parse(token)
    assert macaroon.identifier == IDENTIFIER
    assert macaroon.signature == sign(macaroon.caveats)
    return macaroon.caveats

# SPDX-FileCopyrightText: 2026 Xquik Contributors
# SPDX-License-Identifier: MIT

"""Limit a PyPI token to this project and 5 minutes, and refuse any other token.

A PyPI token is a macaroon, so its holder can add caveats to it offline, and PyPI
holds the result to all of them. This script reads a token from standard input.
`mint` writes the limited token to standard output, and `check` accepts only a
limited one. It runs with `python -I -S`, so it loads only the standard library.

https://pypi.org/help/#apitoken and https://pypitoken.readthedocs.io
"""

from __future__ import annotations

import base64
import binascii
import hmac
import sys
import time
from dataclasses import dataclass
from typing import NamedTuple, NoReturn

PROJECT = "hermes-tweet"
LIFETIME_SECONDS = 300
CLOCK_SKEW_SECONDS = 60
PREFIX = "pypi-"
LOCATION = b"pypi.org"
VERSION = 2
END_FIELD = 0
LOCATION_FIELD = 1
IDENTIFIER_FIELD = 2
SIGNATURE_FIELD = 6
SIGNATURE_BYTES = 32
CONTINUED = 0x80
LOW_BITS = 0x7F
LONGEST_VARINT = 5
LONGEST_TIME = 12
PROJECT_CAVEAT = f'[1, ["{PROJECT}"]]'.encode()
EXPIRY_START = b"[0, "
EXPIRY_END = b"]"
USAGE = "Run limit_pypi_token.py mint or limit_pypi_token.py check."


class TokenError(Exception):
    """Say why a token is refused, without the token."""


class Macaroon(NamedTuple):
    identifier: bytes
    caveats: tuple[bytes, ...]
    signature: bytes


def refuse(reason: str) -> NoReturn:
    raise TokenError(reason)


@dataclass
class Reader:
    """Read the version 2 binary form of a macaroon."""

    data: bytes
    position: int = 0

    def byte(self) -> int:
        if self.position >= len(self.data):
            refuse("The token ends too early.")
        value = self.data[self.position]
        self.position += 1
        return value

    def length(self) -> int:
        value = 0
        for place in range(LONGEST_VARINT):
            part = self.byte()
            value |= (part & LOW_BITS) << (7 * place)
            if part < CONTINUED:
                return value
        refuse("The token holds a field of no valid length.")

    def field(self, kind: int) -> bytes:
        if self.byte() != kind:
            refuse("The token holds a field this script does not know.")
        size = self.length()
        value = self.data[self.position : self.position + size]
        if len(value) != size:
            refuse("The token ends too early.")
        self.position += size
        return value

    def at(self, kind: int) -> bool:
        return self.position < len(self.data) and self.data[self.position] == kind

    def end(self) -> None:
        if self.byte() != END_FIELD:
            refuse("The token holds a field this script does not know.")


def decode(token: str) -> bytes:
    if not token.startswith(PREFIX):
        refuse("The token is not a PyPI token.")
    body = token.removeprefix(PREFIX)
    try:
        return base64.b64decode(body + "=" * (-len(body) % 4), altchars=b"-_", validate=True)
    except (binascii.Error, ValueError):
        refuse("The token is not a PyPI token.")


def parse(token: str) -> Macaroon:
    reader = Reader(decode(token))
    if reader.byte() != VERSION:
        refuse("The token is not a version 2 macaroon.")
    if reader.field(LOCATION_FIELD) != LOCATION:
        refuse("The token is not for pypi.org.")
    identifier = reader.field(IDENTIFIER_FIELD)
    reader.end()
    caveats: list[bytes] = []
    while not reader.at(END_FIELD):
        caveats.append(reader.field(IDENTIFIER_FIELD))
        reader.end()
    reader.end()
    signature = reader.field(SIGNATURE_FIELD)
    if len(signature) != SIGNATURE_BYTES or reader.position != len(reader.data):
        refuse("The token has no valid signature field.")
    return Macaroon(identifier, tuple(caveats), signature)


def encode_length(value: int) -> bytes:
    encoded = bytearray()
    while value >= CONTINUED:
        encoded.append(value & LOW_BITS | CONTINUED)
        value >>= 7
    encoded.append(value)
    return bytes(encoded)


def encode_field(kind: int, value: bytes) -> bytes:
    return bytes([kind]) + encode_length(len(value)) + value


def serialize(macaroon: Macaroon) -> str:
    end = bytes([END_FIELD])
    data = bytes([VERSION]) + encode_field(LOCATION_FIELD, LOCATION)
    data += encode_field(IDENTIFIER_FIELD, macaroon.identifier) + end
    for caveat in macaroon.caveats:
        data += encode_field(IDENTIFIER_FIELD, caveat) + end
    data += end + encode_field(SIGNATURE_FIELD, macaroon.signature)
    return PREFIX + base64.urlsafe_b64encode(data).decode().rstrip("=")


def expiry_caveat(now: int) -> bytes:
    return f"[0, {now + LIFETIME_SECONDS}, {now - CLOCK_SKEW_SECONDS}]".encode()


def mint(token: str, now: int) -> str:
    """Add the project caveat and the expiry caveat, as any holder of a macaroon can."""
    macaroon = parse(token)
    caveats = (PROJECT_CAVEAT, expiry_caveat(now))
    signature = macaroon.signature
    for caveat in caveats:
        signature = hmac.digest(signature, caveat, "sha256")
    return serialize(Macaroon(macaroon.identifier, macaroon.caveats + caveats, signature))


def lifetime(caveat: bytes) -> tuple[int, int] | None:
    """Return when a caveat starts and expires, or None when it is of another kind."""
    if not caveat.startswith(EXPIRY_START) or not caveat.endswith(EXPIRY_END):
        return None
    expires, separator, starts = caveat[len(EXPIRY_START) : -len(EXPIRY_END)].partition(b", ")
    if not separator or not expires.isdigit() or not starts.isdigit():
        return None
    if max(len(expires), len(starts)) > LONGEST_TIME:
        return None
    return int(starts), int(expires)


def check(token: str, now: int) -> None:
    """Refuse a token that reaches another project or lasts longer than 5 minutes."""
    caveats = parse(token).caveats
    if PROJECT_CAVEAT not in caveats:
        refuse(f"The token is not limited to {PROJECT}.")
    lifetimes = [found for found in map(lifetime, caveats) if found is not None]
    if not lifetimes:
        refuse("The token does not expire.")
    starts = max(start for start, _ in lifetimes)
    expires = min(expiry for _, expiry in lifetimes)
    if expires - now > LIFETIME_SECONDS:
        refuse(f"The token lasts longer than {LIFETIME_SECONDS} seconds.")
    if not starts <= now < expires:
        refuse("The token is not valid now.")


def read_token() -> str:
    try:
        return input().strip()
    except (EOFError, UnicodeDecodeError):
        return ""


def main(arguments: list[str]) -> int:
    if arguments not in (["mint"], ["check"]):
        print(USAGE, file=sys.stderr)
        return 2
    token = read_token()
    now = int(time.time())
    try:
        if arguments == ["mint"]:
            sys.stdout.write(mint(token, now))
        else:
            check(token, now)
    except TokenError as error:
        print(f"limit_pypi_token: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

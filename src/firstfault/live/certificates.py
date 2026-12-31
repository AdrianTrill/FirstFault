"""Reads until when a certificate is valid. It is public, unlike the key next to it."""

import base64
import binascii
import re
from datetime import UTC, datetime

PEM = re.compile(r"-----BEGIN CERTIFICATE-----(.+?)-----END CERTIFICATE-----", re.DOTALL)
# How DER marks an explicit version, and the two ways to write a time.
VERSION, SHORT_TIME = 0xA0, 0x17


def valid_until(encoded: str) -> str:
    """Take what a secret holds, and return the end of its first certificate in Kubernetes' style.

    Return nothing if it isn't one.
    """
    try:
        match = PEM.search(base64.b64decode(encoded).decode("ascii"))
        return _last_day(base64.b64decode(match[1])) if match else ""
    except (binascii.Error, IndexError, UnicodeDecodeError, ValueError):
        return ""


def _last_day(der: bytes) -> str:
    """Walk to the validity, which comes after the number, the algorithm and the issuer."""
    _, certificate, _ = _part(der, 0)
    _, inside, _ = _part(der, certificate)
    tag, _, after = _part(der, inside)
    position = after if tag == VERSION else inside
    for _ in range(3):
        _, _, position = _part(der, position)
    _, first, _ = _part(der, position)
    _, _, second = _part(der, first)
    tag, start, end = _part(der, second)
    written = der[start:end].decode("ascii")
    moment = datetime.strptime(written, "%y%m%d%H%M%SZ" if tag == SHORT_TIME else "%Y%m%d%H%M%SZ")
    return f"{moment.replace(tzinfo=UTC):%Y-%m-%dT%H:%M:%SZ}"


def _part(der: bytes, position: int) -> tuple[int, int, int]:
    """Return the tag of the part that begins here, where its content begins, and where it ends."""
    tag, length, start = der[position], der[position + 1], position + 2
    if length >= 0x80:
        size = length - 0x80
        length, start = int.from_bytes(der[start : start + size]), start + size
    return tag, start, start + length

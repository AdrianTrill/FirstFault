"""Hides confidential values before anything is written down or sent to a model.

Every hidden value gets a short code, so that it stays visible when it changes, and whether two
places hold the same one.
"""

import re
from functools import lru_cache
from hashlib import sha256
from typing import Any

from firstfault.data.changes import UNKNOWN
from firstfault.live.kubectl import Json

LAST_APPLIED = "kubectl.kubernetes.io/last-applied-configuration"
# Names like bypass or nginx's proxy_pass have nothing to do with passwords.
HARMLESS_PASSES = ("by", "proxy_", "fastcgi_", "uwsgi_", "scgi_", "grpc_", "memcached_")
PASS = "".join(f"(?<!{before})" for before in HARMLESS_PASSES) + "pass(?![a-z])"
KEYS = "api|private|access|encryption|signing|master|auth|account|session|shared|hmac|license"
WORDS = (
    rf"passw(?:or)?d|passphrase|{PASS}|pwd(?![a-z])|masterauth|secret|token(?!iz)|credential|"
    rf"authorization(?![\w.-])|(?:{KEYS})[-_.]?key"
)
CONFIDENTIAL = re.compile(WORDS, re.IGNORECASE)
# These only tell where something confidential is, how long it lasts, or how it is used.
ABOUT_IT = re.compile(
    r"(name|namespace|ref|file|path|dir|type|kind|url|uri|addr|address|host|port|endpoint|server|"
    r"service|issuer|audience|algorithm|expiry|expiration|lifetime|duration|timeout|interval|"
    r"period|seconds|minutes|hours|days|age|ttl|size|length|count|limit|enabled|version|mode|"
    r"method|provider|policy)s?$",
    re.IGNORECASE,
)
HIDDEN = r"\(hidden, version \w{4}\)"
# Switches, durations, sizes, files, references such as $(NAME), ${NAME} or {{ .Values.name }}, and
# the sign that a block of lines follows.
HARMLESS = re.compile(
    rf"(?i:true|false|null|none)|\d+(?:ms|[smhd]|[KMG]i?)|(?:/[\w.-]+){{2,}}/?|{HIDDEN}|"
    r"\$\(\w+\)|\$\{\w+\}|\$[A-Z_]+|\{\{.*|[|>][-+\d]*|"
)
# An option of a command that takes its value from the next item, such as ["--token", "abc"].
OPTION = re.compile(r"--?([\w-]+)")

NAME = rf"(?P<name>[\w.-]{{0,60}}?(?:{WORDS})[\w.-]{{0,40}})"
UNSEEN = rf"(?!{HIDDEN})"
# In quotes, which can be escaped, or up to the next space or separator.
VALUE = (
    rf"""(?P<quote>\\?["'])?{UNSEEN}(?P<value>(?(quote)(?:\\.|[^\\\n])*?(?=(?P=quote))|"""
    r"""(?!\\?["'])(?:(?:bearer|basic)[ \t]+)?[^\s"',;&]+))"""
)
IN_TEXT = [
    re.compile(pattern, re.IGNORECASE | re.MULTILINE)
    for pattern in (
        r"-----BEGIN (?P<kind>[A-Z ]*PRIVATE KEY)-----(?P<value>[^-]*)-----END (?P=kind)-----",
        # A setting with a block of lines: password: |
        rf"^(?P<indent>[ \t]*)(?:- +)?{NAME}:[ \t]*[|>][-+\d]*[ \t]*\n(?P=indent)[ \t]+"
        rf"{UNSEEN}(?P<value>\S.*(?:\n(?:(?P=indent)[ \t]+\S.*|[ \t]*$))*)",
        # A setting that has the rest of its line: password: a b, or password = a b
        rf"^[ \t]*(?:- +)?{NAME}(?:[ \t]*:[ \t]+|[ \t]+=[ \t]+){UNSEEN}(?P<value>[^\s\"'{{|>#].*)$",
        # Any other setting: "password": "abc", password=abc or --token=abc
        rf"""(?P<name>(?:{WORDS})[\w.-]{{0,40}})(?:\\?["'])?[ \t]{{0,5}}[:=][ \t]{{0,5}}{VALUE}""",
        rf"(?<![\w-])--?{NAME}[ \t]+(?!-){VALUE}",
        rf"^[ \t]*(?:requirepass|masterauth)[ \t]+{VALUE}",
        rf"(?:password|identified by)[ \t]+'{UNSEEN}(?P<value>[^'\n]+)'",
        # In addresses: postgres://web:abc@db/shop, or web:abc@tcp(db:3306)/shop
        r"://[^\s:/@]*:(?P<value>[^\s@/]+)(?=@)",
        r"(?<![\w.-])[\w.-]+:(?P<value>[^\s@/]+)(?=@\w*\()",
    )
]
# Most texts hold nothing of all that.
HINT = re.compile(rf"{WORDS}|://|PRIVATE KEY|identified by|@\w*\(", re.IGNORECASE)


def hide_confidential(body: Json) -> Json:
    """Return a copy without confidential values. Doing it again changes nothing."""
    metadata = dict(body["metadata"])
    # It repeats the whole object, including its confidential values.
    notes = {k: v for k, v in (metadata.get("annotations") or {}).items() if k != LAST_APPLIED}
    managed = (
        {"managedFields": metadata.pop("managedFields")} if "managedFields" in metadata else {}
    )
    if notes:
        # Here, a secret is only ever mentioned by its name.
        metadata["annotations"] = {k: _hide(v, k.replace("secret", "")) for k, v in notes.items()}
    else:
        metadata.pop("annotations", None)
    rest = {key: _hide(value, key) for key, value in body.items() if key != "metadata"}
    return {**rest, "metadata": metadata | managed}


def _hide(value: Any, name: str) -> Any:
    if isinstance(value, dict):
        # Such as a variable: {"name": "DB_PASSWORD", "value": "abc"}.
        called = value["name"] if isinstance(value.get("name"), str) else name
        return {key: _hide(item, called if key == "value" else key) for key, item in value.items()}
    if isinstance(value, list):
        options = [None, *(isinstance(item, str) and OPTION.fullmatch(item) for item in value)]
        return [
            _hide(item, option[1] if option and not str(item).startswith("-") else name)
            for item, option in zip(value, options, strict=False)
        ]
    return _hide_text(value, name) if isinstance(value, str) else value


# The objects of a cluster repeat most of their texts.
@lru_cache(maxsize=100_000)
def _hide_text(text: str, name: str) -> str:
    if text == UNKNOWN:
        return text
    if CONFIDENTIAL.search(name):
        return text if _is_harmless(name, text) else _code(text)
    if HINT.search(text):
        for pattern in IN_TEXT:
            text = pattern.sub(_hide_match, text)
    return text


def _hide_match(found: re.Match[str]) -> str:
    value = found["value"].strip()
    if _is_harmless(found.groupdict().get("name", ""), value):
        return found[0]
    start, end = (place - found.start() for place in found.span("value"))
    return f"{found[0][:start]}{_code(value)}{found[0][end:]}"


def _is_harmless(name: str, value: str) -> bool:
    # A number can be a password, but it is no token. There it is a limit.
    is_limit = value.isdigit() and "token" in name.lower()
    return is_limit or bool(ABOUT_IT.search(name) or HARMLESS.fullmatch(value))


def _code(value: str) -> str:
    return f"(hidden, version {sha256(value.encode()).hexdigest()[:4]})"

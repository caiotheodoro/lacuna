#!/usr/bin/env python3
"""Provenance of one read of a host, without the credential that made it.

A row says the transport, method, public URL, time, outcome, status, response size and
SHA-256, and the rate-limit headers the host sent. A signed redirect target keeps only
its scheme, host and path: its query is a credential and is never written. Error text is
short and has every query string blanked. These rows are evidence of how a record was
read; they are not the answer read.
"""

from __future__ import annotations

import hashlib
import re
import time
import urllib.error
import urllib.parse

QUERY_OK = {"api.github.com": {"filter", "per_page"}, "huggingface.co": {"recursive"}}
SECRET_QUERY = {"access_token", "token", "sig", "signature", "x-amz-signature"}
RATE_HEADERS = (
    "x-ratelimit-limit",
    "x-ratelimit-remaining",
    "x-ratelimit-reset",
    "x-ratelimit-used",
    "retry-after",
)
QUERY = re.compile(r"\?[^\s]*")
MAX_ERROR = 180


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def public_url(url: str) -> str:
    """The URL as evidence may hold it: no userinfo, and no query off the APIs."""
    p = urllib.parse.urlsplit(url)
    host = p.netloc.rsplit("@", 1)[-1].lower()
    query = p.query if host in QUERY_OK else ""
    return urllib.parse.urlunsplit((p.scheme, host, p.path, query, ""))


def clean_error(text: object) -> str:
    return QUERY.sub("?<query not recorded>", str(text))[:MAX_ERROR]


def rate(headers) -> dict[str, str]:
    """The rate-limit headers exactly as strings, when the host sent them."""
    if not headers:
        return {}
    return {k: str(headers.get(k)) for k in RATE_HEADERS if headers.get(k) is not None}


def row(
    url: str,
    *,
    status: int | None = None,
    headers=None,
    body: bytes | None = None,
    outcome: str = "read",
    error: object | None = None,
    transport: str = "https",
    method: str = "GET",
    **extra: object,
) -> dict:
    out = {
        "transport": transport,
        "method": method,
        "url": public_url(url),
        "at": now(),
        "outcome": outcome,
    }
    if status is not None:
        out["status"] = status
    if error is not None:
        out["error"] = clean_error(error)
    if headers is not None and (r := rate(headers)):
        out["rate_limit"] = r
    if body is not None:
        out["bytes"] = len(body)
        out["body_sha256"] = hashlib.sha256(body).hexdigest()
    out.update(extra)
    return out


def http_error(url: str, err: urllib.error.HTTPError, **extra: object) -> dict:
    """A row for an HTTP refusal; the body is read for classification, not written."""
    try:
        body = err.read()
    except OSError:
        body = b""
    text = body.decode("utf-8", "replace").lower()
    out = row(
        url,
        status=err.code,
        headers=err.headers,
        body=body,
        outcome="http-error",
        error=f"HTTP {err.code}",
        **extra,
    )
    if "rate limit" in text or "api rate limit exceeded" in text:
        out["rate_limit_body"] = True
    return out


def transport_error(url: str, err: BaseException, transport: str = "https", **extra) -> dict:
    return row(
        url,
        outcome="error",
        error=f"{type(err).__name__}: {err}",
        transport=transport,
        **extra,
    )


def rate_limited(read: dict) -> bool:
    r = read.get("rate_limit") or {}
    return read.get("status") in (403, 429) and bool(
        read.get("rate_limit_body") or r.get("retry-after") or r.get("x-ratelimit-remaining") == "0"
    )


def failed(read: dict) -> bool:
    return read.get("outcome") in ("error", "http-error")


def summary(reads: list[dict]) -> dict:
    """Counts and the first rate-limit/refusal, for a verdict line; not evidence itself."""
    bad = [r for r in reads if failed(r)]
    limited = [r for r in bad if rate_limited(r)]
    return {
        "requests": len(reads),
        "read": sum(r.get("outcome") == "read" for r in reads),
        "redirects": sum(r.get("outcome") == "redirect" for r in reads),
        "failed": len(bad),
        "rate_limited": len(limited),
        "first_failure": (
            None
            if not bad
            else {
                "url": bad[0].get("url"),
                "status": bad[0].get("status"),
                "error": bad[0].get("error"),
                "rate_limited": rate_limited(bad[0]),
            }
        ),
    }


def row_problems(read: object) -> list[str]:
    """Why one row is not evidence this module writes. Values are not echoed."""
    if not isinstance(read, dict):
        return ["a host-read row is not an object"]
    need = ("transport", "method", "url", "at", "outcome")
    why = [f"a host-read row has no `{k}`" for k in need if k not in read]
    if why:
        return why
    outcomes = ("read", "redirect", "http-error", "error")
    methods = {"https": "GET", "git": "ls-remote"}
    if read["method"] != methods.get(read["transport"]) or read["outcome"] not in outcomes:
        why.append("a host-read row has a method or outcome this module does not write")
    text = str(read)
    if "Authorization" in text or "Bearer " in text:
        why.append("a host-read row carries a credential")
    for key in ("url", "location", "redirected_from"):
        if not read.get(key):
            continue
        parsed = urllib.parse.urlsplit(str(read[key]))
        if parsed.username or parsed.password:
            why.append("a host-read row carries a credential")
        keys = {k.lower() for k, _ in urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)}
        if keys & SECRET_QUERY or keys - QUERY_OK.get(parsed.netloc.lower(), set()):
            why.append("a host-read row carries a signed or unapproved query")
    if read.get("bytes") is not None and not isinstance(read.get("body_sha256"), str):
        why.append("a host-read row with bytes has no body hash")
    return why


def reads_problems(reads: object) -> list[str]:
    if not isinstance(reads, list):
        return ["`host_reads` is not a list"]
    return [f"host read {i}: {w}" for i, r in enumerate(reads, 1) for w in row_problems(r)]

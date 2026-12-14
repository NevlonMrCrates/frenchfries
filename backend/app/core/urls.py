"""URL checks for student-supplied links.

Rejects non-http schemes, localhost, and hosts that are not public IPs.
Canonicalisation of tracking parameters is not implemented.
"""

from __future__ import annotations

import ipaddress
from urllib.parse import urlparse
from urllib.parse import parse_qsl, urlencode, urlunparse

_LOCAL_NAMES = frozenset({"localhost", "localhost.localdomain"})


class UrlRejected(ValueError):
    """A student-supplied URL failed the public http(s) check."""


def looks_like_url(value: str) -> bool:
    """True when a target entry is a URL rather than a company name."""
    text = value.strip()
    lowered = text.lower()
    if "://" in text or lowered.startswith("www."):
        return True
    if " " in text or "/" not in text:
        return False
    host = text.split("/", 1)[0]
    return "." in host


def assert_public_http_url(value: str) -> str:
    """Return the URL when it is http(s) with a public host."""
    text = value.strip()
    if "://" not in text:
        raise UrlRejected("URL scheme must be http or https")
    parsed = urlparse(text)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise UrlRejected("URL scheme must be http or https")
    host = parsed.hostname
    if not host:
        raise UrlRejected("URL must include a host")
    _reject_host(host)
    return text


def canonicalise_url(value: str) -> str:
    """Remove fragments and common tracking parameters."""
    url = assert_public_http_url(value)
    parsed = urlparse(url)
    tracking = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
                "gclid", "fbclid", "mc_cid", "mc_eid"}
    query = urlencode([(key, val) for key, val in parse_qsl(parsed.query, keep_blank_values=True)
                       if key.lower() not in tracking])
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), parsed.path or "/",
                       parsed.params, query, ""))


def check_company_or_url(value: str) -> str:
    """Accept a company name, or a public http(s) URL."""
    text = value.strip()
    if text == "":
        raise UrlRejected("target company is empty")
    if looks_like_url(text):
        return assert_public_http_url(text)
    return text


def check_domain(value: str) -> str:
    """Accept a bare domain. Rejects URLs, paths, and blanks."""
    text = value.strip().lower().rstrip(".")
    if text == "" or "://" in text or "/" in text or " " in text:
        raise UrlRejected("expected a domain")
    return text


def _reject_host(host: str) -> None:
    name = host.lower().rstrip(".")
    if name in _LOCAL_NAMES or name.endswith(".localhost"):
        raise UrlRejected("localhost URLs are not allowed")
    if name.startswith("0x"):
        raise UrlRejected("private and non-public IP URLs are not allowed")
    try:
        ip = ipaddress.ip_address(name)
    except ValueError:
        parts = name.split(".")
        if len(parts) > 1 and all(part.isdigit() for part in parts):
            raise UrlRejected("private and non-public IP URLs are not allowed") from None
        if name.isdigit():
            raise UrlRejected("private and non-public IP URLs are not allowed")
        return
    if not ip.is_global:
        raise UrlRejected("private and non-public IP URLs are not allowed")

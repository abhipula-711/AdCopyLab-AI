"""Input validation: user form data and URLs (with SSRF guard)."""
from __future__ import annotations

import ipaddress
import re
import socket
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator

from config.settings import LANGUAGES, PLATFORMS

_CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def sanitize(text: str, max_len: int = 2000) -> str:
    return _CTRL.sub(" ", text or "").strip()[:max_len]


class AdInput(BaseModel):
    product_name: str = Field(min_length=2, max_length=120)
    brand_name: str = Field(min_length=2, max_length=80)
    industry: str = Field(min_length=2, max_length=80)
    product_description: str = Field(min_length=10, max_length=1500)
    original_ad: str = Field(min_length=10, max_length=1500)
    target_audience: str = Field(min_length=3, max_length=200)
    platform: str
    objective: str = Field(min_length=2, max_length=80)
    tone: str = Field(min_length=2, max_length=40)
    language: str = "English"
    cta_preference: str = "Let AI choose"
    num_variants: int = Field(default=3, ge=3, le=5)

    @field_validator("platform")
    @classmethod
    def _platform(cls, v: str) -> str:
        if v not in PLATFORMS:
            raise ValueError(f"platform must be one of {PLATFORMS}")
        return v

    @field_validator("language")
    @classmethod
    def _lang(cls, v: str) -> str:
        if v not in LANGUAGES:
            raise ValueError(f"language must be one of {LANGUAGES}")
        return v

    @field_validator("*", mode="before")
    @classmethod
    def _strip(cls, v):
        return sanitize(v) if isinstance(v, str) else v


def validate_url(url: str, resolve_dns: bool = True) -> str:
    """Accept only public http(s) URLs. Blocks localhost/private/link-local targets (SSRF)."""
    url = (url or "").strip()
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ValueError(f"Not a valid http(s) URL: {url!r}")
    host = p.hostname.lower()
    if host in {"localhost"} or host.endswith((".local", ".internal")):
        raise ValueError(f"Local addresses are not allowed: {host}")
    candidates = []
    try:
        candidates = [ipaddress.ip_address(host)]
    except ValueError:
        if resolve_dns:
            try:
                candidates = [ipaddress.ip_address(i[4][0]) for i in socket.getaddrinfo(host, None)]
            except socket.gaierror:
                raise ValueError(f"Could not resolve host: {host}")
    for ip in candidates:
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError(f"Non-public address blocked: {host}")
    return url


def parse_url_list(raw: str, max_urls: int = 8) -> tuple[list[str], list[str]]:
    """Split textarea into (valid_urls, error_messages). De-duplicates, caps count."""
    good, errors, seen = [], [], set()
    for line in re.split(r"[\s,]+", raw or ""):
        if not line:
            continue
        try:
            u = validate_url(line)
        except ValueError as e:
            errors.append(str(e))
            continue
        if u not in seen:
            seen.add(u)
            good.append(u)
    if len(good) > max_urls:
        errors.append(f"Only the first {max_urls} URLs will be used (credit/time protection).")
        good = good[:max_urls]
    return good, errors

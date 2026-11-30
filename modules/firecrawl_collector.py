"""Competitor messaging collection via Firecrawl (official SDK: firecrawl-py v2 API).

Collects only what Firecrawl returns for public pages. If a site refuses access we record
the failure and move on - we never retry with workarounds or try to bypass restrictions.
Scraped text is UNTRUSTED data (it may contain prompt-injection); it is later wrapped as data.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from urllib.parse import urlparse

import pandas as pd

from config.settings import settings
from modules.data_processor import clean_text, process_competitor
from utils.helpers import get_logger
from utils.validators import validate_url

log = get_logger("firecrawl_collector")

try:  # typed errors exist in current firecrawl-py; degrade gracefully if they move
    from firecrawl.v2.utils.error_handler import (PaymentRequiredError, RateLimitError, UnauthorizedError,
                                                  WebsiteNotSupportedError)
except Exception:  # noqa: BLE001
    PaymentRequiredError = RateLimitError = UnauthorizedError = WebsiteNotSupportedError = None  # type: ignore

_RATE_ERR = (RateLimitError,) if RateLimitError else ()
_FATAL_ERR = tuple(e for e in (PaymentRequiredError, UnauthorizedError) if e)
_BLOCKED_ERR = (WebsiteNotSupportedError,) if WebsiteNotSupportedError else ()

COLUMNS = ["brand", "category", "source_url", "element_type", "text", "collected_at"]
CTA_RE = re.compile(r"^(shop now|buy now|get started|sign up|start free trial|try (it )?free|try for free|learn more|"
                    r"book a demo|request a demo|get a demo|subscribe|download|add to cart|contact sales|join now|"
                    r"get offer|order now|start now|see plans|get the app)\b", re.I)
PROMO_RE = re.compile(r"(\d+\s?%|\bfree\b|\bsave\b|\boff\b|guarantee|\btrial\b|limited|shipping|no credit card|money-back)", re.I)
MAX_PER_TYPE = 6


@dataclass
class CollectResult:
    data: pd.DataFrame
    failures: list[dict] = field(default_factory=list)


def _md_plain(s: str) -> str:
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", s)
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    return clean_text(re.sub(r"[*_`#>|]", " ", s))


def brand_from_url(url: str) -> str:
    host = (urlparse(url).hostname or "").lower().removeprefix("www.")
    parts = host.split(".")
    label = parts[-2] if len(parts) >= 2 else host
    return label.replace("-", " ").title()


def extract_messages(markdown: str, meta_description: str = "") -> list[tuple[str, str]]:
    """Pure function: markdown -> [(element_type, text)]. Heuristic, deterministic, testable."""
    out: list[tuple[str, str]] = []
    if meta_description:
        out.append(("description", clean_text(meta_description)[:300]))
    heads = [_md_plain(m) for m in re.findall(r"^#{1,3}\s+(.+)$", markdown, flags=re.M)]
    out += [("headline", h) for h in heads if 8 <= len(h) <= 140][:MAX_PER_TYPE]
    ctas = [_md_plain(t) for t in re.findall(r"\[([^\]\n]{2,40})\]\([^)]*\)", markdown)]
    out += [("cta", c) for c in ctas if CTA_RE.search(c)][:MAX_PER_TYPE]
    promos = []
    for line in markdown.splitlines():
        if re.match(r"^\s*(#|\[|!\[)", line):
            continue
        for sent in re.split(r"(?<=[.!?])\s+", _md_plain(line)):
            if 15 <= len(sent) <= 200 and PROMO_RE.search(sent):
                promos.append(sent)
    out += [("promo", p) for p in promos][:MAX_PER_TYPE]
    return out


class FirecrawlCollector:
    def __init__(self, api_key: str | None = None, client=None, delay_s: float = 1.0,
                 timeout_ms: int = 30_000, max_retries: int = 2):
        self.delay_s, self.timeout_ms, self.max_retries = delay_s, timeout_ms, max_retries
        if client is not None:
            self.client = client
        else:
            key = api_key or settings.firecrawl_api_key
            if not key:
                raise RuntimeError("FIRECRAWL_API_KEY is not set. Add it to .env.")
            from firecrawl import Firecrawl
            self.client = Firecrawl(api_key=key)

    def _scrape(self, url: str):
        for attempt in range(self.max_retries + 1):
            try:
                return self.client.scrape(url, formats=["markdown"], only_main_content=True, timeout=self.timeout_ms)
            except _RATE_ERR as e:  # noqa: PERF203
                if attempt == self.max_retries:
                    raise
                wait = 2 ** (attempt + 1)
                log.warning("Firecrawl rate-limited; retrying in %ss (%s)", wait, type(e).__name__)
                time.sleep(wait)

    def collect(self, urls: list[str], category: str = "Uncategorised") -> CollectResult:
        rows, failures = [], []
        for i, url in enumerate(urls):
            try:
                validate_url(url)
                doc = self._scrape(url)
                md = getattr(doc, "markdown", "") or ""
                meta = getattr(doc, "metadata", None)
                desc = (getattr(meta, "description", None) or (meta.get("description") if isinstance(meta, dict) else "")) or ""
                title = getattr(meta, "title", None) or (meta.get("title") if isinstance(meta, dict) else "") or ""
                items = extract_messages(md, desc)
                if title:
                    items.insert(0, ("page_title", clean_text(title)))
                if not items:
                    failures.append({"url": url, "reason": "No extractable marketing text found on this page."})
                    continue
                now = datetime.now(timezone.utc).isoformat(timespec="seconds")
                rows += [dict(brand=brand_from_url(url), category=category, source_url=url,
                              element_type=t, text=x, collected_at=now) for t, x in items]
                log.info("Collected %d items from %s", len(items), url)
            except _FATAL_ERR as e:
                failures.append({"url": url, "reason": f"Firecrawl account issue ({type(e).__name__}). Check key/credits."})
                log.error("Stopping collection: %s", type(e).__name__)
                break
            except _BLOCKED_ERR as e:
                failures.append({"url": url, "reason": "Site is not supported/accessible via Firecrawl. Skipped (no workaround attempted)."})
                log.warning("Not supported: %s", e.__class__.__name__)
            except Exception as e:  # noqa: BLE001
                failures.append({"url": url, "reason": f"{type(e).__name__}: {str(e)[:160]}"})
                log.warning("Scrape failed for %s: %s", url, type(e).__name__)
            if i < len(urls) - 1:
                time.sleep(self.delay_s)
        df = process_competitor(pd.DataFrame(rows, columns=COLUMNS))
        return CollectResult(df, failures)


def merge_and_save(new: pd.DataFrame, path) -> pd.DataFrame:
    """Append to the stored competitor CSV, de-duplicating across runs."""
    try:
        old = pd.read_csv(path)
    except (FileNotFoundError, pd.errors.EmptyDataError):
        old = pd.DataFrame(columns=COLUMNS)
    merged = process_competitor(pd.concat([old, new], ignore_index=True))
    merged.to_csv(path, index=False)
    return merged


def load_competitor(path) -> pd.DataFrame:
    try:
        return pd.read_csv(path)
    except (FileNotFoundError, pd.errors.EmptyDataError):
        return pd.DataFrame(columns=COLUMNS)


def competitor_insight_lines(df: pd.DataFrame, max_items: int = 12) -> list[str]:
    """Format collected competitor messaging for the LLM, always with its source URL."""
    if df.empty:
        return []
    keep = df[df["element_type"].isin(["headline", "promo", "cta", "description"])]
    return [f"[{r.element_type}] {r.brand}: \"{r.text[:160]}\" (source: {r.source_url})"
            for r in keep.head(max_items).itertuples()]

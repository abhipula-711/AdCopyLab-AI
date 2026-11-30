"""Phase 1 environment check.   Run:  python scripts/check_env.py [--live]

Default run is offline (no API calls, no credits used).
--live makes ONE tiny Gemini call and scrapes example.com once (1 Firecrawl credit).
"""
from __future__ import annotations

import importlib
import sys
from importlib import metadata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config.settings import settings  # noqa: E402
from utils.helpers import get_logger  # noqa: E402

log = get_logger("check_env")
OK, BAD = "PASS", "FAIL"
results: list[tuple[str, bool, str]] = []


def record(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))
    print(f"[{OK if ok else BAD}] {name}" + (f"  - {detail}" if detail else ""))


def main(live: bool) -> int:
    v = sys.version_info
    record("Python 3.10-3.13", (3, 10) <= (v.major, v.minor) <= (3, 13), f"{v.major}.{v.minor}.{v.micro}")

    for mod, dist in [
        ("streamlit", "streamlit"), ("pandas", "pandas"), ("plotly", "plotly"),
        ("pydantic", "pydantic"), ("dotenv", "python-dotenv"), ("requests", "requests"),
        ("firecrawl", "firecrawl-py"), ("google.genai", "google-genai"),
        ("numpy", "numpy"), ("memento", "memento-memory"),
        ("sentence_transformers", "sentence-transformers"),
    ]:
        try:
            importlib.import_module(mod)
            record(f"import {mod}", True, metadata.version(dist))
        except Exception as e:  # noqa: BLE001
            record(f"import {mod}", False, f"{type(e).__name__}: {e}")

    record("GEMINI_API_KEY set", settings.has_gemini)
    record("FIRECRAWL_API_KEY set", settings.has_firecrawl)
    record("GEMINI_MODEL", True, settings.gemini_model)

    if live and settings.has_gemini:
        try:
            from google import genai
            client = genai.Client(api_key=settings.gemini_api_key)
            r = client.models.generate_content(model=settings.gemini_model, contents="Reply with the single word: ready")
            record("Gemini live call", bool(r.text), (r.text or "").strip()[:40])
        except Exception as e:  # noqa: BLE001
            record("Gemini live call", False, f"{type(e).__name__}: {str(e)[:120]}")

    if live and settings.has_firecrawl:
        try:
            from firecrawl import Firecrawl
            doc = Firecrawl(api_key=settings.firecrawl_api_key).scrape("https://example.com", formats=["markdown"])
            md = getattr(doc, "markdown", None) or ""
            record("Firecrawl live scrape", len(md) > 0, f"{len(md)} chars of markdown")
        except Exception as e:  # noqa: BLE001
            record("Firecrawl live scrape", False, f"{type(e).__name__}: {str(e)[:120]}")

    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main("--live" in sys.argv))

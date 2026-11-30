"""LIVE integration tests - need real keys/network. Skipped automatically when keys are absent.
Run:  python -m pytest tests/test_live.py -v -s     (uses a few Gemini calls and 1 Firecrawl credit)
"""
import os
import tempfile
from pathlib import Path

import pytest

from config.settings import settings
from tests.test_services import INP
from modules import ad_generator, evaluator

RUN_LIVE_TESTS = os.getenv("RUN_LIVE_TESTS", "").strip().lower() in {"1", "true", "yes"}
needs_gemini = pytest.mark.skipif(
    not RUN_LIVE_TESTS or not settings.has_gemini,
    reason="set RUN_LIVE_TESTS=1 and GEMINI_API_KEY to run live Gemini tests",
)
needs_fc = pytest.mark.skipif(
    not RUN_LIVE_TESTS or not settings.has_firecrawl,
    reason="set RUN_LIVE_TESTS=1 and FIRECRAWL_API_KEY to run live Firecrawl tests",
)


@needs_fc
def test_live_firecrawl_scrape():
    from modules.firecrawl_collector import FirecrawlCollector
    res = FirecrawlCollector().collect(["https://example.com"])
    print(res.data.to_string(), res.failures)
    assert res.failures == [] or res.data.empty is False


@needs_gemini
def test_live_gemini_generation_and_evaluation():
    from modules.gemini_engine import GeminiEngine
    eng = GeminiEngine()
    diag, variants = ad_generator.generate_variants(eng, INP, {"historical": [], "competitor": [], "memory": []})
    assert len(variants) >= 3 and all(v["headline"] and v["call_to_action"] for v in variants)
    orig, scored = evaluator.evaluate(eng, INP, variants)
    assert all(0 <= s["overall"] <= 100 for s in scored)
    print(diag, [v["headline"] for v in variants], orig["overall"], [s["overall"] for s in scored])


@needs_gemini
def test_live_memento_ingest_and_recall():
    from modules.memento_memory import CampaignMemory
    m = CampaignMemory(Path(tempfile.mkdtemp()) / "t.db", use_memento=True)
    m.retry_memento()
    st = m.status()
    assert st["memento_ready"], f"Memento failed to start: {st['memento_error']}"
    m.add_observation("Benefit-led headlines beat discount headlines on Instagram for PulseNorth fitness trackers.",
                      "ACTUAL_RESULT", "PulseNorth", "Instagram")
    r = m.recall("Which headline style works for PulseNorth on Instagram?", brand="PulseNorth", platform="Instagram")
    print(r)
    assert r["backend"] == "sqlite+memento"

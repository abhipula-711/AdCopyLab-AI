# Testing Report

## Offline suite — `python -m pytest -q` → 40 passed
Live integration tests are skipped unless `RUN_LIVE_TESTS=1` is set, even when API keys are present. This keeps the default suite offline and prevents accidental API calls or credit use.
| Area | What is verified |
|---|---|
| Pandas processing | CTR/CVR formulas (incl. zero-division), invalid funnel rows rejected, dedupe, per-platform High/Low classification, ≥200 synthetic rows |
| Analysis | Planted pattern (benefit > feature-led headlines) recovered; insight pack states data provenance |
| Style detection | Round-trip accuracy ≥ 95% on generated headlines |
| Firecrawl collector | Heading/CTA/promo extraction; per-URL failure isolation; dedupe across repeats; blocked sites skipped with **no retry/workaround** |
| Gemini engine | Retry on 429/503 then success; clear rate-limit error after max retries; auth errors not retried |
| Generator | Prompt contains all 7 required context inputs; untrusted-data guards; platform length warnings |
| Evaluator | Scores clamped to 0–100; overall computed in code; disclaimer present |
| Memory | Round-trip; AI vs ACTUAL provenance; Memento ingest tagged with SOURCE_TYPE; honest SQLite-only degradation; search; decisions |
| Validation | Input model; URL SSRF guard (localhost, 10.x, 127.x, 169.254.x, non-http) |
| UI (headless) | All 7 pages render; full generation pipeline end-to-end; validation errors; filters |

**Limit of this suite:** Gemini, Firecrawl and Memento are *faked* here, shaped from the real SDK signatures.
They prove our logic, not the vendors' live behaviour.

## Live suite — run on your machine
`RUN_LIVE_TESTS=1 python -m pytest tests/test_live.py -v -s` → real Firecrawl scrape, real Gemini generation + evaluation, real Memento ingest/recall. This uses API credits and requires working network access and keys.
**Record the results here before submission:** ☐ Firecrawl ☐ Gemini ☐ Memento

## Sample cases
| Input | Expected |
|---|---|
| Original: "Buy the PulseBand 3 tracker today. It is good." / Instagram / Friendly | 3 variants, each with headline, text, description, CTA, strategy, reason, insights lists; Instagram length warnings if > guideline |
| Empty form submit | Field-level validation errors, no API call |
| Missing `GEMINI_API_KEY` | Banner shown, Generate disabled, app still usable |
| Gemini 429 | Retries with backoff; then message "rate-limited… wait a minute" |
| Log real result clicks > impressions | Rejected with message |
| Memento fails to start | Settings shows "unavailable — SQLite-only"; recall reports `sqlite-only` |

## What we do NOT claim
No real CTR/conversion improvement is claimed. Variants are untested hypotheses until A/B tested.

"""Prove what Memento ACTUALLY does before we build on it.
Run:  python scripts/inspect_memento.py

Uses a throwaway DB in a temp folder, so your real memory is untouched.
Needs GEMINI_API_KEY (Memento uses an LLM to extract entities on ingest).
"""
from __future__ import annotations

import inspect
import sys
import tempfile
from importlib import metadata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config.settings import apply_memento_env, settings  # noqa: E402

tmp = Path(tempfile.mkdtemp()) / "probe.db"
object.__setattr__(settings, "memento_db_path", tmp)  # frozen dataclass: override for the probe
apply_memento_env(settings)

from memento import MemoryStore  # noqa: E402  (import AFTER env is set)

print("memento-memory version:", metadata.version("memento-memory"))
print("\nPublic MemoryStore API:")
for name, fn in inspect.getmembers(MemoryStore, inspect.isfunction):
    if not name.startswith("_"):
        print(f"  {name}{inspect.signature(fn)}")

if not settings.has_gemini:
    sys.exit("\nSet GEMINI_API_KEY in .env to run the live ingest/recall probe.")

store = MemoryStore()
text = ("Experiment EXP-001 (ACTUAL RESULT): Brand NovaFit ran an Instagram ad for the FitBand tracker. "
        "Headline 'Track smarter, not harder' got CTR 2.4%. Headline 'Buy now' got CTR 0.8%. "
        "Decision: keep benefit-led headlines.")
res = store.ingest(text, source_type="campaign_result", conversation_id="probe-001")
print("\ningest ->", res)

ctx = store.recall("What headline style worked for FitBand on Instagram?")
print("\nrecall().text ->\n", ctx.text)
print("\nrecall().facts ->", len(ctx.facts), "facts")
for f in ctx.facts[:5]:
    print("  -", f.natural_language())
print("\nhealth ->", store.health())
store.close()
print("\nPROBE COMPLETE. Paste this whole output back to me.")

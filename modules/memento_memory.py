"""Historical campaign memory.

Two layers, both real:
  * SQLite  - authoritative structured store (experiments, variants, observations, real results).
  * Memento - semantic knowledge-graph recall (PyPI `memento-memory`: MemoryStore.ingest / .recall).

Every memory item carries a source_type so ACTUAL results are never confused with AI output:
  ACTUAL_RESULT | AI_PREDICTION | SYNTHETIC_SAMPLE | DECISION | USER_NOTE
If Memento fails to load, status() says so and recall() reports backend='sqlite-only'.
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from utils.helpers import get_logger

log = get_logger("memory")
SOURCE_TYPES = ("ACTUAL_RESULT", "AI_PREDICTION", "SYNTHETIC_SAMPLE", "DECISION", "USER_NOTE")

SCHEMA = """
CREATE TABLE IF NOT EXISTS experiments(
  id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, brand TEXT, product TEXT, industry TEXT,
  platform TEXT, audience TEXT, objective TEXT, tone TEXT, language TEXT, original_ad TEXT,
  inputs_json TEXT, diagnosis TEXT, original_scores_json TEXT, competitor_sources_json TEXT,
  historical_scope TEXT, decision TEXT DEFAULT '', notes TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS variants(
  id INTEGER PRIMARY KEY AUTOINCREMENT, experiment_id INTEGER REFERENCES experiments(id) ON DELETE CASCADE,
  idx INTEGER, variant_json TEXT, scores_json TEXT, overall_score REAL, source_type TEXT DEFAULT 'AI_PREDICTION');
CREATE TABLE IF NOT EXISTS observations(
  id INTEGER PRIMARY KEY AUTOINCREMENT, experiment_id INTEGER, created_at TEXT, brand TEXT, platform TEXT,
  text TEXT, source_type TEXT);
CREATE TABLE IF NOT EXISTS actual_results(
  id INTEGER PRIMARY KEY AUTOINCREMENT, experiment_id INTEGER, variant_idx INTEGER, impressions INTEGER,
  clicks INTEGER, conversions INTEGER, ctr REAL, conversion_rate REAL, note TEXT, created_at TEXT);
"""
_tok = lambda s: set(re.findall(r"[a-z0-9]{3,}", (s or "").lower()))  # noqa: E731
_now = lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")  # noqa: E731


class CampaignMemory:
    def __init__(self, db_path, use_memento: bool = True, memento_store=None):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.use_memento = use_memento
        self._store, self._memento_error, self._memento_tried = memento_store, None, memento_store is not None
        self._lock = threading.Lock()
        with self._conn() as c:
            c.executescript(SCHEMA)

    # ---- plumbing -------------------------------------------------------------------
    def _conn(self):
        c = sqlite3.connect(self.db_path)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        return _Tx(c)

    def _memento(self):
        """Lazy, guarded Memento init. Never raises; records the reason on failure."""
        if not self.use_memento:
            return None
        if self._store is None and not self._memento_tried:
            self._memento_tried = True
            try:
                from config.settings import apply_memento_env, settings
                apply_memento_env(settings)
                from memento import MemoryStore  # import AFTER env is applied
                self._store = MemoryStore()
                log.info("Memento initialised")
            except Exception as e:  # noqa: BLE001
                self._memento_error = f"{type(e).__name__}: {str(e)[:200]}"
                log.error("Memento unavailable: %s", self._memento_error)
        return self._store

    def retry_memento(self):
        self._store, self._memento_tried, self._memento_error = None, False, None
        return self._memento()

    def status(self) -> dict:
        # Status must be cheap and side-effect free. Initialising Memento can load
        # embedding models or make network calls, which should never block a page render.
        st = self._store if self.use_memento else None
        health = None
        if st is not None:
            try:
                h = st.health()
                health = {"nodes": h.node_count, "edges": h.edge_count}
            except Exception as e:  # noqa: BLE001
                health = {"error": str(e)[:100]}
        return {"sqlite": True, "memento_enabled": self.use_memento, "memento_ready": st is not None,
                "memento_error": self._memento_error, "memento_health": health,
                "memento_tried": self._memento_tried}

    def _ingest(self, text: str, source_type: str, brand: str, platform: str, conv: str):
        """Mirror one item into Memento. Tag text so provenance survives entity extraction."""
        st = self._memento()
        if st is None:
            return False
        try:
            st.ingest(f"[SOURCE_TYPE: {source_type}] [BRAND: {brand}] [PLATFORM: {platform}] {text}",
                      conversation_id=conv, source_type=source_type.lower())
            return True
        except Exception as e:  # noqa: BLE001
            self._memento_error = f"ingest failed: {type(e).__name__}: {str(e)[:160]}"
            log.error(self._memento_error)
            return False

    # ---- writes ---------------------------------------------------------------------
    def add_observation(self, text: str, source_type: str, brand: str = "", platform: str = "",
                        experiment_id: int | None = None, mirror: bool = True) -> int:
        if source_type not in SOURCE_TYPES:
            raise ValueError(f"source_type must be one of {SOURCE_TYPES}")
        with self._conn() as c:
            cur = c.execute("INSERT INTO observations(experiment_id,created_at,brand,platform,text,source_type) VALUES(?,?,?,?,?,?)",
                            (experiment_id, _now(), brand, platform, text, source_type))
            oid = cur.lastrowid
        if mirror:
            self._ingest(text, source_type, brand, platform, f"exp-{experiment_id or 'general'}")
        return oid

    def save_experiment(self, inputs: dict, diagnosis: str, variants: list[dict], original_scores: dict | None,
                        variant_scores: list[dict | None], competitor_sources: list[str], historical_scope: str) -> int:
        with self._conn() as c:
            cur = c.execute(
                "INSERT INTO experiments(created_at,brand,product,industry,platform,audience,objective,tone,language,original_ad,"
                "inputs_json,diagnosis,original_scores_json,competitor_sources_json,historical_scope) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (_now(), inputs["brand_name"], inputs["product_name"], inputs["industry"], inputs["platform"],
                 inputs["target_audience"], inputs["objective"], inputs["tone"], inputs["language"], inputs["original_ad"],
                 json.dumps(inputs), diagnosis, json.dumps(original_scores), json.dumps(competitor_sources), historical_scope))
            eid = cur.lastrowid
            for i, v in enumerate(variants):
                sc = variant_scores[i] if i < len(variant_scores) else None
                c.execute("INSERT INTO variants(experiment_id,idx,variant_json,scores_json,overall_score,source_type) VALUES(?,?,?,?,?,?)",
                          (eid, i, json.dumps(v), json.dumps(sc), (sc or {}).get("overall"), "AI_PREDICTION"))
        strategies = "; ".join(f"V{i + 1}: {v.get('messaging_strategy', '')[:80]}" for i, v in enumerate(variants))
        summary = (f"Experiment #{eid} on {inputs['platform']} for {inputs['brand_name']} {inputs['product_name']} "
                   f"(audience: {inputs['target_audience']}). AI generated {len(variants)} variants - NOT measured results. "
                   f"Strategies tried: {strategies}. Original ad: \"{inputs['original_ad'][:160]}\".")
        self.add_observation(summary, "AI_PREDICTION", inputs["brand_name"], inputs["platform"], eid)
        return eid

    def update_decision(self, experiment_id: int, decision: str, notes: str = ""):
        with self._conn() as c:
            c.execute("UPDATE experiments SET decision=?, notes=? WHERE id=?", (decision, notes, experiment_id))
            row = c.execute("SELECT brand, platform FROM experiments WHERE id=?", (experiment_id,)).fetchone()
        if row:
            self.add_observation(f"Decision for experiment #{experiment_id}: {decision}. {notes}".strip(), "DECISION",
                                 row["brand"], row["platform"], experiment_id)

    def add_actual_result(self, experiment_id: int, variant_idx: int, impressions: int, clicks: int,
                          conversions: int, note: str = "") -> dict:
        if not (0 <= conversions <= clicks <= impressions) or impressions <= 0:
            raise ValueError("Need 0 <= conversions <= clicks <= impressions and impressions > 0.")
        ctr, cvr = round(clicks / impressions * 100, 4), round(conversions / clicks * 100, 4) if clicks else 0.0
        with self._conn() as c:
            c.execute("INSERT INTO actual_results(experiment_id,variant_idx,impressions,clicks,conversions,ctr,conversion_rate,note,created_at)"
                      " VALUES(?,?,?,?,?,?,?,?,?)", (experiment_id, variant_idx, impressions, clicks, conversions, ctr, cvr, note, _now()))
            row = c.execute("SELECT brand, platform FROM experiments WHERE id=?", (experiment_id,)).fetchone()
        label = "original ad" if variant_idx < 0 else f"variant {variant_idx + 1}"
        self.add_observation(f"REAL measured result, experiment #{experiment_id} {label}: {impressions} impressions, {clicks} clicks, "
                             f"{conversions} conversions (CTR {ctr}%, CVR {cvr}%). {note}", "ACTUAL_RESULT",
                             row["brand"] if row else "", row["platform"] if row else "", experiment_id)
        return {"ctr": ctr, "conversion_rate": cvr}

    # ---- reads ----------------------------------------------------------------------
    def counts(self) -> dict:
        with self._conn() as c:
            q = lambda t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]  # noqa: E731
            return {"experiments": q("experiments"), "variants": q("variants"), "results": q("actual_results")}

    def list_experiments(self, search: str = "", limit: int = 200) -> pd.DataFrame:
        sql = ("SELECT e.id, e.created_at, e.brand, e.product, e.platform, e.audience, e.original_ad, e.decision, "
               "(SELECT COUNT(*) FROM variants v WHERE v.experiment_id=e.id) AS variants FROM experiments e")
        args: list = []
        if search.strip():
            like = f"%{search.strip()}%"
            sql += (" WHERE e.brand LIKE ? OR e.product LIKE ? OR e.platform LIKE ? OR e.original_ad LIKE ? OR e.decision LIKE ?"
                    " OR e.notes LIKE ? OR e.id IN (SELECT experiment_id FROM variants WHERE variant_json LIKE ?)")
            args = [like] * 7
        with self._conn() as c:
            return pd.read_sql_query(sql + " ORDER BY e.id DESC LIMIT ?", c, params=[*args, limit])

    def get_experiment(self, eid: int) -> dict | None:
        with self._conn() as c:
            e = c.execute("SELECT * FROM experiments WHERE id=?", (eid,)).fetchone()
            if not e:
                return None
            vs = c.execute("SELECT * FROM variants WHERE experiment_id=? ORDER BY idx", (eid,)).fetchall()
            rs = c.execute("SELECT * FROM actual_results WHERE experiment_id=? ORDER BY id", (eid,)).fetchall()
            os_ = c.execute("SELECT * FROM observations WHERE experiment_id=? ORDER BY id", (eid,)).fetchall()
        d = dict(e)
        d["inputs"] = json.loads(d.pop("inputs_json") or "{}")
        d["original_scores"] = json.loads(d.pop("original_scores_json") or "null")
        d["competitor_sources"] = json.loads(d.pop("competitor_sources_json") or "[]")
        d["variants"] = [dict(variant=json.loads(v["variant_json"]), scores=json.loads(v["scores_json"] or "null"),
                              source_type=v["source_type"], idx=v["idx"]) for v in vs]
        d["actual_results"], d["observations"] = [dict(r) for r in rs], [dict(o) for o in os_]
        return d

    def recall(self, query: str, brand: str = "", platform: str = "", k: int = 6) -> dict:
        """SQLite keyword/metadata ranking + Memento semantic recall (if available)."""
        with self._conn() as c:
            rows = c.execute("SELECT * FROM observations ORDER BY id DESC LIMIT 500").fetchall()
        q = _tok(query)
        scored = []
        for r in rows:
            s = len(q & _tok(r["text"])) + (2 if brand and r["brand"].lower() == brand.lower() else 0) \
                + (1.5 if platform and r["platform"] == platform else 0) + (1 if r["source_type"] in ("ACTUAL_RESULT", "DECISION") else 0)
            if s > 1.5:
                scored.append((s, r))
        items = [dict(source_type=r["source_type"], text=r["text"], origin="sqlite", experiment_id=r["experiment_id"])
                 for _, r in sorted(scored, key=lambda x: -x[0])[:k]]
        memento_text, backend = None, "sqlite-only"
        st = self._memento()
        if st is not None:
            try:
                ctx = st.recall(query)
                memento_text = (ctx.text or "").strip() or None
                backend = "sqlite+memento"
            except Exception as e:  # noqa: BLE001
                self._memento_error = f"recall failed: {type(e).__name__}: {str(e)[:160]}"
                log.error(self._memento_error)
        return {"items": items, "memento_text": memento_text, "backend": backend}


class _Tx:
    """sqlite3 connection as a context manager that commits AND closes."""
    def __init__(self, conn): self.conn = conn
    def __enter__(self): return self.conn
    def __exit__(self, exc_type, *_):
        (self.conn.rollback if exc_type else self.conn.commit)()
        self.conn.close()

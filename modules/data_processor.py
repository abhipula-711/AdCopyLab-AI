"""Pandas processing: cleaning, metric computation, performance classification."""
from __future__ import annotations

import re
import unicodedata

import pandas as pd

from utils.helpers import get_logger

log = get_logger("data_processor")

HISTORICAL_COLUMNS = [
    "ad_id", "brand", "product", "category", "platform", "target_audience", "headline",
    "original_ad", "cta", "impressions", "clicks", "conversions", "ctr", "conversion_rate",
    "performance_category", "campaign_date", "is_synthetic", "data_source",
]
REQUIRED_INPUT_COLUMNS = ["ad_id", "brand", "product", "platform", "target_audience", "headline",
                          "original_ad", "cta", "impressions", "clicks", "conversions"]

STYLE_RULES = [  # order matters: first match wins
    ("question", re.compile(r"\?\s*$")),
    ("discount", re.compile(r"%|\boff\b|\bsave\b|\bdeal\b|free shipping", re.I)),
    ("urgency", re.compile(r"last chance|ends (tonight|soon)|hurry|today only|limited|\bnow\b|before it", re.I)),
    ("social_proof", re.compile(r"\bjoin\b|trusted by|rated|loved by|customers|reviews", re.I)),
    ("benefit", re.compile(r"\b(get|finally|without|effortless|easier|better|smarter|more|feel|enjoy)\b", re.I)),
]


def clean_text(value: object) -> str:
    """Normalise unicode, strip control chars/HTML tags, collapse whitespace."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    text = unicodedata.normalize("NFKC", str(value))
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def detect_headline_style(headline: str) -> str:
    """Infer messaging style from the text itself (no hidden labels)."""
    h = clean_text(headline)
    for name, pattern in STYLE_RULES:
        if pattern.search(h):
            return name
    return "feature_led"


def compute_metrics(df: pd.DataFrame) -> pd.DataFrame:
    """CTR = clicks/impressions*100 ; Conversion rate = conversions/clicks*100."""
    out = df.copy()
    imp = pd.to_numeric(out["impressions"], errors="coerce").fillna(0)
    clk = pd.to_numeric(out["clicks"], errors="coerce").fillna(0)
    conv = pd.to_numeric(out["conversions"], errors="coerce").fillna(0)
    out["ctr"] = (clk / imp.where(imp > 0) * 100).fillna(0).round(4)
    out["conversion_rate"] = (conv / clk.where(clk > 0) * 100).fillna(0).round(4)
    return out


def classify_performance(df: pd.DataFrame, high_q: float = 0.75, low_q: float = 0.25,
                         min_impressions: int = 1000) -> pd.DataFrame:
    """Rank CTR *within each platform* (platform baselines differ a lot).

    top quartile -> High, bottom quartile -> Low, else Medium;
    campaigns under `min_impressions` -> 'Insufficient Data'.
    """
    out = df.copy()
    out["performance_category"] = "Medium"
    for _, idx in out.groupby("platform").groups.items():
        eligible = out.loc[idx][out.loc[idx, "impressions"] >= min_impressions]
        if eligible.empty:
            continue
        hi, lo = eligible["ctr"].quantile(high_q), eligible["ctr"].quantile(low_q)
        out.loc[eligible.index[eligible["ctr"] >= hi], "performance_category"] = "High"
        out.loc[eligible.index[eligible["ctr"] <= lo], "performance_category"] = "Low"
    out.loc[out["impressions"] < min_impressions, "performance_category"] = "Insufficient Data"
    return out


def process_historical(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Validate -> clean -> dedupe -> metrics -> classify. Returns (df, report)."""
    report = {"rows_in": len(df), "missing_columns": [], "dropped_invalid": 0, "dropped_duplicates": 0}
    missing = [c for c in REQUIRED_INPUT_COLUMNS if c not in df.columns]
    if missing:
        report["missing_columns"] = missing
        raise ValueError(f"Historical data is missing required columns: {missing}")

    out = df.copy()
    for col in ["brand", "product", "platform", "target_audience", "headline", "original_ad", "cta"]:
        out[col] = out[col].map(clean_text)
    for col in ["impressions", "clicks", "conversions"]:
        out[col] = pd.to_numeric(out[col], errors="coerce")

    valid = (out[["impressions", "clicks", "conversions"]].notna().all(axis=1)
             & (out["impressions"] >= 0) & (out["clicks"] >= 0) & (out["conversions"] >= 0)
             & (out["clicks"] <= out["impressions"]) & (out["conversions"] <= out["clicks"])
             & (out["headline"] != ""))
    report["dropped_invalid"] = int((~valid).sum())
    out = out[valid].copy()

    before = len(out)
    out = out.drop_duplicates(subset=["brand", "platform", "headline", "target_audience", "cta"], keep="first")
    report["dropped_duplicates"] = before - len(out)

    for col in ["impressions", "clicks", "conversions"]:
        out[col] = out[col].astype(int)
    for col, default in [("category", "Uncategorised"), ("data_source", "ACTUAL_RESULT")]:
        if col not in out.columns:
            out[col] = default
    if "is_synthetic" not in out.columns:
        out["is_synthetic"] = False
    out["is_synthetic"] = out["is_synthetic"].astype(bool)
    out["campaign_date"] = pd.to_datetime(out.get("campaign_date"), errors="coerce")

    out = classify_performance(compute_metrics(out)).reset_index(drop=True)
    out["headline_style"] = out["headline"].map(detect_headline_style)
    report["rows_out"] = len(out)
    log.info("Processed historical data: %s", report)
    return out, report


def load_historical(path) -> tuple[pd.DataFrame, dict]:
    return process_historical(pd.read_csv(path))


def process_competitor(df: pd.DataFrame) -> pd.DataFrame:
    """Clean collected competitor text and remove duplicates (case/whitespace-insensitive)."""
    if df.empty:
        return df
    out = df.copy()
    out["text"] = out["text"].map(clean_text)
    out = out[out["text"].str.len() >= 3]
    out["_key"] = out["brand"].str.lower() + "|" + out["element_type"] + "|" + out["text"].str.lower()
    out = out.drop_duplicates(subset="_key").drop(columns="_key")
    return out.reset_index(drop=True)

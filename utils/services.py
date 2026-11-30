"""Cached service singletons for Streamlit. Missing keys degrade the UI instead of crashing it."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from config.settings import settings
from modules.data_processor import load_historical, process_historical
from modules.firecrawl_collector import FirecrawlCollector, load_competitor
from modules.gemini_engine import GeminiEngine
from modules.memento_memory import CampaignMemory


@st.cache_resource
def get_memory() -> CampaignMemory:
    return CampaignMemory(settings.app_db_path, use_memento=settings.use_memento)


def get_engine() -> GeminiEngine | None:
    return GeminiEngine() if settings.has_gemini else None


def get_collector() -> FirecrawlCollector | None:
    return FirecrawlCollector() if settings.has_firecrawl else None


@st.cache_data(show_spinner=False)
def _load_sample(mtime: float) -> tuple[pd.DataFrame, dict]:
    return load_historical(settings.historical_csv)


def get_historical() -> tuple[pd.DataFrame, dict]:
    """Active dataset: user-uploaded real data if present, else the synthetic sample (generated if missing)."""
    if "custom_hist" in st.session_state:
        return st.session_state["custom_hist"], st.session_state.get("custom_hist_report", {})
    if not settings.historical_csv.exists():
        from scripts.generate_dataset import generate
        settings.historical_csv.parent.mkdir(exist_ok=True)
        generate().to_csv(settings.historical_csv, index=False)
    return _load_sample(settings.historical_csv.stat().st_mtime)


def get_competitor_df() -> pd.DataFrame:
    return load_competitor(settings.competitor_csv)

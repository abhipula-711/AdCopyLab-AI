"""Headless UI tests (streamlit.testing). The LLM is faked; everything else is the real code path."""
import dataclasses
import sys

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from tests.test_services import FakeEngine

PAGES = ["dashboard", "generator", "competitor_analysis", "campaign_analysis", "evaluation", "history", "settings"]


@pytest.fixture()
def env(tmp_path, monkeypatch):
    import config.settings as cs
    import pages.generator, pages.competitor_analysis, pages.settings, utils.services  # noqa: E401
    import scripts.generate_dataset  # noqa: F401
    s = dataclasses.replace(cs.settings, gemini_api_key="test-key", firecrawl_api_key="", use_memento=False,
                            app_db_path=tmp_path / "app.db", competitor_csv=tmp_path / "comp.csv",
                            historical_csv=tmp_path / "hist.csv")
    for mod in (cs, utils.services, pages.generator, pages.competitor_analysis, pages.settings):
        monkeypatch.setattr(mod, "settings", s)
    monkeypatch.setattr(utils.services, "get_engine", lambda: FakeEngine())
    st.cache_resource.clear(); st.cache_data.clear()
    yield s
    st.cache_resource.clear(); st.cache_data.clear()


def run(page):
    at = AppTest.from_string(f"from pages import {page}\n{page}.render()", default_timeout=60)
    return at.run()


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders_without_exceptions(env, page):
    at = run(page)
    assert not at.exception, [e.value for e in at.exception]


def test_generator_full_pipeline_end_to_end(env):
    at = run("generator")
    ti, ta = at.text_input, at.text_area
    ti[0].set_value("PulseBand 3"); ti[1].set_value("PulseNorth"); ti[2].set_value("Fitness Wearables")
    ta[0].set_value("Fitness tracker with 7-day battery and heart-rate tracking.")
    ti[3].set_value("Busy professionals 28-45")
    ta[1].set_value("Buy the PulseBand 3 tracker today. It is good.")
    at.button[0].click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert not at.error, [e.value for e in at.error]
    assert at.session_state["last_result"]["id"] == 1
    assert len(at.session_state["last_result"]["variants"]) == 3
    # persisted, then visible on other pages
    assert not run("history").exception and not run("evaluation").exception
    from utils import services
    assert services.get_memory().counts()["variants"] == 3


def test_generator_validation_errors_shown(env):
    at = run("generator")
    at.button[0].click().run()
    assert at.error and not at.exception


def test_campaign_filters_work(env):
    at = run("campaign_analysis")
    at.multiselect[0].set_value(["Instagram"]).run()
    assert not at.exception


def test_competitor_page_with_data_and_filters(env):
    import pandas as pd
    pd.DataFrame([dict(brand="Rival", category="x", source_url="https://rival.com", element_type="headline",
                       text="Great shoes for you", collected_at="t")]).to_csv(env.competitor_csv, index=False)
    at = run("competitor_analysis")
    assert not at.exception
    at.multiselect[0].set_value(["Rival"]).run()
    assert not at.exception

"""AdCopyLab AI - Streamlit entrypoint.   Run: streamlit run app.py"""
import streamlit as st

st.set_page_config(page_title="AdCopyLab AI", page_icon=":material/science:", layout="wide")

from config.settings import settings  # noqa: E402
from pages import campaign_analysis, competitor_analysis, dashboard, evaluation, generator, history, settings as settings_page  # noqa: E402
from utils.ui import load_css  # noqa: E402

load_css()

nav = st.navigation([
    st.Page(dashboard.render, title="Dashboard", icon=":material/dashboard:", url_path="dashboard", default=True),
    st.Page(generator.render, title="Ad Copy Generator", icon=":material/auto_awesome:", url_path="generator"),
    st.Page(competitor_analysis.render, title="Competitor Intelligence", icon=":material/travel_explore:", url_path="competitors"),
    st.Page(campaign_analysis.render, title="Historical Campaign Analysis", icon=":material/insights:", url_path="campaigns"),
    st.Page(evaluation.render, title="AI Evaluation", icon=":material/fact_check:", url_path="evaluation"),
    st.Page(history.render, title="Campaign History", icon=":material/history:", url_path="history"),
    st.Page(settings_page.render, title="Settings", icon=":material/settings:", url_path="settings"),
])

with st.sidebar:
    st.markdown('<div class="brand"><div class="logo">A</div><div><div class="name">AdCopyLab AI</div>'
                '<div class="tag">Advertising Message Optimizer</div></div></div>', unsafe_allow_html=True)
    for name, ok in (("Gemini", settings.has_gemini), ("Firecrawl", settings.has_firecrawl)):
        st.markdown(f'<div class="sb-status"><span>{name}</span><span>{"● ready" if ok else "○ key missing"}</span></div>', unsafe_allow_html=True)

nav.run()

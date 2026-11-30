import streamlit as st

from config.settings import LOG_DIR, settings
from utils import services
from utils.ui import badge, page_header


def _chip(ok: bool, yes: str = "configured", no: str = "missing") -> str:
    return badge(yes if ok else no, "ok" if ok else "bad")


def render() -> None:
    page_header("Settings", "Integration status and diagnostics. API keys are read from .env and never displayed.")
    st.markdown(f"**Gemini API key** {_chip(settings.has_gemini)} &nbsp; **Firecrawl API key** {_chip(settings.has_firecrawl)}", unsafe_allow_html=True)
    st.markdown(f"Gemini model: `{settings.gemini_model}` (change `GEMINI_MODEL` in `.env`)")

    mem = services.get_memory()
    s = mem.status()
    st.markdown("##### Memory")
    st.markdown("SQLite store " + badge("active", "ok"), unsafe_allow_html=True)
    if not s["memento_enabled"]:
        st.markdown("Memento " + badge("disabled (USE_MEMENTO=false)", "gray"), unsafe_allow_html=True)
    elif s["memento_ready"]:
        st.markdown("Memento " + badge("active", "ok") + f" graph: {s['memento_health']}", unsafe_allow_html=True)
    elif not s["memento_tried"]:
        st.markdown("Memento " + badge("not initialised - SQLite is active", "gray"), unsafe_allow_html=True)
    else:
        st.markdown("Memento " + badge("unavailable - running SQLite-only", "bad"), unsafe_allow_html=True)
        if s["memento_error"]:
            st.code(s["memento_error"], language=None)
    if s["memento_enabled"] and st.button("Retry Memento initialisation" if s["memento_tried"] else "Initialise Memento"):
        mem.retry_memento()
        st.rerun()

    st.markdown("##### Data")
    st.code(f"historical : {settings.historical_csv}\ncompetitor : {settings.competitor_csv}\n"
            f"app db     : {settings.app_db_path}\nmemento db : {settings.memento_db_path}", language=None)
    if st.button("Regenerate synthetic demo dataset"):
        from scripts.generate_dataset import generate
        generate().to_csv(settings.historical_csv, index=False)
        st.cache_data.clear()
        st.success("Regenerated 240 synthetic records.")

    st.markdown("##### Recent log")
    log = LOG_DIR / "app.log"
    st.code("\n".join(log.read_text(encoding="utf-8", errors="ignore").splitlines()[-25:]) if log.exists() else "(empty)", language=None)

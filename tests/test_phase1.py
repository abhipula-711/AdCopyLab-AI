import logging
import os

from config.settings import apply_memento_env, load_settings
from utils.helpers import RedactSecrets


def test_defaults(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    s = load_settings()
    assert not s.has_gemini
    assert s.memento_db_path.is_absolute()


def test_memento_env_forces_gemini(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIza" + "x" * 30)
    s = load_settings()
    apply_memento_env(s)
    assert os.environ["MEMENTO_LLM_PROVIDER"] == "gemini"
    assert os.environ["MEMENTO_DB_PATH"].endswith("memento.db")


def test_logs_redact_keys():
    rec = logging.LogRecord("t", logging.INFO, "", 0, "key=AIza" + "x" * 30, None, None)
    RedactSecrets().filter(rec)
    assert "AIza" not in rec.getMessage()

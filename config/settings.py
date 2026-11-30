"""Central configuration. Loads .env, exposes typed settings, never logs secrets."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

DATA_DIR = ROOT_DIR / "data"
OUTPUT_DIR = ROOT_DIR / "outputs"
LOG_DIR = OUTPUT_DIR / "logs"
ASSETS_DIR = ROOT_DIR / "assets"

PLATFORMS = ["Instagram", "Facebook", "Google Ads", "LinkedIn", "YouTube"]
LANGUAGES = ["English", "Hindi", "Telugu", "Spanish", "French", "German"]
TONES = ["Professional", "Friendly", "Bold", "Playful", "Urgent", "Inspirational", "Luxury"]
OBJECTIVES = ["Brand awareness", "Traffic", "Lead generation", "Conversions / Sales", "App installs", "Engagement"]
CTA_OPTIONS = ["Let AI choose", "Shop Now", "Learn More", "Sign Up", "Start Free Trial", "Book a Demo", "Get Offer", "Download", "Subscribe"]

# APPROXIMATE copy-length guidelines per platform (characters). Platforms change these;
# verify against each platform's current ad specs before real use. Used for soft warnings only.
PLATFORM_LIMITS = {
    "Google Ads": {"headline": 30, "primary_text": 90, "description": 90},
    "Instagram": {"headline": 40, "primary_text": 125, "description": 30},
    "Facebook": {"headline": 40, "primary_text": 125, "description": 30},
    "LinkedIn": {"headline": 70, "primary_text": 150, "description": 100},
    "YouTube": {"headline": 40, "primary_text": 100, "description": 90},
}


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str
    firecrawl_api_key: str
    gemini_model: str
    memento_db_path: Path
    historical_csv: Path = DATA_DIR / "historical_ads.csv"
    competitor_csv: Path = DATA_DIR / "competitor_ads.csv"
    app_db_path: Path = DATA_DIR / "adcopylab.db"
    use_memento: bool = True

    @property
    def has_gemini(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def has_firecrawl(self) -> bool:
        return bool(self.firecrawl_api_key)


def _resolve(p: str) -> Path:
    path = Path(p).expanduser()
    return path if path.is_absolute() else ROOT_DIR / path


def load_settings() -> Settings:
    return Settings(
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        firecrawl_api_key=os.getenv("FIRECRAWL_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash").strip(),
        memento_db_path=_resolve(os.getenv("MEMENTO_DB_PATH", "data/memento.db")),
        use_memento=os.getenv("USE_MEMENTO", "true").strip().lower() in {"1", "true", "yes"},
    )


def apply_memento_env(s: Settings) -> None:
    """Point Memento at Gemini + a project-local DB.

    Memento defaults to provider 'anthropic' when none is set, so this must run
    BEFORE `memento.MemoryStore()` is created. Env vars are read at config time.
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    os.environ["MEMENTO_DB_PATH"] = str(s.memento_db_path)
    os.environ["MEMENTO_LLM_PROVIDER"] = "gemini"
    os.environ["MEMENTO_EXTRACTION_MODEL"] = s.gemini_model
    os.environ["MEMENTO_TIEBREAKER_MODEL"] = s.gemini_model
    os.environ["MEMENTO_CHAT_MODEL"] = s.gemini_model
    if s.gemini_api_key:
        os.environ["MEMENTO_LLM_API_KEY"] = s.gemini_api_key
        os.environ.setdefault("GOOGLE_API_KEY", s.gemini_api_key)


settings = load_settings()

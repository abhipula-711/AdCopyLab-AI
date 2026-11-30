import pandas as pd
import pytest

from modules import campaign_analyzer as ca
from modules.data_processor import (classify_performance, compute_metrics, detect_headline_style,
                                    process_competitor, process_historical)
from scripts.generate_dataset import generate
from utils.validators import AdInput, parse_url_list, validate_url


@pytest.fixture(scope="module")
def df():
    return process_historical(generate())[0]


def test_dataset_size_and_flags(df):
    assert len(df) >= 200 and df["is_synthetic"].all()
    assert df["platform"].nunique() == 5 and df["category"].nunique() >= 8


def test_metric_formulas():
    d = compute_metrics(pd.DataFrame({"impressions": [1000, 0], "clicks": [50, 0], "conversions": [5, 0]}))
    assert d["ctr"].tolist() == [5.0, 0.0] and d["conversion_rate"].tolist() == [10.0, 0.0]


def test_funnel_integrity(df):
    assert (df["clicks"] <= df["impressions"]).all() and (df["conversions"] <= df["clicks"]).all()


def test_invalid_rows_dropped():
    bad = pd.DataFrame([dict(ad_id="1", brand="A", product="p", platform="Instagram", target_audience="x", headline="h",
                             original_ad="o", cta="c", impressions=100, clicks=500, conversions=1)])
    out, rep = process_historical(bad)
    assert rep["dropped_invalid"] == 1 and out.empty


def test_style_detection_roundtrip():
    from scripts.generate_dataset import CATALOG, HEADLINES, _headline
    import numpy as np
    rng, hit, tot = np.random.default_rng(1), 0, 0
    for style in HEADLINES:
        for _ in range(60):
            h, _b = _headline(rng, style, CATALOG[int(rng.integers(len(CATALOG)))])
            tot += 1
            hit += detect_headline_style(h) == style
    assert hit / tot >= 0.95


def test_classification_categories(df):
    assert {"High", "Low"} <= set(df["performance_category"])


def test_analyzer_recovers_planted_pattern(df):
    styles = ca.style_performance(df).set_index("headline_style")["ctr"]
    assert styles["benefit"] > styles["feature_led"]  # planted in generator


def test_insight_pack_labels_provenance(df):
    pack = ca.build_insight_pack(df, "Instagram", category="Fitness Wearables")
    assert "SYNTHETIC" in pack["provenance"] and pack["n_campaigns"] > 0
    assert any("Source:" in l for l in ca.insights_to_lines(pack))


def test_competitor_dedupe():
    raw = pd.DataFrame({"brand": ["a", "a"], "element_type": ["headline"] * 2, "text": ["Buy Now ", "buy  now"]})
    assert len(process_competitor(raw)) == 1


def test_url_validation():
    assert validate_url("https://93.184.216.34/x", resolve_dns=False)
    for bad in ["ftp://x.com", "http://localhost:8000", "http://127.0.0.1", "http://10.0.0.5", "http://169.254.169.254/latest"]:
        with pytest.raises(ValueError):
            validate_url(bad, resolve_dns=False)


def test_ad_input_validation():
    ok = dict(product_name="Band", brand_name="Pulse", industry="Fitness", product_description="A fitness tracker band",
              original_ad="Buy our fitness tracker today", target_audience="Runners", platform="Instagram",
              objective="Sales", tone="Bold")
    assert AdInput(**ok).num_variants == 3
    with pytest.raises(Exception):
        AdInput(**{**ok, "platform": "TikTok"})

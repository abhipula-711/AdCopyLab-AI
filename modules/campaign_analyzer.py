"""Historical campaign analysis. All rates are impression/click-WEIGHTED (sum/sum),
not averages of per-row percentages, which would over-weight tiny campaigns."""
from __future__ import annotations

import pandas as pd

MIN_GROUP_N = 5  # groups smaller than this are flagged as low-sample


def _agg(df: pd.DataFrame, by: str | list[str]) -> pd.DataFrame:
    g = df.groupby(by).agg(campaigns=("ad_id", "count"), impressions=("impressions", "sum"),
                           clicks=("clicks", "sum"), conversions=("conversions", "sum")).reset_index()
    g["ctr"] = (g["clicks"] / g["impressions"].where(g["impressions"] > 0) * 100).fillna(0).round(3)
    g["conversion_rate"] = (g["conversions"] / g["clicks"].where(g["clicks"] > 0) * 100).fillna(0).round(3)
    g["low_sample"] = g["campaigns"] < MIN_GROUP_N
    return g.sort_values("ctr", ascending=False).reset_index(drop=True)


def summary_kpis(df: pd.DataFrame) -> dict:
    if df.empty:
        return dict(campaigns=0, avg_ctr=0.0, avg_cvr=0.0, high=0, low=0, impressions=0)
    imp, clk, conv = df["impressions"].sum(), df["clicks"].sum(), df["conversions"].sum()
    return dict(
        campaigns=len(df), impressions=int(imp),
        avg_ctr=round(clk / imp * 100, 3) if imp else 0.0,
        avg_cvr=round(conv / clk * 100, 3) if clk else 0.0,
        high=int((df["performance_category"] == "High").sum()),
        low=int((df["performance_category"] == "Low").sum()),
    )


def style_performance(df): return _agg(df, "headline_style")
def cta_performance(df): return _agg(df, "cta")
def audience_performance(df): return _agg(df, "target_audience")
def platform_performance(df): return _agg(df, "platform")
def category_performance(df): return _agg(df, "category")


def monthly_trend(df: pd.DataFrame) -> pd.DataFrame:
    d = df.dropna(subset=["campaign_date"]).copy()
    if d.empty:
        return pd.DataFrame(columns=["month", "ctr", "conversion_rate", "campaigns"])
    d["month"] = d["campaign_date"].dt.to_period("M").dt.to_timestamp()
    t = _agg(d, "month").sort_values("month")
    return t[["month", "ctr", "conversion_rate", "campaigns"]]


def top_bottom(df: pd.DataFrame, n: int = 10) -> tuple[pd.DataFrame, pd.DataFrame]:
    elig = df[df["performance_category"] != "Insufficient Data"]
    cols = ["ad_id", "brand", "platform", "headline", "cta", "impressions", "ctr", "conversion_rate"]
    return elig.nlargest(n, "ctr")[cols], elig.nsmallest(n, "ctr")[cols]


def build_insight_pack(df: pd.DataFrame, platform: str, audience: str | None = None,
                       category: str | None = None, min_rows: int = 8) -> dict:
    """Scope insights to platform(+category); widen if the sample is too small. Reports scope used."""
    scope, sub = "all campaigns", df
    for label, mask in [
        (f"platform={platform}, category={category}", (df["platform"] == platform) & (df["category"] == category) if category else None),
        (f"platform={platform}", df["platform"] == platform),
    ]:
        if mask is not None and mask.sum() >= min_rows:
            scope, sub = label, df[mask]
            break
    sub = sub[sub["performance_category"] != "Insufficient Data"]
    if sub.empty:
        return {"scope": scope, "n_campaigns": 0, "provenance": "none", "styles": [], "ctas": [], "high": [], "low": []}

    def rows(a): return [dict(name=r.iloc[0], ctr=float(r["ctr"]), cvr=float(r["conversion_rate"]),
                              n=int(r["campaigns"])) for _, r in a[a["campaigns"] >= 3].head(3).iterrows()]
    styles, ctas = style_performance(sub), cta_performance(sub)
    hi, lo = top_bottom(sub, 3)
    synthetic = bool(sub["is_synthetic"].all())
    return {
        "scope": scope, "n_campaigns": len(sub),
        "provenance": "SYNTHETIC_SAMPLE (demo data, NOT real campaign results)" if synthetic else "ACTUAL_RESULT (user-supplied campaign data)",
        "styles": rows(styles), "worst_styles": rows(styles.iloc[::-1]), "ctas": rows(ctas),
        "high": hi[["headline", "cta", "ctr"]].to_dict("records"),
        "low": lo[["headline", "cta", "ctr"]].to_dict("records"),
    }


def insights_to_lines(pack: dict) -> list[str]:
    if not pack.get("n_campaigns"):
        return ["No historical campaign data available."]
    L = [f"Data scope: {pack['scope']} ({pack['n_campaigns']} campaigns). Source: {pack['provenance']}."]
    L += [f"Headline style '{s['name']}': CTR {s['ctr']}%, CVR {s['cvr']}% over {s['n']} campaigns (strong)." for s in pack["styles"]]
    L += [f"Headline style '{s['name']}': CTR {s['ctr']}% over {s['n']} campaigns (weak)." for s in pack.get("worst_styles", [])[:2]]
    L += [f"CTA '{c['name']}': CTR {c['ctr']}%, CVR {c['cvr']}% over {c['n']} campaigns." for c in pack["ctas"]]
    L += [f"High performer: \"{h['headline']}\" [{h['cta']}] CTR {h['ctr']}%." for h in pack["high"]]
    L += [f"Low performer: \"{h['headline']}\" [{h['cta']}] CTR {h['ctr']}%." for h in pack["low"]]
    return L

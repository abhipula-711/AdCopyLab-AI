import plotly.express as px
import streamlit as st

from modules import campaign_analyzer as ca
from utils import services
from utils.ui import kpi, page_header, show_fig, synthetic_notice


def render() -> None:
    page_header("Dashboard", "Portfolio-level view of historical campaign performance and optimisation activity.")
    df, _ = services.get_historical()
    mem = services.get_memory().counts()
    synthetic_notice(df)
    k = ca.summary_kpis(df)

    c = st.columns(4)
    with c[0]: kpi("Ads analysed", f"{k['campaigns']:,}", "historical campaigns in dataset")
    with c[1]: kpi("Generated variants", f"{mem['variants']:,}", f"from {mem['experiments']} experiments")
    with c[2]: kpi("Avg CTR", f"{k['avg_ctr']}%", "click-weighted: clicks ÷ impressions")
    with c[3]: kpi("Avg conversion rate", f"{k['avg_cvr']}%", "conversions ÷ clicks")
    c = st.columns(4)
    with c[0]: kpi("Historical campaigns", f"{k['campaigns']:,}", f"{k['impressions']:,} impressions")
    with c[1]: kpi("High-performing", f"{k['high']:,}", "top CTR quartile per platform")
    with c[2]: kpi("Low-performing", f"{k['low']:,}", "bottom CTR quartile per platform")
    with c[3]: kpi("Real A/B results logged", f"{mem['results']:,}", "entered by you; never AI-generated")

    if df.empty:
        st.info("No historical data loaded.")
        return
    a, b = st.columns([3, 2])
    with a:
        t = ca.monthly_trend(df)
        fig = px.line(t, x="month", y=["ctr", "conversion_rate"], markers=True, title="Performance trend (monthly, %)")
        fig.update_layout(legend_title_text="")
        show_fig(fig, 340)
    with b:
        cat = df["performance_category"].value_counts().reset_index()
        cat.columns = ["category", "campaigns"]
        show_fig(px.pie(cat, names="category", values="campaigns", hole=.62, title="Performance categories"), 340)
    a, b = st.columns(2)
    with a:
        p = ca.platform_performance(df)
        show_fig(px.bar(p, x="platform", y="ctr", title="CTR by platform (%)", text="ctr"), 320)
    with b:
        s = ca.style_performance(df)
        show_fig(px.bar(s, x="ctr", y="headline_style", orientation="h", title="CTR by headline style (%)"), 320)

    st.markdown("##### Recent optimisation experiments")
    recent = services.get_memory().list_experiments(limit=5)
    if recent.empty:
        st.caption("No experiments yet - generate your first set on the Ad Copy Generator page.")
    else:
        st.dataframe(recent.drop(columns=["original_ad"]), width="stretch", hide_index=True)

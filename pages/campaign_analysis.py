import pandas as pd
import plotly.express as px
import streamlit as st

from modules import campaign_analyzer as ca
from modules.data_processor import REQUIRED_INPUT_COLUMNS, process_historical
from utils import services
from utils.ui import kpi, notice, page_header, show_fig, synthetic_notice


def _upload_section() -> None:
    with st.expander("Use your own campaign data (replaces the demo dataset for this session)"):
        st.caption("Required columns: " + ", ".join(REQUIRED_INPUT_COLUMNS) + ". Optional: category, campaign_date. "
                   "Rows with clicks > impressions or conversions > clicks are rejected.")
        up = st.file_uploader("CSV file", type="csv")
        if up is not None:
            try:
                raw = pd.read_csv(up)
                raw["is_synthetic"], raw["data_source"] = False, "ACTUAL_RESULT"
                df, rep = process_historical(raw)
            except Exception as e:  # noqa: BLE001
                st.error(f"Could not use this file: {e}")
                return
            st.success(f"{rep['rows_out']} valid rows (dropped {rep['dropped_invalid']} invalid, {rep['dropped_duplicates']} duplicates).")
            if st.button("Use this dataset", type="primary"):
                st.session_state["custom_hist"], st.session_state["custom_hist_report"] = df, rep
                st.rerun()
        if "custom_hist" in st.session_state and st.button("Revert to demo dataset"):
            for k in ("custom_hist", "custom_hist_report"): st.session_state.pop(k, None)
            st.rerun()


def render() -> None:
    page_header("Historical Campaign Analysis", "What messaging has worked, for whom, and where.")
    df, rep = services.get_historical()
    synthetic_notice(df)
    _upload_section()
    if df.empty:
        st.info("No data.")
        return
    f1, f2 = st.columns(2)
    plats = f1.multiselect("Platform", sorted(df["platform"].unique()))
    cats = f2.multiselect("Category", sorted(df["category"].unique()))
    mask = pd.Series(True, index=df.index)
    if plats: mask &= df["platform"].isin(plats)
    if cats: mask &= df["category"].isin(cats)
    d = df[mask]
    if d.empty:
        st.warning("No campaigns match these filters.")
        return
    k = ca.summary_kpis(d)
    c = st.columns(4)
    with c[0]: kpi("Campaigns", f"{k['campaigns']:,}")
    with c[1]: kpi("CTR", f"{k['avg_ctr']}%", "clicks ÷ impressions × 100")
    with c[2]: kpi("Conversion rate", f"{k['avg_cvr']}%", "conversions ÷ clicks × 100")
    with c[3]: kpi("High / Low", f"{k['high']} / {k['low']}")

    s, ct = ca.style_performance(d), ca.cta_performance(d)
    ok = s[~s["low_sample"]]
    if not ok.empty:
        best = ok.iloc[0]
        notice(f"<b>Pattern:</b> '{best['headline_style']}' headlines have the highest CTR in this selection "
               f"({best['ctr']}% over {int(best['campaigns'])} campaigns). Correlation in historical data, not proof of cause.")

    t1, t2, t3, t4, t5, t6 = st.tabs(["Headline styles", "Calls-to-action", "Audiences", "Platforms", "Top & bottom", "Data quality"])
    with t1:
        show_fig(px.bar(s, x="headline_style", y="ctr", color="low_sample", title="CTR by headline style (%)", text="campaigns"), 340)
        st.dataframe(s, width="stretch", hide_index=True)
    with t2:
        show_fig(px.bar(ct, x="cta", y=["ctr", "conversion_rate"], barmode="group", title="CTR and conversion rate by CTA (%)"), 340)
    with t3:
        a = ca.audience_performance(d)
        show_fig(px.bar(a, x="ctr", y="target_audience", orientation="h", title="CTR by audience (%)"), 420)
    with t4:
        show_fig(px.bar(ca.platform_performance(d), x="platform", y="ctr", title="CTR by platform (%)"), 320)
        pv = d.pivot_table(index="headline_style", columns="platform", values="ctr", aggfunc="mean").round(2)
        show_fig(px.imshow(pv, text_auto=True, aspect="auto", color_continuous_scale="Blues", title="Mean CTR: style × platform (%)"), 360)
    with t5:
        top, bot = ca.top_bottom(d, 10)
        st.markdown("**Top 10 by CTR**"); st.dataframe(top, width="stretch", hide_index=True)
        st.markdown("**Bottom 10 by CTR**"); st.dataframe(bot, width="stretch", hide_index=True)
        st.caption("Campaigns under 1,000 impressions are excluded as 'Insufficient Data'.")
    with t6:
        st.json(rep or {"note": "no report"})
        st.caption("Groups with fewer than 5 campaigns are flagged low-sample and excluded from pattern callouts.")

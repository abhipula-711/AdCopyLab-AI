import plotly.express as px
import streamlit as st

from config.settings import settings
from modules.firecrawl_collector import merge_and_save
from utils import services
from utils.ui import kpi, notice, page_header, show_fig
from utils.validators import parse_url_list


def render() -> None:
    page_header("Competitor Intelligence", "Collect publicly visible competitor messaging with Firecrawl.")
    notice("Collects <b>public page text only</b> (headlines, CTAs, promos, meta descriptions) with source URLs. "
           "Respect each site's terms of service. Sites that refuse access are skipped - no workarounds are attempted. "
           "Note: this reads landing pages, not paid-ad libraries.")
    if not settings.has_firecrawl:
        notice("<b>FIRECRAWL_API_KEY is not set.</b> Collection is disabled; saved data (if any) is shown below.", warn=True)

    with st.form("collect"):
        urls = st.text_area("Competitor URLs (one per line, max 8)", height=110, placeholder="https://example-competitor.com/product")
        category = st.text_input("Product category (optional)", value="Uncategorised")
        go = st.form_submit_button("Collect messaging", type="primary", disabled=not settings.has_firecrawl)
    if go:
        valid, errs = parse_url_list(urls)
        for e in errs: st.warning(e)
        if valid:
            with st.spinner(f"Scraping {len(valid)} page(s)..."):
                res = services.get_collector().collect(valid, category=category or "Uncategorised")
            for f in res.failures: st.warning(f"{f['url']} - {f['reason']}")
            if not res.data.empty:
                merge_and_save(res.data, settings.competitor_csv)
                st.success(f"Collected {len(res.data)} unique messages from {res.data['source_url'].nunique()} page(s).")
        elif not errs:
            st.warning("Enter at least one URL.")

    df = services.get_competitor_df()
    if df.empty:
        st.info("No competitor data collected yet.")
        return
    c = st.columns(3)
    with c[0]: kpi("Messages stored", f"{len(df):,}")
    with c[1]: kpi("Brands", f"{df['brand'].nunique()}")
    with c[2]: kpi("Source pages", f"{df['source_url'].nunique()}")
    f1, f2 = st.columns(2)
    brands = f1.multiselect("Brand", sorted(df["brand"].unique()))
    types = f2.multiselect("Element type", sorted(df["element_type"].unique()))
    mask = df["brand"].notna()
    if brands: mask &= df["brand"].isin(brands)
    if types: mask &= df["element_type"].isin(types)
    view = df[mask]
    show_fig(px.histogram(view, x="brand", color="element_type", title="Collected elements by brand"), 300)
    st.dataframe(view, width="stretch", hide_index=True,
                 column_config={"source_url": st.column_config.LinkColumn("source_url")})
    st.download_button("Download CSV", view.to_csv(index=False), "competitor_ads.csv", "text/csv")

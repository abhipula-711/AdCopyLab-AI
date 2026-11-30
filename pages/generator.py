from __future__ import annotations

import streamlit as st
from pydantic import ValidationError

from config.settings import CTA_OPTIONS, LANGUAGES, OBJECTIVES, PLATFORMS, TONES
from modules import ad_generator, evaluator
from modules.firecrawl_collector import merge_and_save
from modules.gemini_engine import GeminiError
from config.settings import settings
from utils import services
from utils.ui import badge, notice, page_header, render_variants, score_charts, synthetic_notice
from utils.validators import AdInput, parse_url_list


def _run(inp: AdInput, comp_mode: str, urls_raw: str) -> dict | None:
    engine, memory = services.get_engine(), services.get_memory()
    with st.status("Running optimisation pipeline", expanded=True) as status:
        st.write("1/7 Processing historical campaign data (Pandas)")
        hist, _ = services.get_historical()

        st.write("2/7 Collecting competitor messaging")
        comp = services.get_competitor_df()
        if comp_mode == "Scrape these URLs now":
            urls, errs = parse_url_list(urls_raw)
            for e in errs: st.warning(e)
            collector = services.get_collector()
            if collector is None:
                st.warning("FIRECRAWL_API_KEY not set - using saved competitor data instead.")
            elif urls:
                res = collector.collect(urls, category=inp.industry)
                for f in res.failures: st.warning(f"{f['url']}: {f['reason']}")
                if not res.data.empty:
                    comp = merge_and_save(res.data, settings.competitor_csv)
        elif comp_mode == "Don't use competitor data":
            comp = comp.iloc[0:0]

        st.write("3/7 Retrieving historical memory")
        recall = memory.recall(f"{inp.brand_name} {inp.product_name} {inp.platform} {inp.target_audience} {inp.objective}",
                               brand=inp.brand_name, platform=inp.platform)

        st.write("4/7 Assembling LLM context")
        ctx = ad_generator.assemble_context(inp, hist, comp, recall)

        st.write("5/7 Generating variants with Gemini")
        try:
            diagnosis, variants = ad_generator.generate_variants(engine, inp, ctx)
        except (GeminiError, ValueError) as e:
            status.update(label="Generation failed", state="error")
            st.error(str(e))
            return None

        st.write("6/7 AI quality evaluation")
        original_scores, variant_scores = None, [None] * len(variants)
        try:
            original_scores, variant_scores = evaluator.evaluate(engine, inp, variants)
        except (GeminiError, ValueError) as e:
            st.warning(f"Variants were generated, but evaluation failed: {e}")

        st.write("7/7 Saving experiment to memory")
        eid = memory.save_experiment(inp.model_dump(), diagnosis, variants, original_scores, variant_scores,
                                     ctx["competitor_sources"], ctx["scope"])
        status.update(label=f"Done - experiment #{eid} saved", state="complete", expanded=False)
    return dict(id=eid, diagnosis=diagnosis, variants=variants, original_scores=original_scores,
                variant_scores=variant_scores, backend=ctx["memory_backend"], scope=ctx["scope"], inputs=inp.model_dump())


def render() -> None:
    page_header("Ad Copy Generator", "Improve an existing ad using historical performance, memory and competitor messaging.")
    if not settings.has_gemini:
        notice("<b>GEMINI_API_KEY is not set.</b> Add it to your <code>.env</code> file and restart to enable generation.", warn=True)
    hist, _ = services.get_historical()
    synthetic_notice(hist)

    with st.form("ad_form"):
        a, b = st.columns(2)
        with a:
            product = st.text_input("Product name", placeholder="PulseBand 3")
            brand = st.text_input("Brand name", placeholder="PulseNorth")
            industry = st.text_input("Industry", placeholder="Fitness Wearables")
            desc = st.text_area("Product description", height=110, placeholder="Facts only - the model will not invent features.")
            audience = st.text_input("Target audience", placeholder="Busy professionals 28-45")
        with b:
            original = st.text_area("Original advertisement", height=160)
            c1, c2 = st.columns(2)
            platform = c1.selectbox("Marketing platform", PLATFORMS)
            objective = c2.selectbox("Advertising objective", OBJECTIVES)
            tone = c1.selectbox("Preferred tone", TONES)
            language = c2.selectbox("Language", LANGUAGES)
            cta = c1.selectbox("Call-to-action preference", CTA_OPTIONS)
            n = c2.slider("Number of variants", 3, 5, 3)
        comp_mode = st.radio("Competitor data", ["Use saved competitor data", "Scrape these URLs now", "Don't use competitor data"], horizontal=True)
        urls = st.text_area("Competitor URLs (one per line, public pages only)", height=80, disabled=comp_mode != "Scrape these URLs now")
        submitted = st.form_submit_button("Generate optimised variants", type="primary", disabled=not settings.has_gemini)

    if submitted:
        try:
            inp = AdInput(product_name=product, brand_name=brand, industry=industry, product_description=desc,
                          original_ad=original, target_audience=audience, platform=platform, objective=objective,
                          tone=tone, language=language, cta_preference=cta, num_variants=n)
        except ValidationError as e:
            for err in e.errors():
                st.error(f"**{err['loc'][0].replace('_', ' ').title()}**: {err['msg']}")
        else:
            res = _run(inp, comp_mode, urls)
            if res:
                st.session_state["last_result"] = res

    res = st.session_state.get("last_result")
    if not res:
        return
    st.divider()
    st.markdown(f"### Results - experiment #{res['id']}")
    st.markdown(badge(f"Memory: {res['backend']}", "info") + " " + badge(f"History scope: {res['scope']}", "gray")
                + " " + badge("AI-generated - not measured performance", "warn"), unsafe_allow_html=True)
    st.markdown(f"**Diagnosis of the original ad.** {res['diagnosis']}")
    render_variants(res["variants"], res["variant_scores"])
    if res["original_scores"]:
        st.caption(evaluator.DISCLAIMER)
        score_charts(res["original_scores"], res["variant_scores"])
        st.dataframe(evaluator.comparison_frame(res["original_scores"], res["variant_scores"]), width="stretch", hide_index=True)
    st.info("Real CTR/conversion improvements can only be established by an actual A/B test. Log your measured results on the AI Evaluation page.")

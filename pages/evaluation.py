import pandas as pd
import streamlit as st

from modules import evaluator
from utils import services
from utils.ui import page_header, render_variants, score_charts, source_badge


def render() -> None:
    page_header("AI Evaluation", "AI-assisted quality scoring, and a place to log what REALLY happened.")
    mem = services.get_memory()
    exps = mem.list_experiments(limit=100)
    if exps.empty:
        st.info("No experiments yet. Generate variants first.")
        return
    labels = {int(r.id): f"#{r.id} - {r.brand} / {r.platform} - {r.created_at[:10]}" for r in exps.itertuples()}
    default = st.session_state.get("last_result", {}).get("id", int(exps.iloc[0]["id"]))
    ids = list(labels)
    eid = st.selectbox("Experiment", ids, index=ids.index(default) if default in ids else 0, format_func=labels.get)
    e = mem.get_experiment(eid)

    st.markdown(f"**Original ad:** {e['original_ad']}")
    scored = [v["scores"] for v in e["variants"]]
    if e["original_scores"] and all(scored):
        st.caption(evaluator.DISCLAIMER)
        score_charts(e["original_scores"], scored)
        st.dataframe(evaluator.comparison_frame(e["original_scores"], scored), width="stretch", hide_index=True)
        for i, v in enumerate(scored):
            st.caption(f"Variant {i + 1}: {v['rationale']}")
    else:
        st.warning("This experiment has no AI scores (evaluation failed at generation time).")
    with st.expander("View variants"):
        render_variants([v["variant"] for v in e["variants"]], scored)

    st.divider()
    st.markdown("### Log real A/B test results")
    st.caption("Enter numbers measured on the ad platform. These are stored as ACTUAL_RESULT and kept separate from AI predictions.")
    with st.form("actual"):
        opts = {"Original ad": -1, **{f"Variant {i + 1}": i for i in range(len(e["variants"]))}}
        which = st.selectbox("Ad", list(opts))
        c = st.columns(3)
        imp = c[0].number_input("Impressions", min_value=0, step=1000)
        clk = c[1].number_input("Clicks", min_value=0, step=10)
        conv = c[2].number_input("Conversions", min_value=0, step=1)
        note = st.text_input("Note (test dates, budget, audience)")
        if st.form_submit_button("Save real result", type="primary"):
            try:
                r = mem.add_actual_result(eid, opts[which], int(imp), int(clk), int(conv), note)
                st.success(f"Saved. CTR {r['ctr']}%, conversion rate {r['conversion_rate']}%.")
                st.rerun()
            except ValueError as err:
                st.error(str(err))
    if e["actual_results"]:
        ar = pd.DataFrame(e["actual_results"])
        ar["ad"] = ar["variant_idx"].map(lambda i: "Original" if i < 0 else f"Variant {i + 1}")
        st.markdown(source_badge("ACTUAL_RESULT"), unsafe_allow_html=True)
        st.dataframe(ar[["ad", "impressions", "clicks", "conversions", "ctr", "conversion_rate", "note", "created_at"]],
                     width="stretch", hide_index=True)

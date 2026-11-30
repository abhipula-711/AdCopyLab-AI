import streamlit as st

from utils import services
from utils.ui import page_header, render_variants, source_badge


def render() -> None:
    page_header("Campaign History", "Search past experiments, decisions and real results.")
    mem = services.get_memory()
    tab1, tab2 = st.tabs(["Experiments", "Memory explorer"])

    with tab1:
        q = st.text_input("Search brand, product, platform, ad copy, variants, decisions", placeholder="e.g. PulseNorth")
        df = mem.list_experiments(q)
        if df.empty:
            st.info("No matching experiments." if q else "No experiments yet.")
        else:
            st.dataframe(df.drop(columns=["original_ad"]), width="stretch", hide_index=True)
            labels = {int(r.id): f"#{r.id} - {r.brand} / {r.platform}" for r in df.itertuples()}
            eid = st.selectbox("Open experiment", list(labels), format_func=labels.get)
            e = mem.get_experiment(eid)
            st.markdown(f"**Original ad:** {e['original_ad']}")
            st.markdown(f"**Diagnosis:** {e['diagnosis']}")
            st.caption(f"History scope used: {e['historical_scope']} | competitor sources: {', '.join(e['competitor_sources']) or 'none'}")
            render_variants([v["variant"] for v in e["variants"]], [v["scores"] for v in e["variants"]])
            with st.form("decision"):
                st.markdown("##### Optimisation decision")
                dec = st.text_input("Decision", value=e["decision"], placeholder="e.g. Adopt variant 2 for a 2-week test")
                notes = st.text_area("Notes", value=e["notes"])
                if st.form_submit_button("Save decision"):
                    mem.update_decision(eid, dec, notes)
                    st.success("Saved to memory.")
            if e["actual_results"]:
                st.markdown("##### Real results " + source_badge("ACTUAL_RESULT"), unsafe_allow_html=True)
                st.dataframe(e["actual_results"], width="stretch", hide_index=True)

    with tab2:
        st.caption("What the generator will 'remember' for a given query. Each item shows its provenance.")
        query = st.text_input("Recall query", placeholder="Instagram fitness benefit headlines")
        if query:
            r = mem.recall(query)
            st.markdown(f"Backend: **{r['backend']}**")
            for it in r["items"]:
                st.markdown(f"{source_badge(it['source_type'])} {it['text']}", unsafe_allow_html=True)
            if r["memento_text"]:
                st.markdown("**Memento semantic recall**")
                st.code(r["memento_text"], language=None)
            if not r["items"] and not r["memento_text"]:
                st.info("Nothing relevant remembered yet.")

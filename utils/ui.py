"""Shared UI helpers: CSS, cards, badges, Plotly theme, result rendering. All dynamic text is HTML-escaped."""
from __future__ import annotations

from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config.settings import ASSETS_DIR

COLORWAY = ["#3B82F6", "#0B1426", "#60A5FA", "#94A3B8", "#1D4ED8", "#93C5FD"]
SOURCE_BADGE = {"ACTUAL_RESULT": ("b-ok", "Actual result"), "AI_PREDICTION": ("b-warn", "AI-generated (not measured)"),
                "SYNTHETIC_SAMPLE": ("b-gray", "Synthetic sample"), "DECISION": ("b-info", "Decision"),
                "USER_NOTE": ("b-gray", "Note")}


def load_css() -> None:
    css = (ASSETS_DIR / "styles.css").read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def badge(text: str, kind: str = "info") -> str:
    return f'<span class="badge b-{kind}">{escape(text)}</span>'


def source_badge(source_type: str) -> str:
    cls, label = SOURCE_BADGE.get(source_type, ("b-gray", source_type))
    return f'<span class="badge {cls}">{escape(label)}</span>'


def page_header(title: str, subtitle: str = "") -> None:
    st.markdown(f'<div class="ph"><h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>', unsafe_allow_html=True)


def notice(text: str, warn: bool = False) -> None:
    st.markdown(f'<div class="notice{" warn" if warn else ""}">{text}</div>', unsafe_allow_html=True)


def kpi(label: str, value: str, sub: str = "") -> None:
    st.markdown(f'<div class="card kpi"><div class="label">{escape(label)}</div><div class="value">{escape(str(value))}</div>'
                f'<div class="sub">{escape(sub)}</div></div>', unsafe_allow_html=True)


def style_fig(fig: go.Figure, height: int = 320) -> go.Figure:
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=40, b=10), colorway=COLORWAY, paper_bgcolor="white",
                      plot_bgcolor="white", font=dict(family="Inter, sans-serif", size=12, color="#0F172A"),
                      title=dict(font=dict(size=14)), legend=dict(orientation="h", y=-0.2))
    fig.update_xaxes(gridcolor="#EEF1F6", zeroline=False)
    fig.update_yaxes(gridcolor="#EEF1F6", zeroline=False)
    return fig


def show_fig(fig: go.Figure, height: int = 320) -> None:
    st.plotly_chart(style_fig(fig, height), width="stretch")


def synthetic_notice(df: pd.DataFrame) -> None:
    if not df.empty and df["is_synthetic"].all():
        notice("<b>Demo data.</b> The historical campaigns shown are <b>synthetic</b> (generated for demonstration, fictional brands). "
               "Upload your own campaign export on the Historical Campaign Analysis page to analyse real results.")


def _li(items: list[str]) -> str:
    return "".join(f"<li>{escape(i)}</li>" for i in items) if items else "<li><i>none cited</i></li>"


def render_variants(variants: list[dict], scores: list[dict | None] | None = None) -> None:
    for i, v in enumerate(variants):
        sc = scores[i] if scores and i < len(scores) else None
        overall_txt = f"AI quality score {sc['overall']}/100" if sc else ""
        score = badge(overall_txt, "info") if sc else badge("not scored", "gray")
        warn = "".join(f'<div>{badge("Length", "warn")} {escape(w)}</div>' for w in v.get("length_warnings", []))
        st.markdown(
            f'<div class="card vcard"><div style="display:flex;justify-content:space-between;align-items:center">'
            f'<span class="badge b-gray">Variant {i + 1}</span>{score}</div>'
            f'<h4>{escape(v["headline"])}</h4><div class="txt">{escape(v["primary_text"])}</div>'
            f'<div class="txt" style="color:#64748B">{escape(v["description"])}</div>'
            f'<span class="cta">{escape(v["call_to_action"])}</span>{warn}'
            f'<div class="meta"><b>Audience:</b> {escape(v["target_audience"])}<br><b>Strategy:</b> {escape(v["messaging_strategy"])}<br>'
            f'<b>Why it may be better:</b> {escape(v["reason_for_improvement"])}</div>'
            f'<div class="meta"><b>Historical insights used</b><ul>{_li(v.get("historical_insights_used", []))}</ul>'
            f'<b>Competitor insights used</b><ul>{_li(v.get("competitor_insights_used", []))}</ul></div></div>',
            unsafe_allow_html=True)


def score_charts(original: dict, scored: list[dict]) -> None:
    from modules.evaluator import CRITERIA, LABELS
    cats = [LABELS[c] for c in CRITERIA]
    best_i = max(range(len(scored)), key=lambda i: scored[i]["overall"])
    radar = go.Figure()
    for name, s in (("Original", original), (f"Variant {best_i + 1} (top AI score)", scored[best_i])):
        radar.add_trace(go.Scatterpolar(r=[s[c] for c in CRITERIA] + [s[CRITERIA[0]]], theta=cats + [cats[0]], name=name, fill="toself", opacity=.55))
    radar.update_layout(polar=dict(radialaxis=dict(range=[0, 100])), title="AI-assisted quality profile")
    bar = go.Figure(go.Bar(x=["Original"] + [f"V{i + 1}" for i in range(len(scored))],
                           y=[original["overall"]] + [s["overall"] for s in scored],
                           marker_color=["#94A3B8"] + ["#3B82F6"] * len(scored)))
    bar.update_layout(title="Overall AI-assisted score (not real performance)", yaxis=dict(range=[0, 100]))
    c1, c2 = st.columns(2)
    with c1: show_fig(radar, 360)
    with c2: show_fig(bar, 360)

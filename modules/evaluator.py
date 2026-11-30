"""AI-assisted quality scoring. These are NOT performance metrics - no real audience saw these ads."""
from __future__ import annotations

import pandas as pd
from pydantic import BaseModel

from modules.gemini_engine import GeminiEngine
from utils.helpers import get_logger
from utils.validators import AdInput

log = get_logger("evaluator")
DISCLAIMER = "AI-assisted quality scores (0-100) from a language-model review. They are NOT measured CTR or conversion results."
CRITERIA = ["clarity", "audience_relevance", "value_proposition", "emotional_appeal", "cta_effectiveness",
            "brand_alignment", "originality"]
LABELS = {"clarity": "Message clarity", "audience_relevance": "Audience relevance", "value_proposition": "Value proposition",
          "emotional_appeal": "Emotional appeal", "cta_effectiveness": "CTA effectiveness",
          "brand_alignment": "Brand alignment", "originality": "Originality"}
WEIGHTS = {"clarity": .17, "audience_relevance": .17, "value_proposition": .17, "emotional_appeal": .12,
           "cta_effectiveness": .15, "brand_alignment": .12, "originality": .10}


class ItemScore(BaseModel):
    label: str
    clarity: int
    audience_relevance: int
    value_proposition: int
    emotional_appeal: int
    cta_effectiveness: int
    brand_alignment: int
    originality: int
    rationale: str


class EvaluationResult(BaseModel):
    items: list[ItemScore]


def overall(scores: dict) -> float:
    return round(sum(scores[c] * WEIGHTS[c] for c in CRITERIA), 1)


def _clamp(x: int) -> int:
    return max(0, min(100, int(x)))


def _fmt(label: str, a: dict) -> str:
    return (f"[{label}]\nHeadline: {a.get('headline', '')}\nText: {a.get('primary_text', '')}\n"
            f"Description: {a.get('description', '')}\nCTA: {a.get('call_to_action', '')}")


def evaluate(engine: GeminiEngine, inp: AdInput, variants: list[dict]) -> tuple[dict, list[dict]]:
    """One call scores original + all variants together so the scale is consistent."""
    original = {"headline": "(original)", "primary_text": inp.original_ad, "description": "", "call_to_action": inp.cta_preference}
    labels = ["ORIGINAL"] + [f"VARIANT {i + 1}" for i in range(len(variants))]
    blocks = "\n\n".join(_fmt(l, a) for l, a in zip(labels, [original, *variants]))
    prompt = f"""Score each advertisement from 0 to 100 on: {', '.join(CRITERIA)}.
Be a strict, calibrated reviewer: use the full range, do not give everything 85+, and note real weaknesses.
Context: brand {inp.brand_name}, product {inp.product_name}, audience {inp.target_audience}, platform {inp.platform},
objective {inp.objective}, tone {inp.tone}, language {inp.language}.
Product facts: {inp.product_description}
Return one item per ad using exactly these labels: {labels}. 'rationale' = 1-2 sentences naming the main strength and weakness.

{blocks}"""
    res = engine.generate_structured(prompt, EvaluationResult,
                                     system="You are an impartial advertising reviewer. You score copy quality only; you cannot know real performance.",
                                     temperature=0.2)
    by_label = {i.label.strip().upper(): i for i in res.items}
    out = []
    for l in labels:
        it = by_label.get(l)
        if it is None:
            raise ValueError(f"Evaluator did not return a score for {l}.")
        d = {c: _clamp(getattr(it, c)) for c in CRITERIA}
        d["overall"], d["rationale"] = overall(d), it.rationale
        out.append(d)
    return out[0], out[1:]


def comparison_frame(original: dict, scored: list[dict]) -> pd.DataFrame:
    rows = [{"Ad": "Original", **{LABELS[c]: original[c] for c in CRITERIA}, "Overall (AI)": original["overall"], "Δ vs original": 0.0}]
    for i, s in enumerate(scored):
        rows.append({"Ad": f"Variant {i + 1}", **{LABELS[c]: s[c] for c in CRITERIA}, "Overall (AI)": s["overall"],
                     "Δ vs original": round(s["overall"] - original["overall"], 1)})
    return pd.DataFrame(rows)

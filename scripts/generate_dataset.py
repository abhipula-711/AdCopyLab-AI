"""Generate the SYNTHETIC historical campaign dataset.  Run: python scripts/generate_dataset.py

All brands are fictional (any resemblance to real brands is coincidental). Every row is
flagged is_synthetic=True / data_source=SYNTHETIC_SAMPLE. Headline style is NOT stored:
the analyzer infers it from the text, exactly as it would for real exports.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config.settings import DATA_DIR, PLATFORMS  # noqa: E402
from modules.data_processor import process_historical  # noqa: E402

N_ROWS, SEED = 240, 42

CATALOG = [
    dict(category="Fitness Wearables", brand="PulseNorth", product="PulseBand 3 tracker",
         benefits=["track every workout effortlessly", "see your recovery in real time", "reach your fitness goals"],
         features=["7-day battery and heart-rate tracking", "waterproof design with sleep insights"],
         audiences=["Fitness beginners 22-35", "Busy professionals 28-45", "Runners and cyclists 25-40"],
         ctas=["Shop Now", "Learn More", "Get Offer"], cvr=4.5),
    dict(category="Meal Delivery", brand="BrightBite", product="weekly meal kits",
         benefits=["eat well on busy weeknights", "cook dinner in twenty minutes", "enjoy fresh meals at home"],
         features=["chef-designed recipes and pre-portioned ingredients", "40 weekly menu options"],
         audiences=["Young families 28-42", "Working professionals 25-40", "Health-conscious adults 30-50"],
         ctas=["Get Offer", "Sign Up", "Learn More"], cvr=5.5),
    dict(category="Home Decor", brand="NestWell", product="modular living room furniture",
         benefits=["make your space feel like home", "furnish a small apartment smartly", "create a calmer living room"],
         features=["modular sofas in 40 fabrics", "free design consultation with every set"],
         audiences=["First-time home buyers 26-38", "Renters in cities 22-35"],
         ctas=["Shop Now", "Learn More"], cvr=2.8),
    dict(category="Personal Finance", brand="LedgerLeaf", product="budgeting app",
         benefits=["finally understand where your money goes", "build savings without the stress", "stay on top of every expense"],
         features=["automatic expense categories and goal tracking", "bank-level encryption and weekly reports"],
         audiences=["Young professionals 22-32", "Freelancers 25-45"],
         ctas=["Sign Up", "Start Free Trial", "Download"], cvr=6.0),
    dict(category="Pet Supplies", brand="PawPantry", product="fresh pet food",
         benefits=["keep your dog healthier and happier", "feed your cat better meals", "enjoy mealtime with your pet"],
         features=["vet-formulated recipes with real ingredients", "flexible monthly delivery"],
         audiences=["Dog owners 25-45", "Cat owners 24-40"],
         ctas=["Shop Now", "Get Offer", "Subscribe"], cvr=5.0),
    dict(category="Coffee Subscription", brand="Tidewell Roasters", product="coffee subscription",
         benefits=["enjoy cafe-quality coffee at home", "wake up to better mornings", "discover your favourite roast"],
         features=["small-batch roasts delivered every two weeks", "single-origin beans picked by experts"],
         audiences=["Coffee enthusiasts 24-40", "Office workers 25-45"],
         ctas=["Subscribe", "Shop Now", "Get Offer"], cvr=4.0),
    dict(category="Online Education", brand="SkyLearn", product="online data courses",
         benefits=["learn data skills at your own pace", "move into a better career", "finally master spreadsheets and SQL"],
         features=["project-based lessons and mentor feedback", "certificates employers recognise"],
         audiences=["Career switchers 24-36", "Recent graduates 21-26"],
         ctas=["Start Free Trial", "Sign Up", "Learn More"], cvr=3.5),
    dict(category="B2B Software", brand="FlowDesk", product="project management software",
         benefits=["run projects without chasing updates", "keep every team on the same page", "ship work on time"],
         features=["timeline views and automated status reports", "integrations with 50 common tools"],
         audiences=["Operations managers 30-50", "Startup founders 25-45", "Marketing teams 25-40"],
         ctas=["Book a Demo", "Start Free Trial", "Learn More"], cvr=2.2),
    dict(category="Skincare", brand="GlowLab", product="daily skincare range",
         benefits=["get calmer clearer skin", "feel confident in your skin", "enjoy a simpler routine"],
         features=["dermatologist-tested formulas with 3 steps", "fragrance-free and vegan ingredients"],
         audiences=["Skincare beginners 20-32", "Sensitive-skin adults 25-45"],
         ctas=["Shop Now", "Get Offer", "Learn More"], cvr=3.8),
    dict(category="Outdoor Gear", brand="TrailMate", product="lightweight hiking backpacks",
         benefits=["hike further with less strain", "carry everything without the weight", "enjoy every trail"],
         features=["900g frame with weatherproof fabric", "ventilated back panel and 40L capacity"],
         audiences=["Weekend hikers 25-45", "Travel backpackers 22-35"],
         ctas=["Shop Now", "Learn More"], cvr=3.2),
]

HEADLINES = {
    "benefit": ["Finally, {benefit}", "Get ready to {benefit}", "{Benefit} - without the hassle"],
    "question": ["Ready to {benefit}?", "Still struggling to {benefit}?", "What if you could {benefit}?"],
    "urgency": ["Last chance to {benefit}", "Ends tonight: {benefit}", "Hurry - {benefit} before it sells out"],
    "discount": ["Save {pct}% on {product}", "{pct}% off {product} this week", "Big deal: {pct}% off {product}"],
    "social_proof": ["Join {n},000+ customers who {benefit}", "Rated 4.{r} by {n}k+ happy users", "Trusted by {n},000+ people to {benefit}"],
    "feature_led": ["Meet {product}: {feature}", "{Feature} in one {product}", "{Product} with {feature}"],
}
BASE_CTR = {"Instagram": 1.1, "Facebook": 0.9, "Google Ads": 3.2, "LinkedIn": 0.55, "YouTube": 0.7}
STYLE_MULT = {"benefit": 1.25, "social_proof": 1.15, "question": 1.0, "discount": 1.1, "urgency": 0.9, "feature_led": 0.8}
PLATFORM_STYLE = {("LinkedIn", "discount"): 0.7, ("LinkedIn", "social_proof"): 1.3, ("LinkedIn", "feature_led"): 1.2,
                  ("Instagram", "question"): 1.15, ("Instagram", "feature_led"): 0.8, ("Google Ads", "urgency"): 1.1,
                  ("Google Ads", "discount"): 1.2, ("YouTube", "benefit"): 1.15, ("Facebook", "social_proof"): 1.2}
CTA_CTR = {"Shop Now": 1.05, "Learn More": 0.9, "Sign Up": 1.0, "Start Free Trial": 1.1, "Book a Demo": 0.85,
           "Get Offer": 1.15, "Download": 1.0, "Subscribe": 0.95}


def _headline(rng, style: str, c: dict) -> tuple[str, str]:
    benefit, feature = rng.choice(c["benefits"]), rng.choice(c["features"])
    tpl = rng.choice(HEADLINES[style])
    h = tpl.format(benefit=benefit, Benefit=benefit.capitalize(), product=c["product"], Product=c["product"].capitalize(),
                   feature=feature, Feature=feature.capitalize(), pct=int(rng.choice([10, 15, 20, 25, 30])),
                   n=int(rng.integers(2, 60)), r=int(rng.integers(6, 10)))
    body = f"{c['brand']} {c['product']}: {feature}. Designed for people who want to {benefit}."
    return h, body


def generate(n: int = N_ROWS, seed: int = SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows, seen = [], set()
    dates = pd.date_range("2025-01-01", "2026-10-31", freq="D")
    while len(rows) < n:
        c = CATALOG[rng.integers(len(CATALOG))]
        platform = str(rng.choice(PLATFORMS))
        style = str(rng.choice(list(HEADLINES), p=[.2, .15, .13, .17, .15, .2]))
        audience, cta = str(rng.choice(c["audiences"])), str(rng.choice(c["ctas"]))
        headline, body = _headline(rng, style, c)
        key = (c["brand"], platform, headline, audience, cta)
        if key in seen:
            continue
        seen.add(key)
        date = pd.Timestamp(rng.choice(dates))
        months = (date.year - 2025) * 12 + date.month
        ctr = (BASE_CTR[platform] * STYLE_MULT[style] * PLATFORM_STYLE.get((platform, style), 1.0) * CTA_CTR[cta]
               * rng.lognormal(0, 0.28) * (1 + 0.008 * months)) / 100
        impressions = int(np.clip(rng.lognormal(10.9, 0.9), 800, 1_500_000))
        clicks = int(rng.binomial(impressions, min(ctr, 0.2)))
        cvr = c["cvr"] * (1.15 if style in ("discount", "benefit") else 1.0) * (1.1 if cta == "Start Free Trial" else 1.0) \
            * rng.lognormal(0, 0.25) / 100
        conversions = int(rng.binomial(clicks, min(cvr, 0.6))) if clicks else 0
        rows.append(dict(
            ad_id=f"SYN-{len(rows) + 1:04d}", brand=c["brand"], product=c["product"], category=c["category"],
            platform=platform, target_audience=audience, headline=headline, original_ad=f"{headline}\n{body}",
            cta=cta, impressions=impressions, clicks=clicks, conversions=conversions,
            campaign_date=date.date().isoformat(), is_synthetic=True, data_source="SYNTHETIC_SAMPLE"))
    df, _ = process_historical(pd.DataFrame(rows))
    return df.drop(columns=["headline_style"])  # style is inferred, never stored


if __name__ == "__main__":
    DATA_DIR.mkdir(exist_ok=True)
    out = generate()
    out.to_csv(DATA_DIR / "historical_ads.csv", index=False)
    print(f"Wrote {len(out)} SYNTHETIC records -> data/historical_ads.csv")
    print(out["performance_category"].value_counts().to_string())

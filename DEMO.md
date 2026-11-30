# Live demo script (≈8 minutes)
0. Before: `streamlit run app.py`; Settings page shows Gemini ✔ Firecrawl ✔ Memento active. Pre-scrape 2–3 competitor pages the night before (credits/time).
1. **Dashboard** — KPIs, trend, platform & style charts. Point out the *synthetic demo data* banner.
2. **Historical Campaign Analysis** — filter Instagram; show style/CTA/audience insights and the "correlation, not cause" note.
3. **Competitor Intelligence** — show stored messaging with source URLs; (optional) collect one new URL live.
4. **Ad Copy Generator** — enter: Product *PulseBand 3*, Brand *PulseNorth*, Industry *Fitness Wearables*, Audience *Busy professionals 28-45*,
   Platform *Instagram*, Original *"Buy the PulseBand 3 tracker today. It is good."* → watch the 7 pipeline steps → variants, reasons, insights used, AI scores.
5. **AI Evaluation** — radar + comparison table; stress the "AI-assisted, not real performance" label; log a (clearly illustrative) real result.
6. **Campaign History** — search "PulseNorth"; open experiment; save a decision; use *Memory explorer* to show provenance badges.
7. Re-run the generator with a similar product: show the recalled memory in the prompt context (Memory badge: sqlite+memento).
**If Gemini rate-limits mid-demo:** wait 60 s or switch `GEMINI_MODEL`; have a pre-generated experiment in History as backup.

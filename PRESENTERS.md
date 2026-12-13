# Presenter guide — GSM Radio Planning (RT5, Mini-project 2)

Deck: `Presentation_GSM_Planning_RT5.pptx` — 21 slides in 4 parts of ~4–5 min each (~18 min total). Each part is a PowerPoint section. Figures match the current `params.json`.

To regenerate the deck with your names (after any parameter change):

```bash
.venv/bin/python make_presentation.py --presenters "Alice,Bob,Chloe,David"
```

Concepts, formulas, code pointers and likely jury questions for each part are in that part's README.

---

## Part 1 — Introduction & Tool · Presenter 1 · slides 1–7 · ~4 min

- Three questions: how big is a cell (R ≈ 9.0 km), which reuse pattern meets SIR ≥ 17 dB, and how many subscribers can we serve.
- Four-step cycle: params.json → back_end.py → front_end.py → validation.
- The mobile at 23 dBm (not the 43 dBm BTS) sizes the link. We have 124 channels at 900 MHz.
- One back end feeds the web UI, the PNG export and this deck. No number is typed by hand.

Hand-over: "I will now hand over to Presenter 2, who will walk you through the radio models behind these numbers."
README: [docs/parts/PART1_Introduction_and_Tool.md](docs/parts/PART1_Introduction_and_Tool.md)

## Part 2 — Radio Models · Presenter 2 · slides 8–11 · ~5 min

- MAPL = 125.0 dB (uplink-limited). PL(d₀) = 91.53 dB (free space), and n = 3.5 gives **R = 9.04 km**.
- N = 7: D = 41.43 km and SIR = **15.36 dB**, below the 17 dB threshold, so N = 7 is **non-compliant**.
- 124 = 7 × 17 + 5. Interleaved allocation spreads a cell's channels apart.

Hand-over: "With the models in place, Presenter 3 will now show you the results for the different cluster sizes."
README: [docs/parts/PART2_Radio_Models.md](docs/parts/PART2_Radio_Models.md)

## Part 3 — Results · Presenter 3 · slides 12–16 · ~4–5 min

- The radius is the same for every N (9.04 km, 4,247 subscribers per cell). Only the trade-off between SIR and channels changes.
- N = 3: 8.9 dB. N = 7: 15.4 dB. **N = 9: 17.3 dB, compliant**, with 13.8 channels per cell.
- The 7×7 plans confirm the co-channel distances: 41.43 km for N = 7 and 46.98 km for N = 9.
- The smallest compliant cluster is N = 9. Sectorisation would add about 4.8 dB.

Hand-over: "Presenter 4 will now look at how traffic and the environment change the picture, and conclude with our recommendation."
README: [docs/parts/PART3_Results.md](docs/parts/PART3_Results.md)

## Part 4 — Analysis & Recommendation · Presenter 4 · slides 17–21 · ~5 min

- The network is capacity-limited: 425 active users per cell for 13 channels. Coverage needs 5 sites; capacity needs **154 sites**.
- Urban areas need more sites (9) but get the best SIR (18.7 dB). Rural areas need only 3 sites but get 12.1 dB.
- Limitations: no fading margin, first-tier interferers only, no Erlang B, TDMA slots ignored.
- Recommendation: adopt **N = 9**, densify the network, sectorise (≈ 22.0 dB), size with Erlang B, and validate with drive tests.

Closing: "Thank you for your attention — we are happy to take your questions."
README: [docs/parts/PART4_Analysis_and_Recommendation.md](docs/parts/PART4_Analysis_and_Recommendation.md)

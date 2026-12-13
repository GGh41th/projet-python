# Part 4 — Analysis & Recommendation

**Slides 17–21 · ~5 min** · Part 4 divider, Impact of Subscriber Density, Impact of the Environment, Critical Analysis & Limitations, Conclusion & Recommendation.

You step back from the formulas and answer the management question: **is the network viable, what limits it, and what do we recommend?** Numbers below use the recommended cluster N = 9 unless stated.

## 1. Impact of subscriber density (slide 18)

Per cell (R = 9.04 km, 212.4 km²):

| Quantity | Calculation | Value |
|---|---|---|
| Subscribers | 212.4 km² × 20 subs/km² | 4,247 |
| Active at the same time | 4,247 × 0.10 | **425** |
| Channels available (N = 9) | 124 / 9 → guaranteed | **13** |

425 users for 13 channels → demand is ~33× the capacity. **The network is capacity-limited, not coverage-limited.**

What the density chart shows: active users per cell rise linearly with density; the horizontal lines are the channels per cell for N = 3, 7, 9. Where they cross = maximum supportable density: **1.93 (N = 3), 0.80 (N = 7), 0.61 (N = 9) subs/km²** — far below the 20 subs/km² we have.

Consequence for the 1,000 km² zone:
- **Coverage** alone: ⌈1000 / 212.4⌉ = **5 sites**.
- **Capacity**: cells must shrink to R ≈ **1.58 km** → **154 sites** (N = 9).

Message: more subscribers ⇒ more channels needed per km² ⇒ smaller cells (more sites), more spectrum, or more efficient use of each channel.

## 2. Impact of the environment (slide 19)

Same link budget (MAPL 125 dB), only the exponent n changes:

| Environment | n | R (km) | Cell area (km²) | Sites for coverage | SIR at N = 7 |
|---|---|---|---|---|---|
| Urban | 4.0 | 6.87 | 122.5 | 9 | 18.66 dB ✓ |
| Suburban | 3.5 | 9.04 | 212.4 | 5 | 15.36 dB ✗ |
| Rural | 3.0 | 13.05 | 442.4 | 3 | 12.05 dB ✗ |

Two effects, in opposite directions:
- **Higher n (urban) → smaller cells → more sites** for the same area.
- **Higher n → better SIR**: distant interferers fade faster, so urban areas can use a smaller cluster (N = 7 passes in urban).
- Capacity sites (118 at N = 7) do not depend on n — traffic, not propagation, drives them.

## 3. Critical analysis / limitations (slide 20)

Be honest — the jury expects it:
- **Propagation:** log-distance with a single n; no shadowing/fading margin (typically 5–10 dB would shrink R); perfect hexagons, flat terrain; fixed 2 dB antenna gain.
- **Interference:** first ring of 6 interferers only; no adjacent-channel interference; single uplink-limited budget for both directions.
- **Traffic:** "1 channel = 1 active user"; no Erlang B (blocking probability); GSM's 8 TDMA timeslots per carrier ignored; uniform density over the zone.

## 4. Conclusion & recommendation (slide 21)

- **Adopt N = 9** — smallest cluster meeting SIR ≥ 17 dB (17.27 dB).
- **Capacity is the real constraint:** 425 active users vs 13 channels → densify towards ~154 sites (R ≈ 1.58 km), and/or:
  - **sectorise** (3 × 120°: ≈ 22.0 dB at N = 9, enough headroom to go back to N = 7 and gain channels),
  - use the **8 timeslots** per GSM carrier and dimension with **Erlang B** at a target blocking (e.g. 2 %),
  - obtain more spectrum.
- **Validate** with measurements / drive tests and a digital terrain model before deployment.

## 5. Likely questions

- *Why capacity-limited?* 10 % of 4,247 subscribers = 425 simultaneous users vs 13 channels. Coverage needs only 5 sites.
- *With 8 timeslots per carrier?* If a "channel" is a 200 kHz carrier: 13 × 8 = 104 calls per cell — still below 425. Erlang B lowers the requirement compared with "one channel per active user", but not by a factor of 4.
- *Would a fading margin change the conclusion?* It would shrink R and add coverage sites; capacity would still dominate.
- *Why does urban have better SIR but more sites?* The same n that kills our own signal faster also kills the interferers' signal faster.
- *What's the first thing you would do next?* Sectorise and re-check N = 7, then size with Erlang B using real traffic in Erlangs.

## Closing

"Thank you for your attention — we are happy to take your questions."

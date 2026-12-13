# Part 3 — Results

**Slides 12–16 · ~4–5 min** · Part 3 divider, Cluster Comparison, 7×7 Cell Plan N = 7, 7×7 Cell Plan N = 9, Validation SIR ≥ 17 dB.

You present **the numbers the assignment asked for**, show the cell plans, and decide which cluster passes the SIR test. Formulas were explained in Part 2 — refer to them, don't re-derive them.

## 1. Comparison table (slide 13) — the table required by the brief

| Cluster N | R (km) | D (km) | SIR (dB) | Channels / cell | Subscribers / cell | SIR ≥ 17 dB |
|---|---|---|---|---|---|---|
| 3 | 9.04 | 27.12 | 8.92 | 41.33 | 4,247 | ✗ |
| 7 | 9.04 | 41.43 | 15.36 | 17.71 | 4,247 | ✗ |
| **9** | 9.04 | 46.98 | **17.27** | 13.78 | 4,247 | **✓** |

How to read it:
- **R and subscribers/cell are the same for every N** — they come from the link budget and traffic, not from reuse.
- **Going up in N:** D grows (√3N), so SIR improves; but the 124 channels are shared among more groups, so each cell gets fewer.
- **N = 9 is the smallest cluster that meets 17 dB** (margin +0.27 dB). Choosing the *smallest* compliant N keeps the most channels per cell.

For context (Comparison tab of the tool): N = 4 → 11.10 dB, N = 12 → 19.45 dB, N = 13 → 20.06 dB.

## 2. Cell plans (slides 14–15)

Both are 7 × 7 grids (49 cells), as required.

What to point at on the figure:
- **Colours / labels G1…GN** = frequency groups; each cell also shows its number of channels ("18 ch.").
- **Black outline** = the reference cluster: N adjacent cells using all N groups once.
- **Red arrow** = distance to the nearest co-channel cell = D (41.43 km for N = 7, 46.98 km for N = 9).
- **Right-hand legend** = the exact channel list of every group (e.g. G1 = 1, 8, 15, …, 120 for N = 7 interleaved).
- Footer: nearest co-channel distance **measured on the map** equals D → the allocation never places the same group too close.

N = 7 is shown because it is the value in `params.json`; N = 9 because it is the compliant one.

Generate a plan yourself: in the UI, choose N and press **Export PNG** (file in `exports/`), or see `exports/presentation/cell_plan_N7.png` / `cell_plan_N9.png`.

## 3. Validation (slide 16)

Bar chart: SIR for N = 3, 4, 7, 9, 12, 13 with the 17 dB threshold line; red bars fail, green pass. **Verdict: N = 7 fails (15.36 dB), N = 9 passes (17.27 dB).**

If a cluster fails, the brief asks us to discuss solutions:

| Option | Effect | Cost |
|---|---|---|
| Increase N (7 → 9) | SIR 15.36 → 17.27 dB | 17.7 → 13.8 channels per cell |
| Sectorisation (3 × 120°) | 2 interferers instead of 6 → +4.8 dB (N = 7 → ≈ 20.1 dB, N = 9 → ≈ 22.0 dB) | 3 antennas per site, channels split per sector |
| Directional antennas / tilt, power control | less interference received | engineering effort |
| Different environment (higher n) | interferers attenuated more | not something we choose |
| Reduce R | **does not improve SIR** (D/R fixed by N) — useful for capacity only | more sites |

## 4. Likely questions

- *Why not N = 12 for extra margin?* It costs channels (10.3 vs 13.8 per cell) for SIR we don't need; the smallest compliant N maximises capacity.
- *Isn't the measured map distance just D again?* Yes, by construction — it is a check that the group layout is correct (co-channel cells never closer than D).
- *Why is the margin for N = 9 so small (+0.27 dB)?* It is; a real deployment would add sectorisation or a fading margin. Part 4 covers the limits.
- *Why are some groups 18 and others 17 channels?* 124 is not divisible by 7 (or 9); leftovers go to the first groups.

## Hand-over

"Presenter 4 will now look at how traffic and the environment change the picture, and conclude with our recommendation."

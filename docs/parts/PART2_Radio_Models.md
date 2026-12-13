# Part 2 — Radio Models

**Slides 8–11 · ~5 min** · Part 2 divider, Model 1 — Link Budget, Model 2 — Frequency Reuse & SIR, Frequency Allocation.

You explain **the physics and the formulas** (assignment §4.1–§4.5) and give the numbers they produce. Part 3 then compares results across cluster sizes.

## 1. Link budget → cell radius (slide 9, §4.1)

**Idea:** a mobile at the cell edge must still be heard. The *maximum allowable path loss* (MAPL) is how many dB the signal may lose between transmitter and receiver.

**Step 1 — weakest link.** Uplink and downlink must both work, so we use the weaker transmitter:

$$P_{TX} = \min(P_{BTS}, P_{MS}) = \min(43, 23) = 23\ \text{dBm} \quad \text{(uplink, the mobile, is limiting)}$$

**Step 2 — MAPL.**

$$MAPL = P_{TX} - P_{sens} + G_{ant} = 23 - (-100) + 2 = 125.0\ \text{dB}$$

**Step 3 — propagation model (log-distance).** Loss grows with distance, faster when the exponent n is larger (more obstacles):

$$PL(d) = PL(d_0) + 10\,n\,\log_{10}(d/d_0)$$

The brief lets us choose PL(d₀). We compute it in **free space** (Friis) at d₀ = 1 km, f = 900 MHz:

$$PL(d_0) = 20\log_{10}(d_0) + 20\log_{10}(f) + 32.45 = 0 + 59.08 + 32.45 = 91.53\ \text{dB}$$

**Step 4 — solve PL(R) = MAPL.**

$$R = d_0 \cdot 10^{(MAPL - PL(d_0))/(10n)} = 10^{(125 - 91.53)/35} = 10^{0.956} = \mathbf{9.04\ km}$$

One cell covers a hexagon of area (3√3/2)·R² = **212.4 km²**.

Code: `back_end.link_budget`, `free_space_loss_db`, `cell_radius_km`, `hex_area_km2`. The chart on slide 9 shows PL(d) crossing the MAPL line at R.

## 2. Frequency reuse and SIR (slide 10, §4.2–§4.3)

**Idea:** there are only 124 channels, so the same channels are reused in distant cells. Cells are grouped into **clusters of N cells**; each cell of a cluster gets a different group of channels, and the pattern repeats. Cells with the same group are **co-channel** and interfere with each other.

**Valid cluster sizes:** hexagonal geometry only allows N = i² + i·j + j² → 3, 4, 7, 9, 12, 13… For N = 7, i = 2, j = 1.

**Reuse distance** (distance between co-channel cells):

$$q = D/R = \sqrt{3N} = \sqrt{21} = 4.58 \quad\Rightarrow\quad D = 9.04 \times 4.58 = \mathbf{41.43\ km}$$

**SIR** (only the 6 interferers of the first ring, as the brief says):

$$S/I = \tfrac{1}{6}\,q^{\,n} = \tfrac{1}{6} \times 4.58^{3.5} = 34.3 \;\Rightarrow\; 10\log_{10}(34.3) = \mathbf{15.36\ dB}$$

15.36 dB < 17 dB → **N = 7 is non-compliant** (margin −1.64 dB).

Key insights to say out loud:
- **SIR does not depend on R** — only on q (i.e. N) and n. Shrinking cells does not fix interference; a larger N does.
- **Larger N ⇒ better SIR but fewer channels per cell** (124/N). That trade-off is the heart of Part 3.

Code: `cluster_indices`, `reuse_ratio`, `sir_db`, `min_cluster_for_sir`.

## 3. Frequency allocation (slide 11, §4.5)

Split channels 1…124 into N = 7 groups as evenly as possible: 124 = 7 × 17 + 5, so the 5 leftover channels go to the **first** groups → G1–G5 have **18** channels, G6–G7 have **17** (never lost).

Two strategies (both implemented, switch in the UI):

| Strategy | Rule | Example G1 (N = 7) | Pros / cons |
|---|---|---|---|
| Contiguous | consecutive blocks | 1–18 | simple; adjacent channels inside one cell → adjacent-channel interference |
| **Interleaved** (our choice) | channel c → group ((c − 1) mod N) + 1 | 1, 8, 15, …, 120 | channels in a cell are ≥ 7 apart → less adjacent-channel interference |

Every cell of the map receives its group **and the exact list of channels** (not just a colour), as the brief requires. The map is built so that co-channel cells are **exactly D = 41.43 km apart** — the tool measures this on the map and shows ✓.

Code: `allocate_channels`, `format_channels`, `build_cell_map`.

## 4. Likely questions

- *Why free-space PL(d₀)?* The brief gives no measured value; Friis at 1 km is the standard anchor for log-distance. A fixed value can be entered instead (`PL_d0_dB`).
- *N = 7 is the textbook GSM cluster — why does it fail?* The textbook ~18.7 dB for N = 7 assumes n = 4. With n = 3.5 interferers are attenuated less → 15.36 dB.
- *Does the cell radius change the SIR?* No: D/R is fixed by N, so R cancels out.
- *Why only 6 interferers?* Assumption of the brief (first ring). The second ring would lower SIR by a few tenths of a dB.
- *Why is the uplink limiting?* The mobile transmits 20 dB less than the BTS; with the same sensitivity, the mobile's signal runs out first.

## Hand-over

"With the models in place, Presenter 3 will now show you the results for the different cluster sizes."

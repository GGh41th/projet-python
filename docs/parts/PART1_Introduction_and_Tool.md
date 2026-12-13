# Part 1 — Introduction & Tool

**Slides 1–7 · ~4 min** · Title, agenda, Part 1 divider, Objectives & Approach, Input Parameters, Tool Architecture, Web Interface.

You open the presentation. Your job: make the jury understand **what problem we solve, what goes in, and how the tool is built**. You don't explain formulas — Part 2 does that.

## 1. The project in one paragraph

We act as a radio-planning engineer for a GSM operator. Given the radio parameters (powers, sensitivity, number of channels, propagation), we must answer three questions:

1. **How big can a cell be?** → cell radius R (from the link budget).
2. **How often can we reuse the same frequencies?** → cluster size N, reuse distance D, and whether the signal-to-interference ratio (SIR) meets the 17 dB requirement.
3. **How many users can we serve?** → channels per cell vs. subscribers per cell.

We built a Python tool that computes all of this, draws a hexagonal cell map with a frequency group and exact channel list on every cell, and exports a labelled PNG. The deck is generated from the same code.

## 2. What the assignment asked for (§5) and where it is

| # | Requirement | Where |
|---|---|---|
| 1 | Read parameters from `params.json`, edit and save them | `back_end.load_params` / `save_params`; **Save** button (Ctrl+S) in the UI |
| 2 | Compute and display R, D, SIR, subscribers/cell, channels/cell | `back_end.compute`; KPI cards in the UI |
| 3 | Hexagonal cell plan, coloured by frequency group | `back_end.build_cell_map`; *Cell plan* tab |
| 4 | Allocate the N_f channels to the N groups, every cell gets its channel list | `back_end.allocate_channels`; *Frequencies* tab, cell inspector |
| 5 | Labelled PNG export (≥ 7×7 grid) | `figures.render_cell_plan`; **Export PNG** button → `exports/` |
| 6 | PowerPoint presentation | `make_presentation.py` → `Presentation_GSM_Planning_RT5.pptx` |

Optional improvements we also did (§6): comparison of several clusters (3, 4, 7, 9, 12, 13) and of urban / suburban / rural environments.

## 3. Input parameters (slide 5)

| Parameter | JSON key | Value | Meaning |
|---|---|---|---|
| BTS power | `P_BTS_dBm` | 43 dBm | Base-station transmit power (downlink) |
| Mobile power | `P_MS_dBm` | 23 dBm | Handset transmit power (uplink) — the weaker one, so it sizes the cell |
| Receiver sensitivity | `P_sens_dBm` | −100 dBm | Weakest signal a receiver can still decode |
| Channels | `N_f` | 124 | Channels in the allocated band (GSM-900 has 124 carriers) |
| Carrier frequency | `f_port_MHz` | 900 MHz | Used for the reference path loss |
| Cluster size | `N` | 7 | Cells per reuse pattern |
| Minimum SIR | `SIR_min_dB` | 17 dB | Interference threshold |
| Subscriber density | `Dst_ab` | 20 subs/km² | Traffic input |
| Activity rate | `T_act` | 0.10 | 10 % of subscribers active at the same time |
| Path-loss exponent | `Pathloss_exp` | 3.5 | Suburban environment |
| Reference distance | `d0_km` | 1 km | Anchor of the log-distance model |
| Antenna gain | — | 2 dB | Fixed by the brief (Tx + Rx) |

Extra settings we added: `PL_d0_dB` (empty = computed in free space), `allocation` (contiguous / interleaved), `grid_rows`/`grid_cols` (map size, ≥ 7), `zone_km2` (area to cover, 1,000 km², used to count sites).

Invalid values are rejected field by field (e.g. T_act = 1.5 → "must be between 0 and 1"; N = 5 → not a valid cluster size, because N must equal i² + i·j + j²).

## 4. Architecture (slide 6)

```mermaid
flowchart LR
  P[params.json] --> B[back_end.py<br/>all calculations]
  B --> F[front_end.py<br/>local web server + JSON API]
  F --> U[static/ web interface]
  B --> X[figures.py<br/>PNG export]
  B --> D[make_presentation.py<br/>PowerPoint]
```

Three points to make:
- **Single source of truth.** Every number — on screen, in the PNG, in the slides — comes from `back_end.py`. Nothing is typed by hand.
- **Testable core.** `back_end.py` has no graphics code; 16 unit tests check the formulas, the channel allocation and the map geometry (`tests/test_back_end.py`).
- **The interface does no maths.** Each change is sent to `/api/compute`, which calls `back_end.compute`.

## 5. The web interface (slide 7) — and a possible live demo

Start it: `.venv/bin/python front_end.py` → opens http://127.0.0.1:8000.

- **Left:** parameters grouped by topic, with units, help tooltips, sliders and presets (cluster chips marked green/red for SIR, Urban/Suburban/Rural buttons).
- **Top:** a verdict banner (SIR ✓/✗, co-channel distance ✓, capacity ✓/✗) with a one-click fix ("Apply N = 9"), then six key figures.
- **Tabs:** *Cell plan* (click a cell → its group, exact channels, co-channel cells and a circle of radius D), *Frequencies* (channel spectrum per group), *Comparison* (clusters, environments, density chart), *Calculation details* (each formula with the numbers substituted).

**30-second demo script** (optional): click chip N = 3 → banner turns red, SIR 8.92 dB; click **Apply N = 9** → SIR 17.27 dB passes; click the centre cell → show its 6 co-channel neighbours exactly D away; press **Export PNG**.

## 6. Likely questions

- *Why a web interface rather than a desktop GUI?* It runs in any browser, needs no extra library (Python standard-library server), and the same code serves the PNG and the slides.
- *How do you know the numbers are right?* The calculation core is separate from the interface and unit-tested; the slides are generated from it, so they can't drift. The *Calculation details* tab shows every step.
- *Can the parameters be changed?* Yes — in the UI (then **Save**) or directly in `params.json`; rerun `make_presentation.py` to regenerate the deck.

## Hand-over

"I will now hand over to Presenter 2, who will walk you through the radio models behind these numbers."

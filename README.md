# GSM Mobile Network Planning — Mini-project 2 (RT5)

Python radio-planning tool: link budget, cell radius, reuse distance, SIR (first tier),
capacity per cell, frequency allocation and an exportable hexagonal cell map.

## Installation

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt     # matplotlib (PNG export), python-pptx (presentation), reportlab (PDF report)
```

The server and the computations only use the standard library; matplotlib is only needed for PNG export.

## Usage

| Command | Effect |
|---|---|
| `.venv/bin/python front_end.py` | Starts the interface at http://127.0.0.1:8000 (the browser opens automatically) |
| `.venv/bin/python back_end.py` | Console summary + N = 3, 7, 9 comparison table from `params.json` |
| `.venv/bin/python make_presentation.py` | Builds `Presentation_GSM_Planning_RT5.pptx` from the computations |
| `.venv/bin/python make_report.py` | Builds the A4 study report `Report_GSM_Planning_RT5.pdf` from the computations |
| `.venv/bin/python -m unittest discover -s tests` | Back-end tests |

In the interface:

- every parameter change recomputes the results instantly; invalid values are flagged in the field;
- **Save** (Ctrl+S) writes `params.json`, **Revert** reloads the file, **Assignment values** restores the example from the brief;
- **Export PNG** (Ctrl+E) downloads the annotated plan and saves it to `exports/` as `cell_plan_N{N}_{rows}x{cols}_{allocation}.png`;
- *Cell plan* tab: hover = group and channels, click = co-channel cells, circle of radius D and the exact channel list;
- *Frequencies* tab: spectrum 1…N_f coloured by group (contiguous / interleaved);
- *Comparison* tab: cluster sizes N = 3, 4, 7, 9, 12, 13, urban / suburban / rural environments, impact of subscriber density; tables can be copied into Excel / PowerPoint;
- *Calculation details* tab: every formula with the numerical values substituted.

## Presentation (4 presenters)

The deck is split into four parts so that four people can present it; the split, timing and
hand-over cues are described in `PRESENTERS.md`. Each part has its own explainer (concepts,
formulas with numbers, code pointers, likely jury questions):

| Part | Slides | Explainer |
|---|---|---|
| 1 · Introduction & Tool | 1–7 | [docs/parts/PART1_Introduction_and_Tool.md](docs/parts/PART1_Introduction_and_Tool.md) |
| 2 · Radio Models | 8–11 | [docs/parts/PART2_Radio_Models.md](docs/parts/PART2_Radio_Models.md) |
| 3 · Results | 12–16 | [docs/parts/PART3_Results.md](docs/parts/PART3_Results.md) |
| 4 · Analysis & Recommendation | 17–21 | [docs/parts/PART4_Analysis_and_Recommendation.md](docs/parts/PART4_Analysis_and_Recommendation.md) |

Presenter names can be printed on the slides:

```bash
.venv/bin/python make_presentation.py --presenters "Name1,Name2,Name3,Name4"
```

## Study report (PDF)

`make_report.py` writes `Report_GSM_Planning_RT5.pdf` (about 20 A4 pages): executive summary,
requirement checklist, parameters and assumptions, design rationale and parameter sensitivity
(N as input vs. result, SIR thresholds, mobile power, GSM-900 band and Erlang B capacity, d₀),
tool architecture, every §4 model with its
values substituted, the N = 3, 7, 9 comparison table, 7×7 cell plans, SIR validation and
solutions, impact of subscriber density and environment, critical analysis, conclusion, and
appendices (params.json, unit-test results, co-channel distance and channel-partition checks).
Every number comes from `back_end` at generation time; the unit tests are run while building.

```bash
.venv/bin/python make_report.py --authors "Name1,Name2,Name3,Name4"   # authors on the title page (optional)
.venv/bin/python make_report.py --params other.json --out /tmp/report.pdf   # another parameter file (read only)
```

## Files

| File | Role |
|---|---|
| `params.json` | Input parameters (assignment keys + tool settings) |
| `back_end.py` | Computation core: validation, §4.1–4.5 models, hexagonal map, comparisons |
| `front_end.py` | Local HTTP server + JSON API (`/api/compute`, `/api/params`, `/api/export`) |
| `static/` | Web interface (HTML/CSS/JS, no external dependency) |
| `figures.py` | matplotlib rendering of the annotated cell plan |
| `make_presentation.py` | PowerPoint deck generation (`Presentation_GSM_Planning_RT5.pptx`) |
| `make_report.py` | PDF study report generation (`Report_GSM_Planning_RT5.pdf`, reportlab) |
| `Report_GSM_Planning_RT5.pdf` | Generated study report |
| `PRESENTERS.md` | Four-presenter split of the deck |
| `tests/` | Back-end unit tests |

## Modelling choices

- **PL(d₀)**: computed in free space (Friis, 20·log₁₀(d) + 20·log₁₀(f) + 32.45 with d in km, f in MHz) unless `PL_d0_dB` is set.
- **Environments**: exponent n = 4.0 (urban), 3.5 (suburban), 3.0 (rural).
- **Cluster**: N = i² + i·j + j²; co-channel cells form the lattice spanned by (i, j) and its 60° rotation, which guarantees a minimum co-channel distance on the map exactly equal to D (checked and displayed).
- **Allocation**: the N_f mod N leftover channels are assigned to the first groups.
- **Sites** (extra parameter `zone_km2`): coverage sites = ⌈area / cell area⌉; capacity sites = ⌈area · Dst_ab · T_act / channels per cell⌉.

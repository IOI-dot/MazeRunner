# Routing experiments

These experiments are separate from the graded three-layer solver in `run.py`.
All experiment scripts use Python 3.10 or newer and the standard library only.

## Run

From the repository root:

```bash
python3 experiments/run_experiments.py --attempts 80
python3 experiments/report_analysis.py
```

The first command writes results to `results/experiments/`. It also writes four
reproducible generated cases to `experiments/inputs/`. The second command reruns
the submitted solver, via-cost measurements, and the DR3 comparison.

## Methods

| Name | Change | Original routing rules |
| --- | --- | --- |
| `dijkstra` | Full shortest-path search, file-order first attempt | Preserved |
| `astar` | Priority is distance so far plus a distance lower bound | Preserved |
| `five_layers` | Adds alternating vertical M4 and horizontal M5 | Relaxed layer count |
| `diagonal` | Adds diagonal moves on each layer | Relaxed wiring directions |

All methods use the same seed, input cases, retry policy and attempt cap for
each input. Single-net inputs use one attempt. The experimental default is 80
attempts, whereas the submitted solver uses up to 240. Keep these budgets
separate when interpreting the main results and experiment results.

The diagonal experiment charges geometric wirelength: a diagonal costs sqrt(2),
a cardinal step costs 1, and a via retains VIA_COST. It avoids cutting blocked
corners and reserves the side points of diagonal steps against other nets.
This is an experimental grid model, not a physical diagonal-wire DRC model.

Five layers and diagonal routing change the feasible routing problem. Their
lower costs are not improvements under the original three-layer grading rules.
Star-marked blocks extend through all five layers in the layer experiment.

## Measurements

JSON files retain route coordinates, cost, geometric wirelength, vias, order,
attempts, rip-ups, discovered labels, expanded points, and runtime. A discovered
point receives a tentative distance. An expanded point is removed from the heap
with its current best distance. Counts per branch refer to the winning routing;
totals include successful and unsuccessful attempts.

Both Dijkstra and A* use this same experiment implementation. A* processes all
states with f no greater than the target cost so equal-cost traceback choices
remain comparable. Its heuristic is Manhattan distance plus the minimum layer
change cost. The diagonal model uses octile distance instead.

Each complete experiment route passes `validate()` for its stated model. The
baseline and A* also pass the supplied route legality checker.
Generated cases are synthetic tests, not the instructor's hidden tests.

## DR3 comparison

`report_analysis.py` replays the winning bus routing. For a selected branch it
holds the existing tree, occupied points, protected pins and VIA_COST fixed,
then compares search with and without the previously placed vias' spacing
restrictions. `results/dr3.json` records both paths and their cost difference.
The SVGs show the routing prefix, including pins of nets still waiting to route.

## Reading

See `REFERENCES.md` for Lee, Hart/Nilsson/Raphael, Hadlock, and the supporting
course notes. Hadlock is part of the reading study, not an implemented method.

## Rebuild the decks

```bash
python3 -m pip install reportlab
python3 experiments/build_slides.py
```

Run both measurement commands first to put local timings and machine details
into the PDFs. The builder reads the measured JSON and SVG files. ReportLab is
an optional support-code dependency and is never imported by `run.py`.

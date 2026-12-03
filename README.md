# MazeRunner

Three-layer maze router for CSCE 3304 Digital Design II, Project 2, Option 4.

## Requirements

Python 3.10 or newer, using the standard library only.

## Routing

The router uses a full Dijkstra search from the existing tree and traces back
in North, East, South, West, Up, Down order. It respects blocks, layer directions,
net ownership, unconnected pins, and via spacing.

The first routing attempt uses file order. For multiple nets, unsuccessful
routes are ripped up and routing is retried with different net and pin orders.
The cheapest complete routing is kept. The random seed is fixed, with up to
240 attempts and an 85-second search budget. Single-net cases keep file pin order
and use one attempt so the core output remains exact.

## Commands

Run commands from the folder containing `run.py`.

```bash
python3 run.py inspect tests/maze/visible/open.txt
python3 run.py moves tests/maze/visible/open.txt 1 1 1
python3 run.py route tests/maze/visible/bus.txt > bus.routes
python3 run.py draw tests/maze/visible/bus.txt bus.routes > bus.svg
python3 run.py stats tests/maze/visible/bus.txt
```

Open `bus.svg` in a browser to view the three layers. Pins are squares, vias are
rings on both joined layers, and blocked points are grey. Each net has its own
colour, with pin count, wirelength, and via count in the legend.

The `moves` command checks grid directions, boundaries, and blocks only.
Net ownership and via spacing are checked during routing.

Change the via cost without editing the input:

```bash
python3 run.py stats tests/maze/visible/bus.txt --via-cost 1
python3 run.py stats tests/maze/visible/bus.txt --via-cost 2
python3 run.py stats tests/maze/visible/bus.txt --via-cost 5
```

The same `--via-cost` option is available for `route` and `draw`.

## Statistics

`stats` reports total cost, wirelength, vias, the winning net order, attempts,
rip-ups, labelled points per branch, total labelled points, and runtime.
Branch counts belong to the selected routing. Total labelled points include
all attempts. A rip-up counts a completed net route removed between attempts.

## Tests

```bash
python3 grade.py maze --sub . --only core
python3 grade.py maze --sub .
```

All six supplied public checks pass, including the drawing check. Hidden test
cases are not included in the supplied grader.

## Files

- `run.py`: parser, routing, SVG drawing, and statistics.
- `grade.py` and `tests/`: unchanged supplied grader and public tests.
- `docs/Option4_Handout.pdf`: supplied project handout.
- `results/`: routing outputs, sample drawings, and measured statistics.

Runtime measurements in `results/summary.json` identify the machine used.
Alternative-method experiments and slide decks are not included.

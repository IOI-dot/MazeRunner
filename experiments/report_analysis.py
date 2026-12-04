import json
import platform
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import run
import grade
from variants import Router


def main():
    output = ROOT / "results"
    cpu_file = Path("/proc/cpuinfo")
    cpu = next((s.split(":", 1)[1].strip() for s in cpu_file.read_text().splitlines()
                if s.startswith("model name")), "unknown") if cpu_file.exists() else platform.processor()
    summary = {"machine": {"system": platform.platform(), "cpu": cpu, "python": platform.python_version()}, "cases": {}}
    bus_routes = bus_stats = None
    for name, via_cost in [("open", None), ("block", None), ("tree", None), ("multi", None),
                           ("bus", None), ("bus", 1), ("bus", 5)]:
        path = ROOT / f"tests/maze/visible/{name}.txt"
        grid = run.read_input(path)
        if via_cost is not None:
            grid.via_cost = via_cost
        label = name if via_cost is None else f"{name}_via{via_cost}"
        routes, stats = run.solve(grid)
        text = run.format_routes(routes) + "\n"
        w, h, _, blocks, nets = grade.o5_parse(path)
        cost, error = grade.o5_check(w, h, grid.via_cost, blocks, nets, text)
        if cost is None:
            raise ValueError(error)
        reference_file = ROOT / f"tests/maze/expected/{name}.json"
        if reference_file.exists() and via_cost is None:
            reference = json.loads(reference_file.read_text())["ref_cost"]
            stats.update({"reference_cost": reference, "bound": round(1.15 * reference, 2)})
        (output / f"{label}.routes").write_text(text)
        (output / f"{label}.svg").write_text(run.draw_svg(grid, routes))
        (output / f"{label}.json").write_text(json.dumps(stats, indent=2) + "\n")
        summary["cases"][label] = stats
        if name == "bus" and via_cost is None:
            bus_routes, bus_stats = routes, stats
        print(label, stats["cost"], "WL", stats["wirelength"], "vias", stats["vias"], flush=True)
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    analyse_dr3(bus_routes, bus_stats)
    compare_branches(bus_routes, bus_stats)


def compare_branches(routes, stats):
    grid = run.read_input(ROOT / "tests/maze/visible/bus.txt")
    names = {n.name: i for i, n in enumerate(grid.nets)}
    by_name = dict(routes)
    order = [names[name] for name in stats["net_order"]]
    pins = [[by_name[n.name][0][0]] + [branch[-1] for branch in by_name[n.name]] for n in grid.nets]
    output = {}
    for method in ("dijkstra", "astar"):
        replay, counts, labels, expanded, failed = Router(grid, method).trial(order, pins)
        if failed is not None or replay != by_name:
            raise ValueError("Matched branch replay differs from the selected solution.")
        output[method] = {"branches": counts, "labels": labels, "expanded": expanded}
    output["comparison"] = "One replay of the selected bus order and pin order. Both searches reproduce identical branches."
    (ROOT / "results/branch_comparison.json").write_text(json.dumps(output, indent=2) + "\n")


def analyse_dr3(routes, stats):
    grid = run.read_input(ROOT / "tests/maze/visible/bus.txt")
    by_name = dict(routes)
    nets = {n.name: n for n in grid.nets}
    occupied, keepout = set(), set()
    previous_vias = []
    prefix, candidates = {}, []
    for name in stats["net_order"]:
        net = nets[name]
        branches = by_name[name]
        tree, connected = {branches[0][0]}, {branches[0][0]}
        other_pins = {p for n in grid.nets if n.name != name for p in n.pins}
        for index, branch in enumerate(branches):
            target = branch[-1]
            forbidden = occupied | other_pins | (set(net.pins) - connected - {target})
            labels = run.search(grid, tree, forbidden, keepout)
            relaxed = run.search(grid, tree, forbidden, set())
            alternative = run.traceback(grid, target, relaxed, forbidden, set())
            if alternative != branch:
                before = [(n.name, list(prefix.get(n.name, []))) for n in grid.nets]
                snapshots = dict(before)
                snapshots[name] = branches[:index] + [branch]
                allowed = [(n.name, snapshots[n.name]) for n in grid.nets]
                snapshots = dict(before)
                snapshots[name] = branches[:index] + [alternative]
                changed = [(n.name, snapshots[n.name]) for n in grid.nets]
                candidates.append({"net": name, "branch": index + 1, "target": target,
                                   "with_dr3": labels[target], "without_dr3": relaxed[target],
                                   "extra_cost": labels[target] - relaxed[target],
                                   "route": branch, "relaxed_route": alternative,
                                   "conflicting_vias": [v for v in previous_vias
                                        if any(a[2] != b[2] and min(a[2], b[2]) == v[2]
                                               and max(abs(a[0] - v[0]), abs(a[1] - v[1])) <= 1
                                               for a, b in zip(alternative, alternative[1:]))],
                                   "allowed_picture": allowed, "relaxed_picture": changed})
            tree.update(branch)
            connected.add(target)
        prefix[name] = branches
        occupied.update(tree)
        for branch in branches:
            for a, b in zip(branch, branch[1:]):
                if a[2] != b[2]:
                    previous_vias.append((a[0], a[1], min(a[2], b[2]), name))
                    keepout.update((a[0] + dx, a[1] + dy, min(a[2], b[2]))
                                   for dx in (-1, 0, 1) for dy in (-1, 0, 1))
    if not candidates:
        raise ValueError("No DR3 route change found in the selected bus routing.")
    event = max(candidates, key=lambda item: item["extra_cost"])
    for key, filename, title in [("allowed_picture", "dr3_allowed.svg", "DR3 enabled"),
                                  ("relaxed_picture", "dr3_relaxed.svg", "DR3 relaxed for this branch only")]:
        picture = event.pop(key)
        svg = ET.fromstring(run.draw_svg(grid, picture))
        first_text = next(e for e in svg.iter() if e.tag.endswith("text"))
        first_text.text = f"{title}: {event['net']}, branch {event['branch']}"
        (ROOT / "results" / filename).write_text(ET.tostring(svg, encoding="unicode"))
    event["comparison"] = "Same existing tree, other-net occupancy, protected pins and via cost. Only DR3 changes. Pictures show the routing prefix, with pending pins still marked."
    (ROOT / "results/dr3.json").write_text(json.dumps(event, indent=2) + "\n")
    print("DR3", event["net"], event["branch"], event["with_dr3"], event["without_dr3"], "extra", event["extra_cost"], flush=True)


if __name__ == "__main__":
    main()

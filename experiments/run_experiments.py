import argparse
import json
import platform
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import run
import grade
from variants import Router, validate


def generate_cases(folder):
    folder.mkdir(parents=True, exist_ok=True)
    wall = [".grid 22 12", ".via_cost 2"]
    for y in (0, 1, 5, 6, 7, 11):
        wall.append(f".block * 11 {y} 11 {y}")
    wall += [f".net W{i} 0 {i} 21 {i}" for i in range(9)]
    for i, (a, b, y) in enumerate(((2, 8, 9), (14, 19, 9), (2, 8, 10), (14, 19, 10))):
        wall.append(f".net L{i} {a} {y} {b} {y}")
    (folder / "wall22.txt").write_text("\n".join(wall) + "\n")
    for name, width, height, nets in (("rows20", 20, 14, 13), ("rows40", 40, 24, 18)):
        data = [f".grid {width} {height}", ".via_cost 3"]
        data += [f".net R{i} 0 {i} {width - 1} {i}" for i in range(nets)]
        (folder / f"{name}.txt").write_text("\n".join(data) + "\n")
    (folder / "blocked12.txt").write_text(
        ".grid 12 9\n.via_cost 2\n.block 1 5 0 5 8\n"
        ".net B0 0 1 11 1\n.net B1 0 4 11 4\n.net B2 0 7 11 7\n")
    return sorted(folder.glob("*.txt"))


def load_grid(path, layers):
    grid = run.read_input(path)
    if layers > 3:
        for line in path.read_text().splitlines():
            tokens = line.split("#", 1)[0].split()
            if tokens[:2] == [".block", "*"]:
                x1, y1, x2, y2 = map(int, tokens[2:])
                for layer in range(4, layers + 1):
                    grid.blocked.update((x, y, layer) for x in range(x1, x2 + 1) for y in range(y1, y2 + 1))
    return grid


def main():
    parser = argparse.ArgumentParser(description="Compare routing methods on common inputs")
    parser.add_argument("--attempts", type=int, default=80)
    args = parser.parse_args()
    if args.attempts < 1:
        parser.error("attempts must be positive")
    output = ROOT / "results" / "experiments"
    output.mkdir(parents=True, exist_ok=True)
    paths = sorted((ROOT / "tests/maze/visible").glob("*.txt"))
    paths += generate_cases(ROOT / "experiments/inputs")
    methods = [("dijkstra", "dijkstra", 3, False),
               ("astar", "astar", 3, False),
               ("five_layers", "dijkstra", 5, False),
               ("diagonal", "dijkstra", 3, True)]
    cpu_path = Path("/proc/cpuinfo")
    cpu = next((line.split(":", 1)[1].strip() for line in cpu_path.read_text().splitlines()
                if line.startswith("model name")), "unknown") if cpu_path.exists() else platform.processor()
    summary = {"machine": {"system": platform.platform(), "cpu": cpu, "python": platform.python_version()},
               "attempts": args.attempts, "seed": 3304, "cases": {}}
    for path in paths:
        case_results = {}
        for name, search, layers, diagonal in methods:
            grid = load_grid(path, layers)
            router = Router(grid, search, layers, diagonal)
            routes, stats = router.solve(args.attempts)
            stats.update({"width": grid.width, "height": grid.height, "nets": len(grid.nets), "via_cost": grid.via_cost})
            if stats["success"]:
                validate(router, routes)
                if layers == 3 and not diagonal:
                    core_routes = [(n.name, routes[n.name]) for n in grid.nets]
                    cost, error = grade.o5_check(*grade.o5_parse(path), run.format_routes(core_routes))
                    if cost is None:
                        raise ValueError(error)
                    stats["original_rules_valid"] = True
                else:
                    stats["original_rules_valid"] = None
                payload = {"stats": stats, "routes": routes}
                (output / f"{path.stem}_{name}.json").write_text(json.dumps(payload, indent=2) + "\n")
            case_results[name] = stats
            print(path.stem, name, "PASS" if stats["success"] else "NO ROUTE",
                  stats.get("cost"), stats["seconds"], flush=True)
        summary["cases"][path.stem] = case_results
        (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    main()

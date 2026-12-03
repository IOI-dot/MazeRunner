import argparse
import heapq
import json
import random
import sys
import time
from dataclasses import dataclass
from html import escape
from pathlib import Path


# A point is stored as (x, y, layer).
Point = tuple[int, int, int]


@dataclass
class Net:
    name: str
    pins: list[Point]


@dataclass
class Grid:
    width: int
    height: int
    via_cost: int
    blocked: set[Point]
    nets: list[Net]


def inside_grid(grid, point):
    x, y, layer = point
    return 0 <= x < grid.width and 0 <= y < grid.height and 1 <= layer <= 3


def read_input(filename):
    # Remove comments, then collect the input words.
    tokens = []
    for line in Path(filename).read_text(encoding="utf-8-sig").splitlines():
        tokens.extend(line.split("#", 1)[0].split())

    width = None
    height = None
    via_cost = None
    blocks = []
    nets = []
    index = 0

    while index < len(tokens):
        command = tokens[index]
        index += 1

        values = []
        while index < len(tokens) and not tokens[index].startswith("."):
            values.append(tokens[index])
            index += 1

        if command == ".grid":
            if len(values) != 2 or width is not None:
                raise ValueError("Use .grid W H exactly once.")
            width, height = map(int, values)
            if width <= 0 or height <= 0:
                raise ValueError("Grid dimensions must be positive.")

        elif command == ".via_cost":
            if len(values) != 1 or via_cost is not None:
                raise ValueError("Use .via_cost V exactly once.")
            via_cost = int(values[0])
            if via_cost <= 0:
                raise ValueError("Via cost must be positive.")

        elif command == ".block":
            if len(values) != 5 or values[0] not in ("1", "2", "3", "*"):
                raise ValueError("Use .block L x1 y1 x2 y2, with L = 1, 2, 3 or *.")
            layer = values[0]
            x1, y1, x2, y2 = map(int, values[1:])
            blocks.append((layer, x1, y1, x2, y2))

        elif command == ".net":
            if len(values) < 5 or (len(values) - 1) % 2 != 0:
                raise ValueError("A net needs a name and at least two x y pairs.")
            name = values[0]
            if any(net.name == name for net in nets):
                raise ValueError(f"Duplicate net name: {name}")
            coordinates = list(map(int, values[1:]))
            pins = []
            for i in range(0, len(coordinates), 2):
                pins.append((coordinates[i], coordinates[i + 1], 1))
            nets.append(Net(name, pins))

        else:
            raise ValueError(f"Unknown input command: {command}")

    if width is None or via_cost is None:
        raise ValueError("The input needs .grid and .via_cost.")
    if not nets:
        raise ValueError("The input needs at least one net.")

    grid = Grid(width, height, via_cost, set(), nets)

    for layer, x1, y1, x2, y2 in blocks:
        if not (0 <= x1 <= x2 < width and 0 <= y1 <= y2 < height):
            raise ValueError("A block must be an ordered rectangle inside the grid.")

        # A star blocks the same rectangle on all three layers.
        layers = (1, 2, 3) if layer == "*" else (int(layer),)
        for current_layer in layers:
            for x in range(x1, x2 + 1):
                for y in range(y1, y2 + 1):
                    grid.blocked.add((x, y, current_layer))

    pin_owners = {}
    for net in nets:
        for pin in net.pins:
            if not inside_grid(grid, pin) or pin in grid.blocked:
                raise ValueError(f"Net {net.name} has a pin outside the grid or in a block.")
            if pin in pin_owners and pin_owners[pin] != net.name:
                raise ValueError("Different nets cannot share a pin point.")
            pin_owners[pin] = net.name

    return grid


def legal_moves(grid, point):
    if not inside_grid(grid, point) or point in grid.blocked:
        return []

    x, y, layer = point
    candidates = []

    # Keep the order North, East, South, West, Up, Down.
    if layer == 2:
        candidates.append(((x, y + 1, layer), 1))
    if layer in (1, 3):
        candidates.append(((x + 1, y, layer), 1))
    if layer == 2:
        candidates.append(((x, y - 1, layer), 1))
    if layer in (1, 3):
        candidates.append(((x - 1, y, layer), 1))

    if layer < 3:
        candidates.append(((x, y, layer + 1), grid.via_cost))
    if layer > 1:
        candidates.append(((x, y, layer - 1), grid.via_cost))

    moves = []
    for neighbour, cost in candidates:
        if inside_grid(grid, neighbour) and neighbour not in grid.blocked:
            moves.append((neighbour, cost))
    return moves


def routing_moves(grid, point, forbidden, via_keepout):
    moves = []
    for neighbour, cost in legal_moves(grid, point):
        if neighbour in forbidden:
            continue

        if point[2] != neighbour[2]:
            cut = min(point[2], neighbour[2])
            if (point[0], point[1], cut) in via_keepout:
                continue

        moves.append((neighbour, cost))
    return moves


def search(grid, tree, forbidden, via_keepout):
    # Every point in the existing tree starts with cost zero.
    labels = {point: 0 for point in tree}
    queue = [(0, point) for point in tree]
    heapq.heapify(queue)

    while queue:
        distance, point = heapq.heappop(queue)
        if distance != labels[point]:
            continue

        for neighbour, cost in routing_moves(grid, point, forbidden, via_keepout):
            new_distance = distance + cost
            if new_distance < labels.get(neighbour, float("inf")):
                labels[neighbour] = new_distance
                heapq.heappush(queue, (new_distance, neighbour))

    return labels


def traceback(grid, target, labels, forbidden, via_keepout):
    branch = [target]
    point = target

    # Follow decreasing labels until the existing tree is reached.
    while labels[point] != 0:
        for neighbour, cost in routing_moves(grid, point, forbidden, via_keepout):
            if neighbour in labels and labels[neighbour] + cost == labels[point]:
                branch.append(neighbour)
                point = neighbour
                break
        else:
            raise ValueError("Traceback could not reach the existing tree.")

    branch.reverse()
    return branch


def route_order(grid, order, pin_orders):
    routes = {}
    branch_labels = {}
    labelled = 0
    occupied = set()
    via_keepout = set()
    pin_owners = {}
    for net in grid.nets:
        for pin in net.pins:
            pin_owners[pin] = net.name

    for index in order:
        net = grid.nets[index]
        pins = pin_orders[index]
        tree = {pins[0]}
        connected = {pins[0]}
        branches = []
        branch_labels[net.name] = []
        other_pins = {pin for pin, owner in pin_owners.items() if owner != net.name}

        for target in pins[1:]:
            # Only the current target may be entered before it is connected.
            future_pins = set(net.pins) - connected - {target}
            forbidden = occupied | other_pins | future_pins
            labels = search(grid, tree, forbidden, via_keepout)
            labelled += len(labels)
            branch_labels[net.name].append(len(labels))
            if target not in labels:
                return routes, branch_labels, labelled, index

            branch = traceback(grid, target, labels, forbidden, via_keepout)
            branches.append(branch)
            tree.update(branch)
            connected.add(target)

        occupied.update(tree)
        routes[net.name] = branches

        # Reserve neighbouring via positions for the following nets.
        # Vias of the same net may be close together or stacked.
        for branch in branches:
            for start, end in zip(branch, branch[1:]):
                if start[2] != end[2]:
                    x, y = start[:2]
                    cut = min(start[2], end[2])
                    for dx in (-1, 0, 1):
                        for dy in (-1, 0, 1):
                            via_keepout.add((x + dx, y + dy, cut))

    return routes, branch_labels, labelled, None


def route_totals(branches):
    wirelength = 0
    vias = 0
    for branch in branches:
        for start, end in zip(branch, branch[1:]):
            if start[2] == end[2]:
                wirelength += 1
            else:
                vias += 1
    return wirelength, vias


def solve(grid, attempts=240):
    started = time.perf_counter()
    rng = random.Random(3304)
    order = list(range(len(grid.nets)))
    best = None
    best_cost = float("inf")
    ripups = 0
    total_labels = 0
    previous_routes = 0
    tries = 1 if len(grid.nets) == 1 else attempts

    # Retry with different orders and keep the cheapest complete routing.
    for attempt in range(tries):
        if attempt:
            ripups += previous_routes
        if attempt and attempt % 3 == 0:
            rng.shuffle(order)
        pin_orders = []
        for net in grid.nets:
            pins = list(net.pins)
            if attempt and attempt % 4 in (2, 3):
                rng.shuffle(pins)
            elif attempt and attempt % 4 == 1:
                pins.reverse()
            pin_orders.append(pins)

        routes, counts, labelled, failed = route_order(grid, order, pin_orders)
        previous_routes = len(routes)
        total_labels += labelled
        if failed is None:
            cost = sum(w + grid.via_cost * v for w, v in map(route_totals, routes.values()))
            if cost < best_cost:
                best_cost = cost
                best = (routes, list(order), counts)
            rng.shuffle(order)
        else:
            # Give the failed net an earlier turn after removing these routes.
            position = order.index(failed)
            order.pop(position)
            order.insert(rng.randrange(max(1, position)), failed)

        if time.perf_counter() - started > 85:
            break

    if best is None:
        raise ValueError("No complete routing found. More routing orders may be needed.")

    routes, winning_order, counts = best
    result = [(net.name, routes[net.name]) for net in grid.nets]
    totals = [route_totals(branches) for name, branches in result]
    stats = {
        "wirelength": sum(w for w, v in totals),
        "vias": sum(v for w, v in totals),
        "via_cost": grid.via_cost,
        "cost": best_cost,
        "net_order": [grid.nets[i].name for i in winning_order],
        "attempts": attempt + 1,
        "ripups": ripups,
        "branch_labels": counts,
        "total_labels": total_labels,
        "seconds": round(time.perf_counter() - started, 4),
    }
    return result, stats


def route_nets(grid):
    return solve(grid)[0]


def format_routes(routes):
    lines = []
    for name, branches in routes:
        wirelength, vias = route_totals(branches)
        lines.append(f"NET {name}")

        for branch in branches:
            lines.append("BRANCH")
            for x, y, layer in branch:
                lines.append(f"{x} {y} {layer}")

        lines.append("END")
        lines.append(f"WL {wirelength} VIAS {vias}")

    return "\n".join(lines)


def read_routes(filename):
    lines = [line.strip() for line in Path(filename).read_text(encoding="utf-8-sig").splitlines()
             if line.strip()]
    routes = []
    index = 0
    names = set()
    while index < len(lines):
        header = lines[index].split()
        if len(header) != 2 or header[0] != "NET" or header[1] in names:
            raise ValueError("Expected a unique NET name in the routes file.")
        name = header[1]
        names.add(name)
        branches = []
        index += 1
        while index < len(lines) and lines[index] != "END":
            if lines[index] == "BRANCH":
                branches.append([])
            else:
                point = tuple(map(int, lines[index].split()))
                if len(point) != 3 or not branches:
                    raise ValueError("Expected a BRANCH followed by x y layer points.")
                branches[-1].append(point)
            index += 1
        if index + 1 >= len(lines) or not branches or any(len(b) < 2 for b in branches):
            raise ValueError("Incomplete routing in the routes file.")
        totals = lines[index + 1].split()
        if len(totals) != 4 or totals[0] != "WL" or totals[2] != "VIAS":
            raise ValueError("Expected WL n VIAS v after END.")
        if (int(totals[1]), int(totals[3])) != route_totals(branches):
            raise ValueError("Route totals do not match the branch steps.")
        routes.append((name, branches))
        index += 2
    return routes


def draw_svg(grid, routes):
    by_name = dict(routes)
    if set(by_name) != {net.name for net in grid.nets}:
        raise ValueError("Routes must contain every net from the input.")

    step = 28
    panel_width = max(250, (grid.width - 1) * step + 90)
    panel_height = max(160, (grid.height - 1) * step + 100)
    width = panel_width * 3
    legend_y = panel_height + 75
    height = legend_y + ((len(grid.nets) + 1) // 2) * 25 + 30
    colours = {net.name: f"hsl({i * 137.508 % 360:.1f},70%,35%)"
               for i, net in enumerate(grid.nets)}

    def position(point):
        x, y, layer = point
        return (layer - 1) * panel_width + 45 + x * step, 85 + (grid.height - 1 - y) * step

    def text(x, y, label, size=12):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}">{escape(str(label))}</text>')

    def line(x1, y1, x2, y2, colour, thickness=1):
        svg.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
                   f'stroke="{colour}" stroke-width="{thickness}" stroke-linecap="round"/>')

    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
           f'viewBox="0 0 {width} {height}" font-family="Arial, sans-serif" fill="#111">',
           f'<rect width="{width}" height="{height}" fill="white"/>']
    totals = [route_totals(branches) for name, branches in routes]
    wl, vias = sum(w for w, v in totals), sum(v for w, v in totals)
    text(20, 25, f"MazeRunner | WL {wl} | Vias {vias} | Cost {wl + grid.via_cost * vias}", 16)

    for layer in (1, 2, 3):
        direction = "north-south" if layer == 2 else "east-west"
        text((layer - 1) * panel_width + 30, 57, f"M{layer}: {direction}", 15)
        for x in range(grid.width):
            a, b = position((x, 0, layer)), position((x, grid.height - 1, layer))
            line(*a, *b, "#ddd")
            text(a[0] - 3, a[1] + 22, x, 10)
        for y in range(grid.height):
            a, b = position((0, y, layer)), position((grid.width - 1, y, layer))
            line(*a, *b, "#ddd")
            text(a[0] - 25, a[1] + 4, y, 10)

    for point in sorted(grid.blocked):
        x, y = position(point)
        svg.append(f'<rect x="{x - 12}" y="{y - 12}" width="24" height="24" fill="#aaa"/>')

    for net in grid.nets:
        colour = colours[net.name]
        for branch in by_name[net.name]:
            for start, end in zip(branch, branch[1:]):
                if start[2] == end[2]:
                    line(*position(start), *position(end), colour, 4)
                else:
                    # A via is shown on both layers it joins.
                    for point in (start, end):
                        x, y = position(point)
                        svg.append(f'<circle cx="{x}" cy="{y}" r="5" fill="white" '
                                   f'stroke="{colour}" stroke-width="2.5"/>')

        for number, pin in enumerate(net.pins, 1):
            x, y = position(pin)
            svg.append(f'<rect x="{x - 4}" y="{y - 4}" width="8" height="8" '
                       f'fill="{colour}" stroke="#111"/>')
            text(x + 7, y - 7, f"{net.name}.{number}", 10)

    text(20, legend_y - 20, "Squares: pins | Rings: vias | Grey: blocked points", 12)
    for i, net in enumerate(grid.nets):
        x = 25 + (i % 2) * (width // 2)
        y = legend_y + (i // 2) * 25
        w, v = route_totals(by_name[net.name])
        line(x, y - 4, x + 24, y - 4, colours[net.name], 4)
        text(x + 33, y, net.name)
        text(x + 115, y, f"Pins {len(net.pins)} | WL {w} | Vias {v}")

    svg.append("</svg>")
    return "\n".join(svg)


def show_summary(grid):
    print(f"Grid: {grid.width} x {grid.height}, 3 layers")
    print(f"Via cost: {grid.via_cost}")
    print(f"Blocked points: {len(grid.blocked)}")
    print(f"Nets: {len(grid.nets)}")
    for net in grid.nets:
        print(f"Net {net.name}: {len(net.pins)} pins {net.pins}")


def main():
    parser = argparse.ArgumentParser(description="MazeRunner: three-layer maze router")
    commands = parser.add_subparsers(dest="command", required=True)

    inspect_command = commands.add_parser("inspect", help="Read a file and show its contents")
    inspect_command.add_argument("file")

    moves_command = commands.add_parser("moves", help="Show moves allowed by the grid")
    moves_command.add_argument("file")
    moves_command.add_argument("x", type=int)
    moves_command.add_argument("y", type=int)
    moves_command.add_argument("layer", type=int, choices=(1, 2, 3))

    route_command = commands.add_parser("route", help="Route nets and print their branches")
    route_command.add_argument("file")
    stats_command = commands.add_parser("stats", help="Show routing cost and search statistics")
    stats_command.add_argument("file")
    draw_command = commands.add_parser("draw", help="Draw routes as SVG")
    draw_command.add_argument("file")
    draw_command.add_argument("routes")
    for command in (route_command, stats_command, draw_command):
        command.add_argument("--via-cost", type=int, help="Override the input via cost")
    args = parser.parse_args()

    try:
        grid = read_input(args.file)
        if getattr(args, "via_cost", None) is not None:
            if args.via_cost <= 0:
                raise ValueError("Via cost must be positive.")
            grid.via_cost = args.via_cost
        if args.command == "inspect":
            show_summary(grid)
        elif args.command == "moves":
            point = (args.x, args.y, args.layer)
            if not inside_grid(grid, point) or point in grid.blocked:
                raise ValueError("Choose a starting point inside the grid and outside blocks.")
            for neighbour, cost in legal_moves(grid, point):
                x, y, layer = neighbour
                print(f"{x} {y} {layer} COST {cost}")
        elif args.command == "draw":
            print(draw_svg(grid, read_routes(args.routes)))
        elif args.command == "stats":
            print(json.dumps(solve(grid)[1], indent=2))
        else:
            print(format_routes(route_nets(grid)))
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())

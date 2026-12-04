import heapq
import math
import random
import time


class Router:
    def __init__(self, grid, method="dijkstra", layers=3, diagonal=False):
        self.grid = grid
        self.method = method
        self.layers = layers
        self.diagonal = diagonal

    def moves(self, point, forbidden, keepout):
        x, y, layer = point
        directions = [(0, 1), (0, -1)] if layer % 2 == 0 else [(1, 0), (-1, 0)]
        candidates = [((x + dx, y + dy, layer), 1) for dx, dy in directions]
        candidates += [((x, y, layer + dl), self.grid.via_cost) for dl in (1, -1)]
        if self.diagonal:
            for dx, dy in ((1, 1), (1, -1), (-1, -1), (-1, 1)):
                corners = {(x + dx, y, layer), (x, y + dy, layer)}
                if not any(q in self.grid.blocked or q in forbidden for q in corners):
                    candidates.append(((x + dx, y + dy, layer), math.sqrt(2)))
        result = []
        for q, cost in candidates:
            if not (0 <= q[0] < self.grid.width and 0 <= q[1] < self.grid.height
                    and 1 <= q[2] <= self.layers):
                continue
            if q in self.grid.blocked or q in forbidden:
                continue
            if layer != q[2] and (x, y, min(layer, q[2])) in keepout:
                continue
            result.append((q, cost))
        return result

    def heuristic(self, point, target):
        dx, dy = abs(point[0] - target[0]), abs(point[1] - target[1])
        distance = dx + dy
        if self.diagonal:
            distance = max(dx, dy) + (math.sqrt(2) - 1) * min(dx, dy)
        return distance + abs(point[2] - target[2]) * self.grid.via_cost

    def search(self, tree, target, forbidden, keepout):
        labels = {p: 0 for p in tree}
        queue = [(self.heuristic(p, target) if self.method == "astar" else 0, 0, p) for p in tree]
        heapq.heapify(queue)
        target_cost = float("inf")
        expanded = 0
        while queue:
            priority, distance, point = heapq.heappop(queue)
            if distance > labels[point] + 1e-9:
                continue
            if priority > target_cost + 1e-9:
                break
            expanded += 1
            if point == target and self.method == "astar":
                # Finish equal-priority states so traceback ties stay comparable.
                target_cost = distance
            for q, cost in self.moves(point, forbidden, keepout):
                new_cost = distance + cost
                if new_cost < labels.get(q, float("inf")) - 1e-9:
                    labels[q] = new_cost
                    estimate = self.heuristic(q, target) if self.method == "astar" else 0
                    heapq.heappush(queue, (new_cost + estimate, new_cost, q))
        return labels, expanded

    def traceback(self, target, labels, forbidden, keepout):
        branch = [target]
        while labels[branch[-1]] > 1e-9:
            point = branch[-1]
            # Keep the core tie order, then the four diagonal directions.
            ordered = [(point[0], point[1] + 1, point[2]),
                       (point[0] + 1, point[1], point[2]),
                       (point[0], point[1] - 1, point[2]),
                       (point[0] - 1, point[1], point[2]),
                       (point[0], point[1], point[2] + 1),
                       (point[0], point[1], point[2] - 1)]
            ordered += [(point[0] + dx, point[1] + dy, point[2])
                        for dx, dy in ((1, 1), (1, -1), (-1, -1), (-1, 1))]
            costs = dict(self.moves(point, forbidden, keepout))
            for q in ordered:
                if q in costs and q in labels and abs(labels[q] + costs[q] - labels[point]) < 1e-8:
                    branch.append(q)
                    break
            else:
                raise ValueError("Experimental traceback failed.")
        return list(reversed(branch))

    def trial(self, order, pin_orders):
        occupied, keepout = set(), set()
        routes, counts = {}, {}
        all_labels = all_expanded = 0
        for index in order:
            net = self.grid.nets[index]
            pins = pin_orders[index]
            tree, connected = {pins[0]}, {pins[0]}
            other_pins = {p for n in self.grid.nets if n.name != net.name for p in n.pins}
            branches = []
            counts[net.name] = []
            for target in pins[1:]:
                forbidden = occupied | other_pins | (set(pins) - connected - {target})
                labels, expanded = self.search(tree, target, forbidden, keepout)
                all_labels += len(labels)
                all_expanded += expanded
                counts[net.name].append({"labelled": len(labels), "expanded": expanded})
                if target not in labels:
                    return routes, counts, all_labels, all_expanded, index
                branch = self.traceback(target, labels, forbidden, keepout)
                branches.append(branch)
                tree.update(branch)
                connected.add(target)
            routes[net.name] = branches
            occupied.update(tree)
            for branch in branches:
                for a, b in zip(branch, branch[1:]):
                    if self.diagonal and a[0] != b[0] and a[1] != b[1]:
                        occupied.update(((a[0], b[1], a[2]), (b[0], a[1], a[2])))
                    if a[2] != b[2]:
                        for dx in (-1, 0, 1):
                            for dy in (-1, 0, 1):
                                keepout.add((a[0] + dx, a[1] + dy, min(a[2], b[2])))
        return routes, counts, all_labels, all_expanded, None

    def solve(self, attempts=80):
        started = time.perf_counter()
        rng = random.Random(3304)
        order = list(range(len(self.grid.nets)))
        best, best_cost = None, float("inf")
        ripups = previous = total_labels = total_expanded = 0
        limit = 1 if len(order) == 1 else attempts
        for attempt in range(limit):
            if attempt:
                ripups += previous
            if attempt and attempt % 3 == 0:
                rng.shuffle(order)
            pin_orders = []
            for net in self.grid.nets:
                pins = list(net.pins)
                if attempt and attempt % 4 in (2, 3):
                    rng.shuffle(pins)
                elif attempt and attempt % 4 == 1:
                    pins.reverse()
                pin_orders.append(pins)
            routes, counts, labels, expanded, failed = self.trial(order, pin_orders)
            previous = len(routes)
            total_labels += labels
            total_expanded += expanded
            if failed is None:
                wl, vias = totals(routes)
                cost = wl + self.grid.via_cost * vias
                if cost < best_cost - 1e-8:
                    best, best_cost = (routes, counts, list(order)), cost
                rng.shuffle(order)
            else:
                position = order.index(failed)
                order.pop(position)
                order.insert(rng.randrange(max(1, position)), failed)
            if time.perf_counter() - started > 60:
                break
        stats = {"success": best is not None, "attempts": attempt + 1, "ripups": ripups,
                 "total_labels": total_labels, "total_expanded": total_expanded,
                 "seconds": round(time.perf_counter() - started, 5), "layers": self.layers,
                 "diagonal": self.diagonal}
        if best is None:
            return {}, stats
        routes, counts, order = best
        wl, vias = totals(routes)
        stats.update({"wirelength": round(wl, 6), "vias": vias, "cost": round(best_cost, 6),
                      "net_order": [self.grid.nets[i].name for i in order], "branch_counts": counts,
                      "max_layer_used": max(p[2] for branches in routes.values() for b in branches for p in b)})
        return routes, stats


def totals(routes):
    wirelength, vias = 0, 0
    for branches in routes.values():
        for branch in branches:
            for a, b in zip(branch, branch[1:]):
                if a[2] != b[2]:
                    vias += 1
                else:
                    wirelength += math.hypot(a[0] - b[0], a[1] - b[1])
    return wirelength, vias


def validate(router, routes):
    grid = router.grid
    if set(routes) != {n.name for n in grid.nets}:
        raise ValueError("Missing or extra experimental net.")
    owners, vias = {}, []
    pin_owners = {p: n.name for n in grid.nets for p in n.pins}
    for net in grid.nets:
        branches = routes[net.name]
        if len(branches) != len(net.pins) - 1 or not branches or branches[0][0] not in net.pins:
            raise ValueError("Incorrect experimental tree.")
        tree, connected = {branches[0][0]}, {branches[0][0]}
        for branch in branches:
            if len(branch) < 2 or branch[0] not in tree or branch[-1] not in set(net.pins) - connected:
                raise ValueError("Incorrect branch endpoints.")
            for k, p in enumerate(branch):
                if not (0 <= p[0] < grid.width and 0 <= p[1] < grid.height and 1 <= p[2] <= router.layers):
                    raise ValueError("Point outside the experimental grid.")
                if p in grid.blocked or owners.get(p, net.name) != net.name or pin_owners.get(p, net.name) != net.name:
                    raise ValueError("Blocked or shared point.")
                if k and p in tree:
                    raise ValueError("Branch revisits its tree.")
                if 0 < k < len(branch) - 1 and p in net.pins and p not in connected:
                    raise ValueError("Branch crosses an unconnected pin.")
                if k:
                    a = branch[k - 1]
                    dx, dy, dl = abs(a[0] - p[0]), abs(a[1] - p[1]), abs(a[2] - p[2])
                    if (dx, dy, dl) == (0, 0, 1):
                        vias.append((p[0], p[1], min(a[2], p[2]), net.name))
                    elif dl == 0 and (dx, dy) in ((1, 0), (0, 1)):
                        if (dx == 1) != (p[2] % 2 == 1):
                            raise ValueError("Wrong-way cardinal move.")
                    elif router.diagonal and (dx, dy, dl) == (1, 1, 0):
                        corners = {(a[0], p[1], p[2]), (p[0], a[1], p[2])}
                        if corners & grid.blocked or any(owners.get(q, net.name) != net.name or pin_owners.get(q, net.name) != net.name for q in corners):
                            raise ValueError("Diagonal cuts a blocked corner.")
                    else:
                        raise ValueError("Invalid experimental step.")
                owners[p] = net.name
                tree.add(p)
            connected.add(branch[-1])
        if connected != set(net.pins):
            raise ValueError("Unconnected pin.")
    for i, a in enumerate(vias):
        for b in vias[i + 1:]:
            if a[3] != b[3] and a[2] == b[2] and max(abs(a[0] - b[0]), abs(a[1] - b[1])) <= 1:
                raise ValueError("Via spacing violation.")

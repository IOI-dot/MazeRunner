import colorsys
import json
import math
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from reportlab.lib.colors import Color, black, white
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
MAIN = json.loads((RESULTS / "summary.json").read_text())
EXP = json.loads((RESULTS / "experiments/summary.json").read_text())
DR3 = json.loads((RESULTS / "dr3.json").read_text())
BRANCHES = json.loads((RESULTS / "branch_comparison.json").read_text())
BUS = MAIN["cases"]["bus"]
EC = EXP["cases"]
W, H = 1280, 720


def wrap(text, width, size=23, font="Helvetica"):
    lines, line = [], ""
    for word in str(text).split():
        trial = (line + " " + word).strip()
        if line and stringWidth(trial, font, size) > width:
            lines.append(line)
            line = word
        else:
            line = trial
    return lines + ([line] if line else [])


class Deck:
    def __init__(self, filename):
        self.canvas = Canvas(str(ROOT / filename), pagesize=(W, H))
        self.canvas.setTitle("MazeRunner: Three-layer maze routing")
        self.canvas.setAuthor("Omar Abdel Motalb")
        self.page = 0

    def start(self, title, subtitle="", source="Project code and measured results"):
        if self.page:
            self.canvas.showPage()
        self.page += 1
        self.canvas.setFillColor(white)
        self.canvas.rect(0, 0, W, H, fill=1, stroke=0)
        self.text(55, 650, title, 34, bold=True)
        if subtitle:
            self.text(55, 611, subtitle, 20)
        self.text(55, 24, source, 12)
        self.text(1200, 24, str(self.page), 13)

    def text(self, x, y, value, size=23, bold=False, font=None):
        font = font or ("Helvetica-Bold" if bold else "Helvetica")
        self.canvas.setFillColor(black)
        self.canvas.setFont(font, size)
        self.canvas.drawString(x, y, str(value))

    def paragraph(self, value, x=55, y=550, width=1170, size=24, gap=34):
        for line in wrap(value, width, size):
            self.text(x, y, line, size)
            y -= gap
        return y

    def points(self, values, x=55, y=550, width=1170, size=24, spacing=20):
        for value in values:
            y = self.paragraph(value, x, y, width, size, size * 1.4) - spacing
        return y

    def table(self, headers, rows, x=55, y=555, width=1170, fractions=None, size=20):
        fractions = fractions or [1 / len(headers)] * len(headers)
        widths = [width * f for f in fractions]
        data = [headers] + rows
        for row_index, row in enumerate(data):
            cells = [wrap(cell, cw - 20, size, "Helvetica-Bold" if row_index == 0 else "Helvetica")
                     for cell, cw in zip(row, widths)]
            row_height = max(len(lines) for lines in cells) * size * 1.35 + 16
            cursor = x
            for lines, cw in zip(cells, widths):
                for line_index, line in enumerate(lines):
                    self.text(cursor + 8, y - 10 - line_index * size * 1.35, line, size, bold=row_index == 0)
                cursor += cw
            self.canvas.setStrokeColor(Color(.78, .78, .78))
            self.canvas.setLineWidth(.6)
            self.canvas.line(x, y - row_height + 12, x + width, y - row_height + 12)
            y -= row_height
        if y < 55:
            raise ValueError(f"Table extends below slide {self.page}")
        return y

    def code(self, lines, x=55, y=550, size=20, gap=29):
        for line in lines:
            self.text(x, y, line, size, font="Courier")
            y -= gap

    def svg(self, path, x, y, width, height, crop=None):
        root = ET.fromstring(Path(path).read_text())
        sw, sh = float(root.attrib["width"]), float(root.attrib["height"])
        cx, cy, cw, ch = crop or (0, 0, sw, sh)
        scale = min(width / cw, height / ch)
        c = self.canvas
        c.saveState()
        clip = c.beginPath()
        clip.rect(x, y, width, height)
        c.clipPath(clip, stroke=0, fill=0)
        c.translate(x + (width - cw * scale) / 2, y + height - (height - ch * scale) / 2)
        c.scale(scale, -scale)
        c.translate(-cx, -cy)

        def colour(value):
            if value.startswith("hsl"):
                h, s, l = map(float, re.findall(r"[\d.]+", value))
                return Color(*colorsys.hls_to_rgb(h / 360, l / 100, s / 100))
            from reportlab.lib.colors import toColor
            if value.startswith("#") and len(value) == 4:
                value = "#" + "".join(ch * 2 for ch in value[1:])
            return toColor(value)

        for element in root:
            a, tag = element.attrib, element.tag.split("}")[-1]
            if tag == "text" and crop:
                tx, ty, fs = float(a["x"]), float(a["y"]), float(a.get("font-size", 12))
                tw = stringWidth(element.text or "", "Helvetica", fs)
                if tx < cx or tx + tw > cx + cw or ty - fs < cy or ty > cy + ch:
                    continue
            c.saveState()
            fill, stroke = a.get("fill", "#111"), a.get("stroke")
            c.setFillColor(colour(fill))
            if stroke:
                c.setStrokeColor(colour(stroke))
            c.setLineWidth(float(a.get("stroke-width", 1)))
            if tag == "rect":
                c.rect(float(a.get("x", 0)), float(a.get("y", 0)), float(a["width"]), float(a["height"]), fill=1, stroke=bool(stroke))
            elif tag == "line":
                c.line(float(a["x1"]), float(a["y1"]), float(a["x2"]), float(a["y2"]))
            elif tag == "circle":
                c.circle(float(a["cx"]), float(a["cy"]), float(a["r"]), fill=1, stroke=bool(stroke))
            elif tag == "text":
                c.translate(float(a["x"]), float(a["y"]))
                c.scale(1, -1)
                c.setFillColor(black)
                c.setFont("Helvetica", float(a.get("font-size", 12)))
                c.drawString(0, 0, element.text or "")
            c.restoreState()
        c.restoreState()

    def plot(self, cases, field, y_label, x=100, y=170, width=1080, height=350):
        methods = [("dijkstra", "Dijkstra", 0), ("astar", "A*", .55)]
        max_x = max(EC[name]["dijkstra"]["width"] * EC[name]["dijkstra"]["height"] for name in cases)
        max_y = max(EC[name][m][field] for name in cases for m, _, _ in methods) * 1.12
        c = self.canvas
        c.setStrokeColor(black)
        c.setLineWidth(1)
        c.line(x, y, x + width, y)
        c.line(x, y, x, y + height)
        for i in range(5):
            value = max_y * i / 4
            self.text(x - 80, y + height * i / 4 - 5, f"{value:.2f}" if field == "seconds" else f"{value/1000:.0f}k", 16)
        for m, label, shade in methods:
            c.setStrokeColor(Color(shade, shade, shade))
            c.setLineWidth(3)
            points = []
            for name in cases:
                row = EC[name][m]
                xx = x + (row["width"] * row["height"]) / max_x * width
                yy = y + row[field] / max_y * height
                points.append((xx, yy))
            for a, b in zip(points, points[1:]):
                c.line(*a, *b)
            for (xx, yy), name in zip(points, cases):
                c.setFillColor(white if shade else black)
                c.circle(xx, yy, 5, fill=1, stroke=1)
                if m == "dijkstra":
                    self.text(xx - 30, y - 25, name, 14)
                    area = EC[name]["dijkstra"]["width"] * EC[name]["dijkstra"]["height"]
                    self.text(xx - 15, y - 44, area, 13)
        self.text(x, y + height + 22, y_label, 18)
        self.text(420, y - 65, "Input grid area (cells per layer), increasing left to right", 17)
        self.text(850, y + height + 22, "Black: Dijkstra     Grey: A*", 16)

    def save(self):
        self.canvas.save()


def cover(deck, subtitle):
    deck.start("MazeRunner", source="CSCE 3304 Digital Design II    Project 2, Option 4")
    deck.text(55, 550, "Three-layer maze routing", 42, bold=True)
    deck.text(55, 480, subtitle, 25)
    deck.text(55, 370, "Omar Abdel Motalb", 28)
    deck.text(55, 320, "The American University in Cairo", 24)
    deck.text(55, 225, "github.com/IOI-dot/MazeRunner", 22)
    deck.text(55, 175, "December 2026", 22)


def model(deck):
    deck.table(["Layer", "Wire direction", "Moves"], [["M1", "East and west", "Horizontal"],
               ["M2", "North and south", "Vertical"], ["M3", "East and west", "Horizontal"]], width=660,
               fractions=[.18, .5, .32], size=24)
    deck.points(["All pins lie on M1.", "A via changes layer at fixed (x, y).", "Cost = wirelength + VIA_COST x vias"],
                x=775, y=540, width=450, size=24)
    deck.text(55, 190, "A wire step costs 1. The open example costs 8 + 3 x 2 = 14.", 24)


def dr3_slide(deck):
    deck.text(55, 560, f"{DR3['net']}, branch {DR3['branch']}: {DR3['with_dr3']} with DR3, {DR3['without_dr3']} without DR3", 25, bold=True)
    deck.text(55, 518, "Added cost: 4. Existing tree, occupied points, protected pins and via cost stay fixed.", 21)
    for layer in (1, 2, 3):
        x = 55 + (layer - 1) * 395
        deck.text(x, 460, f"M{layer}, routing prefix", 22)
        deck.svg(RESULTS / "dr3_allowed.svg", x, 155, 350, 290,
                 crop=((layer - 1) * 510 + 280, 180, 225, 170))
    deck.paragraph("N7 already has an M1-M2 via at (11, 6). A new via at (12, 6) would violate DR3. The legal branch uses (14, 6) instead.",
                   y=115, width=1160, size=20, gap=27)


def full_deck():
    d = Deck("slides.pdf")
    cover(d, "Implementation, measured results and alternatives")
    d.start("Routing connects placed pins through legal grid points", "The project models the wiring step after placement")
    d.points(["Input: grid dimensions, obstacles, via cost and named nets.",
              "Output: a connected branch tree for every net, with wirelength and via totals.",
              "Routing choices must satisfy the three specified design rules.",
              "The goal is a legal low-cost result within the reference bound."])
    d.start("The required model uses three directional layers")
    model(d)
    d.start("Three design rules define legal routing")
    d.table(["Rule", "Required behaviour", "Implementation"], [
        ["DR1", "Each point and pin belongs to one net", "Occupied points and protected pins"],
        ["DR2", "Wires follow the layer direction", "Filter the possible neighbours"],
        ["DR3", "Different nets' same-cut vias cannot be neighbours", "Reserve the 3 x 3 via neighbourhood"]],
        fractions=[.12, .45, .43], size=24)
    d.paragraph("Stacked M1-M2 and M2-M3 vias are allowed. Via spacing is checked separately for each cut.", y=245)
    d.start("Input and output are plain text")
    d.text(55, 555, "Input example", 24, bold=True)
    d.code([".grid 8 6", ".via_cost 3", ".net A 1 1 6 4"], y=505)
    d.text(680, 555, "Output structure", 24, bold=True)
    d.code(["NET A", "BRANCH", "1 1 1", "...", "6 4 1", "END", "WL 8 VIAS 2"], x=680, y=505)
    d.paragraph("Comments begin with #. Pins stay in input order in the exact single-net cases.", y=220)
    d.start("Dijkstra labels every reachable point by minimum cost", "All points already in the tree start at zero", source="Implementation in run.py; Lee [1] supplies the search-and-trace framework")
    d.points(["Remove the lowest-cost point from the heap.", "Relax its legal wire and via moves.",
              "Skip heap entries whose costs are outdated.", "Continue until all reachable points have labels."], width=540)
    d.svg(RESULTS / "open.svg", 650, 160, 565, 380)
    d.text(55, 180, "Weighted costs require Dijkstra rather than ordinary unweighted BFS.", 23)
    d.start("Sets, dictionaries and a heap hold the routing state")
    d.table(["Structure", "Content", "Reason"], [["labels", "Point to minimum cost", "Cost lookup"],
        ["queue", "Heap of cost and point", "Expand cheapest first"], ["tree", "Connected points of this net", "Branch may start anywhere"],
        ["forbidden", "Occupied and protected points", "Enforce ownership"], ["via_keepout", "x, y, cut positions", "Enforce via spacing"]],
        fractions=[.23, .4, .37], size=23)
    d.start("Traceback uses the specified tie order")
    d.points(["Start at the new pin.", "Try North, East, South, West, Up, Down.",
              "Accept the first legal neighbour with label + move cost equal to the current label.",
              "Stop at label zero, then reverse the points for output."])
    d.text(55, 170, "Positive move costs make the label decrease at every traceback step.", 24)
    d.start("Multi-pin nets grow a branch at a time")
    d.svg(RESULTS / "tree.svg", 45, 120, 1180, 455)
    d.text(55, 91, "The second branch leaves the middle of the first. Future pins remain protected.", 23)
    d.start("Full restarts explore different net and pin orders")
    d.points(["Attempt 1 uses the file order.", "If routing fails, remove completed routes and move the failed net earlier.",
              "Retry shuffled or reversed pin orders with fixed seed 3304.",
              "Keep the cheapest complete routing found across up to 240 attempts.",
              "Stop the retry loop after its 85-second budget."])
    d.text(55, 145, "A rip-up counts one completed net route removed between attempts.", 22)
    d.start("One full branch search takes O(V log V) time")
    d.points(["V = 3 x W x H grid points. Each point has at most four legal-direction neighbours before filtering.",
              "A binary heap gives O((V + E) log V) time and O(V) space. Here E is O(V).",
              "Total routing work also depends on branch count and retry count.",
              "The branch search is optimal for its current constraints. The full collection of greedy trees has no global optimality guarantee."])
    d.start("All six public checks pass")
    rows = []
    for name in ("open", "block", "tree", "multi", "bus"):
        r = MAIN["cases"][name]
        rows.append([name, r["cost"], r.get("reference_cost", "Exact match"), r.get("bound", "Exact match"), f"{r['seconds']:.4f}"])
    d.table(["Case", "Cost", "Reference", "Allowed bound", "Time (s)"], rows, fractions=[.18, .15, .24, .25, .18], size=22)
    d.text(55, 190, "The sixth check validates SVG drawing. Supplied public automatic score: 50/50.", 23)
    d.text(55, 145, "These are public results. The instructor's hidden cases are unavailable.", 21)
    d.start("The bus route costs 196 against an allowed 266.8")
    d.svg(RESULTS / "bus.svg", 45, 110, 1190, 490)
    d.text(55, 82, f"WL 128    Vias 34    Attempts 240    Rip-ups {BUS['ripups']}", 22)
    d.text(55, 52, "Order: " + ", ".join(BUS["net_order"]), 18)
    d.start("A higher via cost favours fewer vias")
    rows = []
    for name in ("bus_via1", "bus", "bus_via5"):
        r = MAIN["cases"][name]
        rows.append([r["via_cost"], r["wirelength"], r["vias"], r["cost"]])
    d.table(["VIA_COST", "Wirelength", "Vias", "Weighted cost"], rows, size=26)
    d.points(["The selected via count falls from 38 to 34 to 33.",
              "Wirelength rises from 124 to 128 to 132.",
              "Costs across different VIA_COST settings use different objectives."], y=300, size=24)
    d.start("DR3 adds four cost units to one N4 branch")
    dr3_slide(d)
    d.start("Every bus branch has a recorded search count", "Matched replay of the selected net and pin orders; source labels are included")
    rows = [[name, ", ".join(map(str, BUS["branch_labels"][name])),
             ", ".join(str(b["labelled"]) for b in BRANCHES["astar"]["branches"][name]),
             ", ".join(str(b["expanded"]) for b in BRANCHES["astar"]["branches"][name])]
            for name in sorted(BUS["branch_labels"])]
    d.table(["Net", "Dijkstra labels", "A* labels", "A* expansions"], rows, fractions=[.12, .3, .3, .28], size=19)
    d.text(55, 82, "Counts follow branch connection order. Both searches reproduce the same branch points.", 19)
    d.start("The reading study covers three published approaches", source="Lee [1], Hart et al. [2], Hadlock [3], supporting lecture [4]")
    d.table(["Approach", "Main idea", "Role in this project"], [
        ["Lee, 1961", "Expand a wave and trace a connection", "Required search-and-trace basis"],
        ["A*, 1968", "Order work by g + an admissible h", "Implemented comparison"],
        ["Hadlock, 1977", "Prioritize detours on a unit grid", "Reading comparison, not implemented"]],
        fractions=[.22, .42, .36], size=24)
    d.paragraph("For a two-dimensional unit grid, Hadlock uses length = Manhattan distance + 2 x detours. Weighted vias require further adaptation.", y=230, size=23)
    d.start("A* reduces search while preserving the bus cost", "Controlled experiment: 80 attempts for both methods", source="results/experiments/summary.json; heuristic framework from Hart et al. [2]")
    base, astar = EC["bus"]["dijkstra"], EC["bus"]["astar"]
    d.table(["Method", "Cost", "Discovered points", "Expanded points", "Time (s)"],
            [["Dijkstra", base["cost"], base["total_labels"], base["total_expanded"], f"{base['seconds']:.4f}"],
             ["A*", astar["cost"], astar["total_labels"], astar["total_expanded"], f"{astar['seconds']:.4f}"]],
            fractions=[.18, .12, .25, .25, .2], size=22)
    d.points(["h = |dx| + |dy| + VIA_COST x |layer difference|.",
              "Finish equal-f states to retain comparable traceback choices.",
              f"Expanded points decrease by {100*(1-astar['total_expanded']/base['total_expanded']):.1f}% over all attempts."], y=325, size=23)
    d.start("The experiments distinguish search from model changes")
    d.table(["Variant", "Layers", "Wire directions", "Comparison"],
            [["A*", "3", "Original preferred directions", "Search efficiency"],
             ["Extra layers", "5", "Alternating preferred directions", "Extra routing resources"],
             ["Diagonals", "3", "Preferred plus diagonal moves", "Changed geometry"]],
            fractions=[.2, .1, .4, .3], size=23)
    d.points(["Use the same input geometries and attempt cap for every method.",
              "A* keeps the original feasible paths and weighted cost.",
              "Layer and diagonal results must be interpreted under their stated model."], y=280, size=23)
    d.start("Extra layers add resources and a larger search space", "80-attempt experiment: M4 vertical, M5 horizontal")
    d.table(["Case", "Three-layer cost", "Five-layer cost", "Highest layer used"],
            [[name, EC[name]["dijkstra"]["cost"], EC[name]["five_layers"]["cost"], EC[name]["five_layers"]["max_layer_used"]]
             for name in ("multi", "bus", "wall22")], size=23)
    d.points(["Keep M1 pins, adjacent-layer vias and same-cut via spacing.",
              "Extend star blocks through all five layers.",
              "These results solve a changed resource model and do not count as graded three-layer answers."], y=280, size=23)
    d.start("Diagonal routing changes the geometry and cost model", "80-attempt experiment; diagonal steps cost sqrt(2)")
    d.table(["Case", "Original model cost", "Diagonal model cost"],
            [[name, EC[name]["dijkstra"]["cost"], f"{EC[name]['diagonal']['cost']:.3f}"] for name in ("open", "multi", "bus", "wall22")], size=24)
    d.points(["Add four diagonal neighbours per layer and charge sqrt(2) for each step.",
              "Avoid blocked corners and reserve diagonal side points against other nets.",
              "This relaxes the original direction rule. Its lower cost is not an original-rule improvement."], y=265, size=22)
    d.start("A* keeps original costs with less search", "All entries use the same experimental budget of 80 attempts")
    d.table(["Method", "multi cost", "bus cost", "wall22 cost", "Original model"],
            [[label, f"{EC['multi'][key]['cost']:.3f}", f"{EC['bus'][key]['cost']:.3f}",
              f"{EC['wall22'][key]['cost']:.3f}", model_name]
             for key, label, model_name in [("dijkstra", "Dijkstra", "Yes"), ("astar", "A*", "Yes"),
                ("five_layers", "Five layers", "Changed layers"),
                ("diagonal", "Diagonals", "Changed directions")]],
            fractions=[.24, .17, .17, .17, .25], size=20)
    d.paragraph("A* preserves the selected costs while expanding fewer points. Extra resources and geometry relaxations answer different questions.", y=185, size=23)
    d.start("Measured runtime grows with input size and layout", "Same 80-attempt comparison; single measurements on the recorded machine")
    d.plot(["multi", "bus", "rows20", "rows40"], "seconds", "Runtime (seconds)")
    d.text(55, 73, "Rows cases contain 13 and 18 independent nets. Topology and net count also change.", 18)
    d.start("A* expands fewer points on every measured input", "Counts include all retry attempts")
    d.table(["Case", "Dijkstra expansions", "A* expansions", "Reduction"],
            [[name, EC[name]["dijkstra"]["total_expanded"], EC[name]["astar"]["total_expanded"],
              f"{100*(1-EC[name]['astar']['total_expanded']/EC[name]['dijkstra']['total_expanded']):.1f}%"]
             for name in ("open", "multi", "bus", "blocked12", "rows20", "rows40", "wall22")],
            fractions=[.2, .28, .28, .24], size=20)
    d.start("Reproducibility keeps the two routing budgets explicit")
    d.points(["Submitted solver: up to 240 attempts, seed 3304, 85-second retry budget.",
              "Controlled experiments: 80 attempts per method, same seed and inputs, 60-second retry budget.",
              "Every successful experimental route passes the validator for its stated model.",
              "The baseline and A* also pass the supplied legality checker."])
    machine = EXP["machine"]
    d.paragraph(f"Machine: {machine['cpu']}. Python {machine['python']}.", y=220, size=20)
    d.paragraph("Timing uses perf_counter. Results are individual measurements, not repeated confidence intervals.", y=155, size=20)
    d.start("Public success does not establish global optimality")
    d.points(["All supplied public cases pass the legal and cost checks.",
              "Generated tests cover blocked paths, larger grids and a wall with gaps.",
              "The instructor's hidden cases have not been tested.",
              "Full restarts can repeat work. Selective rip-up could reduce that cost.",
              "Finite trial counts and greedy trees can miss a cheaper global solution."])
    d.start("The solver meets the public bounds with a simple model")
    d.points(["Bus: cost 196 against reference 232 and allowed bound 266.8.",
              "DR3 causes a measured four-unit detour in N4's third branch.",
              "Higher via cost trades additional wirelength for fewer vias.",
              "A* retains the experimental routing cost while reducing search work.",
              "Layer and diagonal variants illustrate the cost of changing the routing model."])
    d.start("References", source="Full links and citations are also in REFERENCES.md")
    d.points(["[1] C. Y. Lee. An Algorithm for Path Connections and Its Applications. IRE Transactions on Electronic Computers, EC-10(3), 346-365, 1961. DOI: 10.1109/TEC.1961.5219222.",
              "[2] P. E. Hart, N. J. Nilsson and B. Raphael. A Formal Basis for the Heuristic Determination of Minimum Cost Paths. IEEE Transactions on Systems Science and Cybernetics, 4(2), 100-107, 1968. DOI: 10.1109/TSSC.1968.300136.",
              "[3] F. O. Hadlock. A Shortest Path Algorithm for Grid Graphs. Networks, 7(4), 323-334, 1977. DOI: 10.1002/net.3230070404.",
              "[4] H. Zhou. EECS 357 Lecture 6, Maze Router: Lee Algorithm. Northwestern University course notes. users.eecs.northwestern.edu/~haizhou/357/lec6.pdf."], size=20, spacing=17)
    assert d.page == 28
    d.save()


def presentation():
    d = Deck("presentation.pdf")
    cover(d, "Project demo and main findings")
    d.start("Connect every net while respecting the layer rules")
    model(d)
    d.text(55, 115, "DR1: ownership     DR2: directions     DR3: via spacing", 24)
    d.start("Dijkstra finds a new branch from the existing tree")
    d.svg(RESULTS / "tree.svg", 45, 200, 1190, 385)
    d.points(["Start the connected tree at cost zero and label reachable points.",
              "Trace back in North, East, South, West, Up, Down order."], y=155, size=25)
    d.start("Rip-up and re-route resolves order-dependent failures")
    d.points(["Try file order first.", "After failure, remove routes and move the failed net earlier.",
              "Explore different pin and net orders with a fixed seed.", "Keep the cheapest complete result across up to 240 attempts."], size=27)
    d.text(55, 180, f"Bus: 240 attempts and {BUS['ripups']} completed net routes removed between attempts.", 23)
    d.start("Bus demo: cost 196, allowed bound 266.8")
    d.svg(RESULTS / "bus.svg", 45, 120, 1190, 485)
    d.text(55, 87, "Wirelength 128    Vias 34    All six supplied public checks pass", 24)
    d.text(55, 52, "Demo: python3 run.py route tests/maze/visible/bus.txt", 19)
    d.start("Via spacing can force a more expensive branch")
    dr3_slide(d)
    d.start("A* preserves cost while reducing search work", "Both methods use 80 attempts under the original rules")
    b, a = EC["bus"]["dijkstra"], EC["bus"]["astar"]
    d.table(["Bus result", "Dijkstra", "A*"], [["Cost", b["cost"], a["cost"]],
        ["Expanded points", b["total_expanded"], a["total_expanded"]],
        ["Runtime (s)", f"{b['seconds']:.4f}", f"{a['seconds']:.4f}"]], size=27)
    d.points(["A* uses g + a lower bound on remaining cost [2].", "The required solver keeps full Dijkstra; A* stays in experiments/."], y=280, size=25)
    d.start("Additional experiments change the routing model")
    d.table(["Variant", "Model change", "Bus cost"], [["Five layers", "Adds M4 and M5", EC["bus"]["five_layers"]["cost"]],
        ["Diagonal", "Allows diagonal steps at sqrt(2)", f"{EC['bus']['diagonal']['cost']:.3f}"]], fractions=[.25, .5, .25], size=25)
    d.points(["These are separate experiments, outside the required solver.",
              "The via-cost study gives 38, 34 and 33 vias for costs 1, 2 and 5.",
              "Lower costs under relaxed rules do not imply a better original-rule answer."], y=330, size=24)
    d.start("The submitted solver passes all supplied public checks")
    d.points(["Three layers, legal branches, via spacing and SVG drawings.",
              "Bus cost 196, with a measured four-unit DR3 detour.",
              "A* reduces search work in the controlled study.",
              "Main limitations: finite retries, no global optimum guarantee, hidden tests unavailable."], size=26)
    d.text(55, 170, "Questions", 34, bold=True)
    d.text(55, 100, "Reading: Lee (1961), Hart et al. (1968), Hadlock (1977). Full citations: slides.pdf, slide 28.", 18)
    assert d.page == 9
    d.save()


if __name__ == "__main__":
    full_deck()
    presentation()
    print("Created slides.pdf (28 slides) and presentation.pdf (9 slides).")

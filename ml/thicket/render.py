"""Static SVG drawings of designs and their maps.

Three drawings, all plain SVG strings:

- `toy_svg`: the sticks as coloured cubes, seen from one corner.
- `map_svg`: every position as a small picture of the toy, placed by how many
  cell steps it is from home, with a line for each step coloured by the stick
  that moves.
- `score_svg`: one row per stick, read left to right like notation, for one
  route through the map.
"""
from __future__ import annotations

from collections import deque
from typing import Sequence

from .evaluator import Exploration

COS30 = 0.8660254

#: One colour per stick, chosen to stay distinct for common colour-vision differences.
STICK_COLOURS = ["#4477aa", "#ee6677", "#228833", "#ccbb44", "#66ccee", "#aa3377",
                 "#bbbbbb", "#ee8866", "#44bb99", "#99ddff"]


def _shade(hex_colour: str, factor: float) -> str:
    r, g, b = (int(hex_colour[i:i + 2], 16) for i in (1, 3, 5))
    if factor >= 1:
        r, g, b = (round(c + (255 - c) * (factor - 1)) for c in (r, g, b))
    else:
        r, g, b = (round(c * factor) for c in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


def _project(x: float, y: float, z: float) -> tuple[float, float]:
    return (x - y) * COS30, (x + y) * 0.5 - z


def placed(pieces: Sequence[frozenset], state=None) -> list[frozenset]:
    if state is None:
        return [frozenset(p) for p in pieces]
    return [frozenset((x + o[0], y + o[1], z + o[2]) for x, y, z in p) for p, o in zip(pieces, state)]


def toy_faces(pieces: Sequence[frozenset], colours: Sequence[str] = None) -> list[tuple[list[tuple[float, float]], str]]:
    """Visible cube faces, far to near, as (corner points, colour). `colours`
    gives one colour per piece in place of the default one per stick."""
    owner = {c: i for i, p in enumerate(pieces) for c in p}
    faces = []
    for (x, y, z) in sorted(owner, key=lambda c: (c[0] + c[1] + c[2], c)):
        base = colours[owner[(x, y, z)]] if colours else STICK_COLOURS[owner[(x, y, z)] % len(STICK_COLOURS)]
        if (x, y, z + 1) not in owner:      # top
            faces.append(([(x, y, z + 1), (x + 1, y, z + 1), (x + 1, y + 1, z + 1), (x, y + 1, z + 1)],
                          _shade(base, 1.25)))
        if (x + 1, y, z) not in owner:      # side facing +x
            faces.append(([(x + 1, y, z), (x + 1, y + 1, z), (x + 1, y + 1, z + 1), (x + 1, y, z + 1)],
                          _shade(base, 0.72)))
        if (x, y + 1, z) not in owner:      # side facing +y
            faces.append(([(x, y + 1, z), (x + 1, y + 1, z), (x + 1, y + 1, z + 1), (x, y + 1, z + 1)],
                          base))
    return [([_project(*p) for p in pts], colour) for pts, colour in faces]


def toy_svg_group(pieces: Sequence[frozenset], scale: float, cx: float, cy: float,
                  centre=None) -> str:
    """An SVG <g> drawing the toy centred near (cx, cy). `centre` fixes the
    point of the grid that lands there, so several positions line up."""
    faces = toy_faces(pieces)
    if centre is None:
        cells = [c for p in pieces for c in p]
        centre = tuple((min(c[a] for c in cells) + max(c[a] for c in cells) + 1) / 2 for a in range(3))
    ox, oy = _project(*centre)
    out = []
    for pts, colour in faces:
        d = " ".join(f"{cx + (u - ox) * scale:.1f},{cy + (v - oy) * scale:.1f}" for u, v in pts)
        out.append(f'<polygon points="{d}" fill="{colour}"/>')
    return f'<g class="toy" stroke-width="{max(0.3, scale / 14):.2f}">' + "".join(out) + "</g>"


def toy_svg(pieces: Sequence[frozenset], size: int = 240, margin_cells: float = 2.0) -> str:
    cells = [c for p in pieces for c in p]
    span = max(max(c[a] for c in cells) - min(c[a] for c in cells) + 1 for a in range(3))
    scale = size / ((span + margin_cells) * 2 * COS30)
    return (f'<svg viewBox="0 0 {size} {size}" width="{size}" height="{size}" role="img" '
            f'aria-label="The toy at home">{toy_svg_group(pieces, scale, size / 2, size / 2)}</svg>')


# --- the map ------------------------------------------------------------------

def _columns(result: Exploration) -> list[list[int]]:
    """Positions grouped by cell steps from home, ordered to keep lines short."""
    dist = result.distances(0, moves=False)
    adj = result.step_neighbors()
    columns: list[list[int]] = [[] for _ in range(max(dist) + 1)]
    for v, d in enumerate(dist):
        columns[d].append(v)
    row = {0: 0.0}
    for d in range(1, len(columns)):
        def key(v):
            before = [row[u] for u in adj[v] if dist[u] == d - 1]
            return (sum(before) / len(before) if before else 0.0, v)
        columns[d].sort(key=key)
        for i, v in enumerate(columns[d]):
            row[v] = i - (len(columns[d]) - 1) / 2
    return columns


def _mover_colour(label) -> tuple[str, bool]:
    group = sorted(label[0])
    if len(group) == 1:
        return STICK_COLOURS[group[0] % len(STICK_COLOURS)], False
    return "var(--muted)", True


def map_svg(pieces: Sequence[frozenset], result: Exploration, cell: int = 84) -> str:
    columns = _columns(result)
    tallest = max(len(c) for c in columns)
    width = cell * len(columns) + 16
    height = cell * tallest + 16
    pos = {}
    for d, col in enumerate(columns):
        for i, v in enumerate(col):
            pos[v] = (8 + cell * d + cell / 2, height / 2 + (i - (len(col) - 1) / 2) * cell)
    home_cells = [c for p in pieces for c in p]
    centre = tuple((min(c[a] for c in home_cells) + max(c[a] for c in home_cells) + 1) / 2 for a in range(3))
    span = max(max(c[a] for c in home_cells) - min(c[a] for c in home_cells) + 1 for a in range(3))
    scale = (cell * 0.80) / ((span + 3.0) * 2 * COS30)
    lines, chips = [], []
    seen = set()
    for a, t in enumerate(result.transitions):
        for (label, _sign), b in t.items():
            if (min(a, b), max(a, b)) in seen:
                continue
            seen.add((min(a, b), max(a, b)))
            colour, grouped = _mover_colour(label)
            (x1, y1), (x2, y2) = pos[a], pos[b]
            dash = ' stroke-dasharray="5 4"' if grouped else ""
            if abs(x1 - x2) < 1:            # same column: bow the line out so it is visible
                bend = cell * 0.42
                path = f"M{x1:.1f},{y1:.1f} Q{x1 + bend:.1f},{(y1 + y2) / 2:.1f} {x2:.1f},{y2:.1f}"
            else:
                path = f"M{x1:.1f},{y1:.1f} L{x2:.1f},{y2:.1f}"
            lines.append(f'<path d="{path}" fill="none" stroke="{colour}" stroke-width="3.5" '
                         f'stroke-linecap="round"{dash}/>')
    for v, (x, y) in pos.items():
        ring = "home" if v == 0 else "spot"
        chips.append(f'<circle class="{ring}" cx="{x:.1f}" cy="{y:.1f}" r="{cell * 0.42:.1f}"/>')
        chips.append(toy_svg_group(placed(pieces, result.positions[v]), scale, x, y, centre))
    return (f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" '
            f'aria-label="Map of {result.n_positions} positions">' + "".join(lines) + "".join(chips) + "</svg>")


# --- the score -------------------------------------------------------------------

def longest_route(result: Exploration) -> list[int]:
    """Positions along a shortest route between the two positions farthest apart (in cell steps)."""
    adj = result.step_neighbors()
    best = (-1, 0, 0)
    for a in range(result.n_positions):
        dist = result.distances(a)
        far = max(range(len(dist)), key=lambda v: (dist[v], -v))
        if dist[far] > best[0]:
            best = (dist[far], a, far)
    _length, start, end = best
    if 0 in (start, end) and end == 0:
        start, end = end, start
    prev = {start: None}
    queue = deque([start])
    while queue:
        a = queue.popleft()
        for b in adj[a]:
            if b not in prev:
                prev[b] = a
                queue.append(b)
    route = [end]
    while prev[route[-1]] is not None:
        route.append(prev[route[-1]])
    return route[::-1]


def score_svg(result: Exploration, labels: Sequence[str], route: Sequence[int],
              step: int = 30, row: int = 22, hide: Sequence[str] = ()) -> str:
    """One row per stick; a block where that stick slides, above the line for
    one direction and below for the other. Blocks that touch are one move."""
    rows = {i: r for r, i in enumerate(i for i, name in enumerate(labels) if name not in hide)}
    left = 34
    width = left + step * max(1, len(route) - 1) + 12
    height = row * len(rows) + 22
    parts = []
    for i, r in rows.items():
        y = 14 + row * r + row / 2
        parts.append(f'<text x="0" y="{y + 4:.0f}" class="stick" fill="{STICK_COLOURS[i % len(STICK_COLOURS)]}">{labels[i]}</text>')
        parts.append(f'<line x1="{left}" y1="{y:.0f}" x2="{width - 8}" y2="{y:.0f}" class="rule"/>')
    for k in range(len(route) - 1):
        a, b = route[k], route[k + 1]
        key = next(key for key, target in result.transitions[a].items() if target == b)
        (group, _axis), sign = key
        x = left + step * k
        for i in sorted(group):
            if i not in rows:
                continue
            y = 14 + row * rows[i] + row / 2
            top = y - row * 0.36 if sign > 0 else y
            parts.append(f'<rect x="{x + 0.5:.1f}" y="{top:.1f}" width="{step - 1}" height="{row * 0.36:.1f}" '
                         f'fill="{STICK_COLOURS[i % len(STICK_COLOURS)]}"/>')
    for k in range(len(route)):
        parts.append(f'<line x1="{left + step * k}" y1="10" x2="{left + step * k}" y2="{height - 8}" class="tick"/>')
    return (f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" '
            f'aria-label="Slides along the longest route">' + "".join(parts) + "</svg>")


def count_moves(result: Exploration, route: Sequence[int]) -> int:
    """How many moves the route takes: consecutive steps of the same slide in the same direction are one move."""
    moves, last = 0, None
    for k in range(len(route) - 1):
        key = next(key for key, target in result.transitions[route[k]].items() if target == route[k + 1])
        if key != last:
            moves += 1
        last = key
    return moves

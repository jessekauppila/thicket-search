"""Identity and classification of a design's map.

Two IDs, both computed from the map alone (never from the shape):

- **Map shape ID**: the bare graph of positions and cell steps. Two designs share
  it when their maps have the same shape as drawings of dots and lines.
- **Mechanism ID**: the map as a hand experiences it. On top of the shape it
  keeps which position is home, which steps belong to the same slide (same
  sticks, same axis), and how many sticks each slide carries. Two designs share
  it when one can be relabelled into the other: stick names, axis names and
  directions do not matter.

Both are exact: equal IDs mean the maps really are the same, which the research
prototype's graph hash could not guarantee.

Movement types follow the prototype's definitions so its results can be
reproduced; see `movement_type`.
"""
from __future__ import annotations

import hashlib

from .canonical_graph import canonical_form
from .evaluator import CAPTIVE, Exploration, MoveLabel

SCHEME = "thicket-map-v1"
ID_HEX_LENGTH = 20

LOCKED = "locked"
SLIDER = "slider"
INDEPENDENT_SLIDERS = "independent sliders"
SEQUENCE = "sequence"
INTERLOCKED = "interlocked"
CIRCUIT = "circuit"


def _require_complete(result: Exploration) -> None:
    if result.status != CAPTIVE:
        raise ValueError(f"a map is only complete for a captive design (status: {result.status})")


def _digest(kind: str, form: tuple) -> str:
    h = hashlib.sha256(f"{SCHEME}|{kind}|{form!r}".encode("utf-8")).hexdigest()
    return h[:ID_HEX_LENGTH]


def step_edges(result: Exploration) -> dict[tuple[int, int], MoveLabel]:
    """Every cell step as (lower position, higher position) -> its slide label."""
    edges: dict[tuple[int, int], MoveLabel] = {}
    for a, t in enumerate(result.transitions):
        for (label, _sign), b in t.items():
            edges[(min(a, b), max(a, b))] = label
    return edges


def map_shape_id(result: Exploration) -> str:
    _require_complete(result)
    n = result.n_positions
    form = canonical_form(n, list(step_edges(result)), ["p"] * n)
    return "g" + _digest("shape", form)


def mechanism_id(result: Exploration) -> str:
    _require_complete(result)
    n = result.n_positions
    edges = step_edges(result)
    labels = sorted(set(edges.values()), key=lambda lab: (len(lab[0]), sorted(lab[0]), lab[1]))
    label_node = {lab: n + i for i, lab in enumerate(labels)}
    colours: list[tuple] = [("position", 1 if v == 0 else 0) for v in range(n)]
    colours += [("slide", len(lab[0])) for lab in labels]
    graph_edges: list[tuple[int, int]] = []
    node = n + len(labels)
    for (a, b), lab in sorted(edges.items()):
        colours.append(("step", 0))
        graph_edges += [(node, a), (node, b), (node, label_node[lab])]
        node += 1
    form = canonical_form(node, graph_edges, colours)
    return "m" + _digest("mechanism", form)


# --- classification -------------------------------------------------------

def slide_lengths(result: Exploration) -> dict[MoveLabel, int]:
    """For each slide, the longest run of cells it can travel in one go."""
    best: dict[MoveLabel, int] = {}
    for a, t in enumerate(result.transitions):
        for key in t:
            label, sign = key
            best.setdefault(label, 0)
            if (label, -sign) in t:
                continue
            length, cur = 0, a
            while key in result.transitions[cur]:
                cur = result.transitions[cur][key]
                length += 1
            best[label] = max(best[label], length)
    return best


def cycle_rank(result: Exploration) -> int:
    """Independent loops in the map: edges - positions + 1."""
    return result.n_step_edges() - result.n_positions + 1


def _loops_beyond_small_ones(n: int, neighbours: list[list[int]]) -> int:
    """Independent loops of a connected graph that triangles and squares do not account for."""
    adj = [set(x) for x in neighbours]
    edges = sorted({(min(a, b), max(a, b)) for a in range(n) for b in adj[a]})
    total = len(edges) - n + 1
    if total <= 0:
        return 0
    edge_bit = {e: 1 << i for i, e in enumerate(edges)}

    def bit(a: int, b: int) -> int:
        return edge_bit[(min(a, b), max(a, b))]

    small_loops = set()
    for a in range(n):
        near = sorted(adj[a])
        for i in range(len(near)):
            for j in range(i):
                u, v = near[i], near[j]
                if v in adj[u]:
                    small_loops.add(bit(a, u) ^ bit(u, v) ^ bit(v, a))
                for c in adj[u] & adj[v]:
                    if c != a:
                        small_loops.add(bit(a, u) ^ bit(u, c) ^ bit(c, v) ^ bit(v, a))
    basis: dict[int, int] = {}
    for vec in small_loops:
        while vec:
            top = vec.bit_length() - 1
            if top in basis:
                vec ^= basis[top]
            else:
                basis[top] = vec
                break
    return total - len(basis)


def circuits(result: Exploration) -> int:
    """Loops in the cell-step map that small loops do not explain.

    A square is two slides done in either order; a triangle is a group slide
    that equals two single slides. This is the research prototype's measure.
    It counts a ring of cell steps around a single blocked position, which a
    hand would still feel as two long slides done in either order; see
    `move_circuits` for the stricter count.
    """
    return _loops_beyond_small_ones(result.n_positions, result.step_neighbors())


def move_circuits(result: Exploration) -> int:
    """True circuits: loops that remain when counting whole moves.

    Two positions are joined when one move (a slide of any length) takes one to
    the other. A loop that survives here is a ring of moves that returns home
    without retracing and is not just two moves done in either order.
    """
    return _loops_beyond_small_ones(result.n_positions, result.move_neighbors())


def independence(result: Exploration) -> float:
    """1.0 when every slide can be made regardless of the others; smaller when
    slides block one another."""
    product = 1
    for length in slide_lengths(result).values():
        product *= length + 1
    return result.n_positions / product


def is_grid_of_slides(result: Exploration, lengths: dict[MoveLabel, int] | None = None) -> bool:
    """True when the map is a full grid: every slide free at every setting of the others.

    Both the number of positions and the number of cell steps must match the
    grid. The position count alone is not enough: a sequence can have the same
    number of positions as a grid by coincidence.
    """
    lengths = slide_lengths(result) if lengths is None else lengths
    product = 1
    for length in lengths.values():
        product *= length + 1
    if product != result.n_positions:
        return False
    return result.n_step_edges() == sum(length * product // (length + 1) for length in lengths.values())


def movement_type(result: Exploration) -> str:
    """The kind of map.

    - locked: a single position.
    - slider: one slide only.
    - independent sliders: several slides that never affect one another.
    - circuit: has a loop of whole moves that is not just two moves done in either order.
    - sequence: no loops at all; moves must be made in order.
    - interlocked: loops exist, but slides still block one another.
    """
    _require_complete(result)
    lengths = slide_lengths(result)
    if result.n_positions == 1:
        return LOCKED
    if len(lengths) == 1:
        return SLIDER
    if is_grid_of_slides(result, lengths):
        return INDEPENDENT_SLIDERS
    if circuits(result) > 0 and move_circuits(result) > 0:
        return CIRCUIT
    if cycle_rank(result) == 0:
        return SEQUENCE
    return INTERLOCKED

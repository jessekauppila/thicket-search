"""Map identity and movement types."""
import json
import random
from collections import Counter
from pathlib import Path

import pytest

from thicket import mechanism as M
from thicket.canonical_graph import TooSymmetric, canonical_form
from thicket.design import load_prototype_file
from thicket.evaluator import ESCAPES, explore
from thicket.geometry import SYMMETRIES, transform, translate

RESEARCH = Path(__file__).resolve().parents[2] / "docs" / "research" / "prototype"
ARCHIVES = RESEARCH / "archives"


def box(x0, x1, y0, y1, z0, z1):
    return {(x, y, z) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1) for z in range(z0, z1 + 1)}


def cage_with_bead(travel):
    channel = {(1, 1, z) for z in range(1, travel + 1)}
    return [frozenset(box(0, 2, 0, 2, 0, travel + 1) - channel), frozenset({(1, 1, 1)})]


def load(name):
    return json.loads((ARCHIVES / name).read_text(encoding="utf-8"))


def pieces_of(entry):
    return [frozenset(tuple(c) for c in cells) for cells in entry["pieces"].values()]


def shuffled_graph(n, edges, colours, rng):
    perm = list(range(n))
    rng.shuffle(perm)
    new_edges = [(perm[a], perm[b]) for a, b in edges]
    rng.shuffle(new_edges)
    new_colours = [None] * n
    for v in range(n):
        new_colours[perm[v]] = colours[v]
    return n, new_edges, new_colours


# --- canonical form of a graph ---------------------------------------------

def test_renumbering_the_vertices_does_not_change_the_canonical_form():
    rng = random.Random(3)
    for _ in range(60):
        n = rng.randint(1, 12)
        edges = [(a, b) for a in range(n) for b in range(a) if rng.random() < 0.3]
        colours = [rng.choice("ab") for _ in range(n)]
        base = canonical_form(n, edges, colours)
        for _ in range(4):
            assert canonical_form(*shuffled_graph(n, edges, colours, rng)) == base


def test_two_triangles_and_a_hexagon_are_told_apart():
    # Every vertex has two neighbours in both, so colour refinement alone
    # (and a Weisfeiler-Lehman hash) cannot separate them.
    triangles = [(0, 1), (1, 2), (2, 0), (3, 4), (4, 5), (5, 3)]
    hexagon = [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 0)]
    colours = ["p"] * 6
    assert canonical_form(6, triangles, colours) != canonical_form(6, hexagon, colours)


def test_vertex_colours_matter():
    path = [(0, 1), (1, 2)]
    assert canonical_form(3, path, ["a", "b", "b"]) == canonical_form(3, path, ["b", "b", "a"])
    assert canonical_form(3, path, ["a", "b", "b"]) != canonical_form(3, path, ["b", "a", "b"])


def test_highly_symmetric_graphs_stop_at_the_budget():
    n = 9
    with pytest.raises(TooSymmetric):
        canonical_form(n, [], ["p"] * n, max_leaves=1000)     # 9! numberings


# --- mechanism identity ------------------------------------------------------

def test_turning_a_design_over_does_not_change_its_map_ids():
    rng = random.Random(21)
    for design in load_prototype_file(RESEARCH / "captive_shortlist.json"):
        base = explore(design.pieces)
        for _ in range(4):
            copy = transform(rng.choice(SYMMETRIES), design.pieces)
            copy = translate(copy, (rng.randint(-5, 5), rng.randint(-5, 5), rng.randint(-5, 5)))
            rng.shuffle(copy)                              # also renumbers the sticks
            other = explore(copy)
            assert M.mechanism_id(other) == M.mechanism_id(base)
            assert M.map_shape_id(other) == M.map_shape_id(base)
            assert M.movement_type(other) == M.movement_type(base)


def test_home_is_part_of_the_mechanism_but_not_of_the_map_shape():
    # A bead with three positions: starting at the end or in the middle gives
    # the same drawing but a different experience.
    cage, bead = cage_with_bead(travel=3)
    at_end = explore([cage, bead])
    in_middle = explore([cage, frozenset({(1, 1, 2)})])
    assert M.map_shape_id(at_end) == M.map_shape_id(in_middle)
    assert M.mechanism_id(at_end) != M.mechanism_id(in_middle)


def test_stacked_beads_make_a_triangle_not_a_line():
    # Two stacked beads with one free cell: lift the top, lift the bottom, or
    # lift both at once. The third option closes a triangle, which is why a
    # triangle does not count as a circuit.
    channel = {(1, 1, z) for z in (1, 2, 3)}
    cage = frozenset(box(0, 2, 0, 2, 0, 4) - channel)
    two_beads = explore([cage, frozenset({(1, 1, 1)}), frozenset({(1, 1, 2)})])
    one_bead = explore(cage_with_bead(travel=3))
    assert one_bead.n_positions == two_beads.n_positions == 3
    assert two_beads.n_step_edges() == 3 and one_bead.n_step_edges() == 2
    assert M.cycle_rank(two_beads) == 1 and M.circuits(two_beads) == 0
    assert M.map_shape_id(one_bead) != M.map_shape_id(two_beads)


def test_a_map_needs_a_captive_design():
    result = explore([{(0, 0, 0)}, {(1, 0, 0)}])
    assert result.status == ESCAPES
    with pytest.raises(ValueError):
        M.mechanism_id(result)
    with pytest.raises(ValueError):
        M.movement_type(result)


# --- movement types ------------------------------------------------------------

def test_movement_types_of_simple_cases():
    assert M.movement_type(explore(cage_with_bead(travel=1))) == M.LOCKED
    assert M.movement_type(explore(cage_with_bead(travel=3))) == M.SLIDER


@pytest.mark.parametrize("name, key", [
    ("stage_b_archive_coarse.json", "metrics"),
    ("stage_c_archive_fine.json", "metrics"),
    ("stage_a_identical_sticks.json", "result"),
])
def test_types_and_loop_counts_match_the_prototype(name, key):
    for entry in load(name):
        recorded = entry[key]
        if recorded.get("status", "captive") != "captive":
            continue
        result = explore(pieces_of(entry))
        if recorded["kind"] == M.INDEPENDENT_SLIDERS and not M.is_grid_of_slides(result):
            # the prototype went by the position count alone; see test_a_false_grid_is_not_independent_sliders
            assert M.movement_type(result) in (M.SEQUENCE, M.INTERLOCKED)
        else:
            assert M.movement_type(result) == recorded["kind"]
        assert M.cycle_rank(result) == recorded["cyc"]
        assert M.circuits(result) == recorded["circuits"]
        assert round(M.independence(result), 3) == pytest.approx(recorded["independence"], abs=0.0011)


def test_stage_b_has_38_map_shapes_and_53_mechanisms():
    entries = load("stage_b_archive_coarse.json")
    shapes, mechanisms, by_type = {}, set(), Counter()
    for entry in entries:
        result = explore(pieces_of(entry))
        shapes.setdefault(M.map_shape_id(result), set()).add(entry["metrics"]["wl"])
        mechanisms.add(M.mechanism_id(result))
        by_type[M.movement_type(result)] += 1
    # The prototype's hash count of 38 was only a lower bound; the exact count agrees.
    assert len(shapes) == 38
    assert all(len(hashes) == 1 for hashes in shapes.values())
    assert len(mechanisms) == 53
    # captive-search-stage-b.md quotes 46 sequences and 14 independent sliders. Four of
    # those 14 only have the position count of a grid; they are sequences.
    assert by_type == {M.INTERLOCKED: 61, M.SEQUENCE: 50, M.SLIDER: 15, M.INDEPENDENT_SLIDERS: 10}
    assert M.CIRCUIT not in by_type


# --- frozen IDs ---------------------------------------------------------------
# These must never change. If this fails, the scheme was altered: use a new
# SCHEME tag in thicket/mechanism.py instead of editing these values.

GOLDEN_MECHANISM_IDS = {
    "A": "mfda4d20056027a6ad102",
    "B": "mcefa10a9438a5721f4e4",
    "C": "mc4ece03b8968f55bf1d0",
    "D": "m62aac572fd59244ad097",
    "E": "md071cc229fbc3a1ddccd",
    "F": "m6b8202b495c2378756fa",
}


def test_shortlist_mechanism_ids_are_frozen():
    got = {d.meta["name"]: M.mechanism_id(explore(d.pieces))
           for d in load_prototype_file(RESEARCH / "captive_shortlist.json")}
    assert got == GOLDEN_MECHANISM_IDS
    assert len(set(got.values())) == 6


# --- findings from the first search run -----------------------------------------

def _finding(name):
    data = json.loads((Path(__file__).parent / "data" / "search_findings.json").read_text(encoding="utf-8"))
    return [frozenset(tuple(c) for c in cells) for cells in data[name]["pieces"].values()]


def test_the_first_true_circuit():
    """A classic six-stick design with a loop of six different moves that
    returns to its start. The research archives hold no circuit at all."""
    result = explore(_finding("first_circuit"))
    assert result.status == "captive"
    assert result.n_positions == 8 and result.n_step_edges() == 9
    assert M.movement_type(result) == M.CIRCUIT
    assert M.circuits(result) == 1
    assert M.move_circuits(result) == 1
    # the loop itself: six positions in a ring with no shortcut across it
    adj = result.step_neighbors()
    ring = [1, 3, 5, 7, 6, 4]
    for i, a in enumerate(ring):
        assert ring[(i + 1) % 6] in adj[a]
        for j in range(i + 2, 6):
            if not (i == 0 and j == 5):
                assert ring[j] not in adj[a]
    slides = set()
    for i, a in enumerate(ring):
        b = ring[(i + 1) % 6]
        slides.add(next(key for key, target in result.transitions[a].items() if target == b))
    assert len(slides) == 6                                 # six different moves, none retraced


def test_a_design_that_used_to_have_a_one_way_step():
    result = explore(_finding("one_way_step"))
    assert result.n_positions == 23 and result.n_step_edges() == 56
    assert M.circuits(result) == 0 and M.move_circuits(result) == 0
    for a, t in enumerate(result.transitions):
        for (label, sign), b in t.items():
            assert result.transitions[b][(label, -sign)] == a


def test_true_circuits_never_outnumber_cell_step_circuits():
    import random
    from thicket import search
    from thicket.layouts import frame_weave
    layout = frame_weave(travel=2)
    rng = random.Random(31)
    for _ in range(60):
        result = explore(layout.build(search.random_genome(layout, rng, 0.45)), budget=400)
        if result.status != "captive":
            continue
        loops = M.circuits(result)
        assert 0 <= M.move_circuits(result) <= loops


def test_a_ring_of_cell_steps_that_is_not_a_true_circuit():
    # A frame design where the cell-step map has a ring, but counted in whole
    # moves it is only two long slides done in either order.
    result = explore(_finding("step_ring_only"))
    assert result.status == "captive"
    assert M.circuits(result) == 1
    assert M.move_circuits(result) == 0
    assert M.movement_type(result) == M.INTERLOCKED       # not typed as a circuit


def test_a_false_grid_is_not_independent_sliders():
    """Four positions in a row, joined by three cell steps: the moves must be
    made in order. Two one-cell slides would also give four positions if they
    were free of each other, so the position count alone cannot tell."""
    result = explore(_finding("false_grid"))
    assert result.status == "captive"
    assert result.n_positions == 4 and result.n_step_edges() == 3
    assert M.independence(result) == 1.0
    assert not M.is_grid_of_slides(result)
    assert M.movement_type(result) == M.SEQUENCE

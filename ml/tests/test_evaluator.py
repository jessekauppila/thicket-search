"""The evaluator on small hand-built cases, and against a brute-force reference."""
import random
from collections import deque
from itertools import product

import pytest

from thicket.evaluator import (
    CAPTIVE, COMES_APART, DIRECTIONS, ESCAPES, NOT_PROVEN, STAYS_TOGETHER,
    Evaluator, disassembly, explore,
)
from thicket.geometry import is_connected


def box(x0, x1, y0, y1, z0, z1):
    return {(x, y, z) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1) for z in range(z0, z1 + 1)}


def cage_with_bead(travel=3):
    """A closed box with a one-cell bead in a straight channel `travel` cells long."""
    channel = {(1, 1, z) for z in range(1, travel + 1)}
    cage = box(0, 2, 0, 2, 0, travel + 1) - channel
    return [frozenset(cage), frozenset({(1, 1, 1)})]


def cage_with_two_beads():
    """A closed box with two separate channels along z, a bead in each."""
    channels = {(1, 1, z) for z in (1, 2)} | {(3, 1, z) for z in (1, 2, 3)}
    cage = box(0, 4, 0, 2, 0, 4) - channels
    return [frozenset(cage), frozenset({(1, 1, 1)}), frozenset({(3, 1, 1)})]


# --- escape ---------------------------------------------------------------

def test_two_blocks_side_by_side_are_already_apart():
    result = explore([{(0, 0, 0)}, {(1, 0, 0)}])
    assert result.status == ESCAPES
    assert result.n_positions == 1


def test_a_peg_in_an_open_hole_slides_out():
    hole = box(0, 2, 0, 2, 0, 2) - {(1, 1, 1), (1, 1, 2)}      # open at the top
    result = explore([hole, {(1, 1, 1), (1, 1, 2)}])
    assert result.status == ESCAPES
    assert result.escape_group in (frozenset({0}), frozenset({1}))


def test_escape_is_found_for_a_group_other_than_the_one_that_moved():
    # Three bars in a row along x, overlapping in y so they are not apart at home.
    # Sliding the middle one cannot free it, but the end bars are free at once.
    a = {(0, 0, 0), (0, 1, 0)}
    b = {(1, 1, 0), (1, 2, 0)}
    c = {(2, 2, 0), (2, 3, 0)}
    assert explore([a, b, c]).status == ESCAPES


# --- captive -------------------------------------------------------------

def test_a_bead_in_a_closed_cage_is_captive():
    result = explore(cage_with_bead(travel=3))
    assert result.status == CAPTIVE
    assert result.n_positions == 3
    s = result.summary()
    assert s["longest_route_steps"] == 2
    assert s["longest_route_moves"] == 1          # one stroke end to end
    assert s["depth_steps"] == 2 and s["depth_moves"] == 1
    assert s["longest_slide"] == 2
    assert s["pieces_moving"] == 1 and s["distinct_moves"] == 1 and s["group_moves"] == 0
    assert s["dead_ends"] == 2
    assert s["freedom"] == 1.0


def test_a_locked_design_has_one_position():
    result = explore(cage_with_bead(travel=1))
    assert result.status == CAPTIVE
    assert result.n_positions == 1
    assert result.summary()["longest_route_moves"] == 0


def test_moves_and_cell_steps_are_counted_separately():
    # Two independent beads with 2 and 3 positions: 6 positions in a grid.
    result = explore(cage_with_two_beads())
    assert result.status == CAPTIVE
    assert result.n_positions == 6
    s = result.summary()
    assert s["longest_route_steps"] == 3          # 1 cell for one bead + 2 for the other
    assert s["longest_route_moves"] == 2          # one stroke each
    assert s["longest_slide"] == 2


def test_shifting_the_cage_counts_as_a_move_of_its_own():
    # Holding both beads and sliding the cage is a real move, and it shows up
    # as one: 7 single-bead steps plus 2 where both beads shift together. The
    # cage is then counted among the pieces that move. For frame layouts the
    # frame will need to be marked as the fixed reference.
    s = explore(cage_with_two_beads()).summary()
    assert s["step_edges"] == 9
    assert s["distinct_moves"] == 3
    assert s["pieces_moving"] == 3


def test_running_out_of_budget_is_not_proven_not_captive():
    result = explore(cage_with_two_beads(), budget=3)
    assert result.status == NOT_PROVEN
    assert result.n_positions == 3


# --- groups ----------------------------------------------------------------

def test_pushing_a_piece_carries_along_what_it_runs_into():
    channel = {(1, 1, z) for z in (1, 2, 3)}
    cage = box(0, 2, 0, 2, 0, 4) - channel
    ev = Evaluator([cage, {(1, 1, 1)}, {(1, 1, 2)}])      # two beads stacked, one free cell above
    assert ev.pushed_group(ev.home, 1, (0, 0, 1)) == frozenset({1, 2})
    assert ev.pushed_group(ev.home, 2, (0, 0, 1)) == frozenset({2})
    result = ev.explore()
    assert result.status == CAPTIVE
    assert result.n_positions == 3                         # both down, top up, both up


def random_assembly(rng, size=3, n_pieces=4):
    """Random connected pieces filling part of a small box."""
    cells = list(product(range(size), repeat=3))
    rng.shuffle(cells)
    owner = {}
    seeds = cells[:n_pieces]
    for i, c in enumerate(seeds):
        owner[c] = i
    grew = True
    while grew:
        grew = False
        for c in cells:
            if c in owner or rng.random() < 0.15:
                continue
            near = [owner[n] for d in DIRECTIONS
                    if (n := (c[0] + d[0], c[1] + d[1], c[2] + d[2])) in owner]
            if near:
                owner[c] = rng.choice(near)
                grew = True
    pieces = [frozenset(c for c, o in owner.items() if o == i) for i in range(n_pieces)]
    assert all(is_connected(p) for p in pieces)
    return pieces


def brute_force_steps(ev, state):
    """Reference: try every subset of pieces in every direction."""
    out = set()
    for d in DIRECTIONS:
        for bits in range(1, 2 ** ev.n - 1):
            group = [i for i in range(ev.n) if bits >> i & 1]
            rest = [i for i in range(ev.n) if not bits >> i & 1]
            ok = all(
                not ev.overlap(i, j, tuple(state[i][a] + d[a] for a in range(3)), state[j])
                for i in group for j in rest
            )
            if ok:
                out.add(ev.normalize(
                    tuple(s[a] + d[a] for a in range(3)) if i in group else s
                    for i, s in enumerate(state)
                ))
    return out


def bounded_reach(ev, gen, bound=3, cap=4000):
    seen = {ev.home}
    queue = deque([ev.home])
    while queue and len(seen) < cap:
        st = queue.popleft()
        for new in gen(st):
            if any(abs(v) > bound for o in new for v in o):
                continue
            if new not in seen:
                seen.add(new)
                queue.append(new)
    return seen


def test_pushed_groups_reach_the_same_positions_as_trying_every_subset():
    rng = random.Random(11)
    compared = with_movement = 0
    for _ in range(150):
        ev = Evaluator(random_assembly(rng, size=3, n_pieces=3))
        fast = bounded_reach(ev, lambda st: [new for _g, _d, new in ev.steps(st)], bound=1)
        slow = bounded_reach(ev, lambda st: brute_force_steps(ev, st), bound=1)
        assert fast == slow
        compared += 1
        with_movement += len(fast) > 1
    assert compared == 150 and with_movement >= 50


def test_pushed_groups_match_every_subset_on_real_six_stick_designs():
    """The same check on designs from the stage A random sample, as the prototype did."""
    import json
    from pathlib import Path
    path = (Path(__file__).resolve().parents[2] / "docs" / "research" / "prototype"
            / "archives" / "stage_a_random_sample.json")
    entries = json.loads(path.read_text(encoding="utf-8"))
    rng = random.Random(13)
    chosen = [e for holes in (4, 6, 8, 10)
              for e in rng.sample([x for x in entries if x["result"]["holes"] == holes], 12)]
    compared = with_movement = 0
    for entry in chosen:
        ev = Evaluator([frozenset(tuple(c) for c in cells) for cells in entry["pieces"].values()])
        fast = bounded_reach(ev, lambda st: [new for _g, _d, new in ev.steps(st)], bound=2, cap=1500)
        slow = bounded_reach(ev, lambda st: brute_force_steps(ev, st), bound=2, cap=1500)
        if len(fast) < 1500 and len(slow) < 1500:
            assert fast == slow
            compared += 1
            with_movement += len(fast) > 1
    assert compared >= 30 and with_movement >= 10


def test_every_pushed_group_is_in_contact():
    rng = random.Random(12)
    checked = 0
    for _ in range(60):
        ev = Evaluator(random_assembly(rng, size=3, n_pieces=5))
        for state in list(bounded_reach(ev, lambda st: [new for _g, _d, new in ev.steps(st)], cap=60)):
            for group, _d, _new in ev.steps(state):
                assert ev.touching(state, group)
                checked += len(group) > 1
    assert checked > 50


# --- full disassembly ------------------------------------------------------

def test_loose_blocks_come_apart():
    assert disassembly([{(0, 0, 0)}, {(1, 0, 0)}, {(2, 0, 0)}]) == COMES_APART


def test_a_captive_design_stays_together():
    assert disassembly(cage_with_bead()) == STAYS_TOGETHER


def test_a_captive_pair_inside_a_loose_assembly_still_stays_together():
    loose_block = frozenset({(10, 0, 0)})
    assert disassembly(cage_with_bead() + [loose_block]) == STAYS_TOGETHER


def test_cutting_the_cage_open_lets_it_come_apart():
    cage, bead = cage_with_bead(travel=3)
    lower = frozenset(c for c in cage if c[2] <= 2)
    upper = cage - lower
    assert is_connected(lower) and is_connected(upper)
    assert disassembly([lower, upper, bead]) == COMES_APART


def test_disassembly_reports_not_proven_when_the_budget_runs_out():
    assert disassembly(cage_with_two_beads(), budget=2) == NOT_PROVEN


def test_one_piece_is_trivially_apart():
    assert disassembly([{(0, 0, 0)}]) == COMES_APART


def test_no_pieces_is_an_error():
    with pytest.raises(ValueError):
        Evaluator([])


def test_every_step_can_be_taken_back():
    """Found during the first search run: three sticks pushed together one way,
    while each could return alone, left a step with no way back and made loop
    counts come out negative."""
    import json
    from pathlib import Path
    from thicket import mechanism
    path = (Path(__file__).resolve().parents[2] / "docs" / "research" / "prototype"
            / "archives" / "stage_b_archive_coarse.json")
    entries = json.loads(path.read_text(encoding="utf-8"))
    rng = random.Random(17)
    checked = 0
    for entry in entries:
        # carve two more cells from each design to reach looser maps than the archive holds
        pieces = [set(tuple(c) for c in cells) for cells in entry["pieces"].values()]
        for _ in range(2):
            p = rng.choice(pieces)
            p.discard(rng.choice(sorted(p)))
        if not all(is_connected(p) for p in pieces):
            continue
        result = explore(pieces, budget=3000)
        if result.status != CAPTIVE:
            continue
        checked += 1
        for a, t in enumerate(result.transitions):
            for (label, sign), b in t.items():
                assert result.transitions[b][(label, -sign)] == a
        assert mechanism.circuits(result) >= 0
        assert mechanism.move_circuits(result) >= 0
    assert checked >= 30

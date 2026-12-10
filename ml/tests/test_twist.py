"""Twisting: the swept-space table, and the twist evaluator against the sliding one."""
import json
from pathlib import Path

import pytest

from thicket.evaluator import CAPTIVE, ESCAPES, Evaluator
from thicket.layouts import classic_six
from thicket.twist import TwistEvaluator, stick_axis, swept_squares, twist_summary

ARCHIVES = Path(__file__).resolve().parents[2] / "docs" / "research" / "prototype" / "archives"


def test_swept_space_of_a_2x2_stick_matches_the_hand_derivation():
    # The square in the upper right quarter, turning counter-clockwise, ends in
    # the upper left quarter. Its far corner swings above both. Nothing swings
    # out to the right, and the diagonal square is only touched at a corner.
    assert swept_squares(0, 0, 1) == {(0, 0), (-1, 0), (0, 1), (-1, 1)}
    # clockwise it ends lower right and swings out to the right
    assert swept_squares(0, 0, -1) == {(0, 0), (0, -1), (1, 0), (1, -1)}
    # the other three quarters are the same picture turned
    assert swept_squares(-1, 0, 1) == {(-1, 0), (-1, -1), (-2, 0), (-2, -1)}
    assert swept_squares(-1, -1, 1) == {(-1, -1), (0, -1), (-1, -2), (0, -2)}
    assert swept_squares(0, -1, 1) == {(0, -1), (0, 0), (1, -1), (1, 0)}


def test_a_turn_back_sweeps_the_same_space():
    for i in range(-2, 2):
        for j in range(-2, 2):
            k, l = -j - 1, i                      # where a counter-clockwise turn lands
            assert swept_squares(i, j, 1) == swept_squares(k, l, -1)


def bar(axis, a, b, start, end):
    cells = set()
    for t in range(start, end + 1):
        for u in (a, a + 1):
            for v in (b, b + 1):
                c = [0, 0, 0]
                c[axis] = t
                others = [k for k in range(3) if k != axis]
                c[others[0]], c[others[1]] = u, v
                cells.add(tuple(c))
    return cells


def test_a_notched_stick_twists_in_a_roomy_cage_and_not_in_a_tight_one():
    stick = bar(2, 0, 0, 0, 5) - {(1, 1, 2), (1, 1, 3)}           # a notch, so a turn shows
    # walls two cells away leave room for the corners to swing
    roomy = {(x, y, z) for x in range(-3, 5) for y in range(-3, 5) for z in range(-1, 7)}
    roomy -= {(x, y, z) for x in range(-1, 3) for y in range(-1, 3) for z in range(0, 6)}
    tight = {(x, y, z) for x in range(-2, 4) for y in range(-2, 4) for z in range(-1, 7)}
    tight -= {(x, y, z) for x in range(0, 2) for y in range(0, 2) for z in range(0, 6)}
    free = TwistEvaluator([roomy, stick], axes=[None, 2]).explore()
    assert free.status == CAPTIVE
    orientations = {s[1][3] for s in free.positions}
    assert orientations == {0, 1, 2, 3}
    assert twist_summary(free)["twist_steps"] > 0
    free.summary()                                                  # counting moves must not loop for ever
    held = TwistEvaluator([tight, stick], axes=[None, 2]).explore()
    assert held.status == CAPTIVE and held.n_positions == 1


def test_a_stick_that_looks_the_same_after_a_turn_has_no_twist_step():
    plain = bar(2, 0, 0, 0, 5)
    cage = {(x, y, z) for x in range(-3, 5) for y in range(-3, 5) for z in range(-1, 7)}
    cage -= {(x, y, z) for x in range(-1, 3) for y in range(-1, 3) for z in range(0, 6)}
    result = TwistEvaluator([cage, plain], axes=[None, 2]).explore()
    assert twist_summary(result)["twist_steps"] == 0


def test_stick_axis():
    layout = classic_six()
    pieces = layout.build([owners[0] for _c, owners in layout.variable])
    assert [stick_axis(p) for p in pieces] == list(layout.axes)


def test_with_twisting_switched_off_it_is_the_sliding_evaluator():
    entries = json.loads((ARCHIVES / "stage_b_archive_coarse.json").read_text(encoding="utf-8"))
    for entry in entries[:40]:
        pieces = [frozenset(tuple(c) for c in v) for v in entry["pieces"].values()]
        plain = Evaluator(pieces).explore()
        same = TwistEvaluator(pieces, axes=[None] * len(pieces)).explore()
        assert same.status == plain.status
        assert [tuple(o[:3] for o in s) for s in same.positions] == plain.positions
        assert same.transitions == plain.transitions


def test_twisting_never_removes_a_position():
    entries = json.loads((ARCHIVES / "stage_b_archive_coarse.json").read_text(encoding="utf-8"))
    for entry in entries[:40]:
        pieces = [frozenset(tuple(c) for c in v) for v in entry["pieces"].values()]
        plain = Evaluator(pieces).explore()
        twisty = TwistEvaluator(pieces).explore(budget=20000)
        if twisty.status == CAPTIVE:
            untwisted = {tuple(o[:3] for o in s) for s in twisty.positions if not any(o[3] for o in s)}
            assert untwisted == set(plain.positions)
        else:
            assert twisty.status == ESCAPES


def test_round_crossings_let_a_found_design_twist_and_square_sticks_do_not():
    found = json.loads((Path(__file__).resolve().parents[1] / "results" / "search"
                        / "c6-twist-probe1.json").read_text(encoding="utf-8"))
    layout = classic_six()
    genome, recorded = found["genomes"][0], found["metrics"][0]
    pieces = layout.build(genome)
    square = TwistEvaluator(pieces, axes=layout.axes).explore()
    assert square.status == CAPTIVE and twist_summary(square)["twist_steps"] == 0
    middle = TwistEvaluator(pieces, axes=layout.axes, rounded="middle").explore()
    assert middle.status == CAPTIVE
    assert middle.n_positions == recorded["positions"] > square.n_positions
    assert twist_summary(middle)["twist_steps"] == recorded["twist_steps"] > 0
    # the positions reached without twisting are exactly the sliding ones
    assert sum(1 for s in middle.positions if not any(o[3] for o in s)) == square.n_positions


# --- trim profiles and axle turns ---------------------------------------------

from thicket.twist import is_twist, round_profile, twist_pivot  # noqa: E402

PORTAL = Path(__file__).resolve().parents[2] / "docs" / "research" / "twist-portal" / "out"
#: the twist portal prototype's slots: (axis, low corner of the 2x2 column on its two cross axes)
PORTAL_SLOTS = {"X1": (0, 2, 1), "X2": (0, 2, 3), "Y1": (1, 2, 1), "Y2": (1, 2, 3), "Z1": (2, 2, 1), "Z2": (2, 2, 3)}


def portal_pieces(finalist):
    """A finalist of the twist portal prototype as pieces, with its own way of placing sticks."""
    def place(name, cell):
        axis, o1, o2 = PORTAL_SLOTS[name]
        along, a, c = cell
        return ((along, o1 + a, o2 + c), (o2 + c, along, o1 + a), (o1 + a, o2 + c, along))[axis]
    names = list(finalist["sticks"])
    pieces = [frozenset(place(n, c) for c in finalist["sticks"][n]) for n in names]
    return names, pieces, [PORTAL_SLOTS[n][0] for n in names]


def doors_by_rounding(square, world, key, kind):
    """Every turn of the key in world A that trimming could allow:
    (position, pivot, turn, slices trimmed, smallest share of a cell kept)."""
    n = square.samples
    found = []
    for a, state in enumerate(world.positions):
        for k, (pivot_kind, _pivot) in enumerate(square.pivots(key)):
            for turn in (1, -1):
                need = square.turn_needs(state, key, k, turn)
                if pivot_kind != kind or need is None:
                    continue
                lost: dict = {}
                for sl, ids in square.turn_needs(state, key, k, turn, middles=True).items():
                    for x, y in ids:
                        lost[(sl, x // n, y // n)] = lost.get((sl, x // n, y // n), 0) + 1
                kept = 1 - max(lost.values(), default=0) / (n * n)
                found.append((a, k, turn, need, kept))
    return found


@pytest.mark.parametrize("index, kind, depth, slices", [(0, "centre", 4, [2, 3]), (1, "axle", 4, [1, 2, 3])])
def test_portal_14_has_one_hidden_door_and_opens_behind_it(index, kind, depth, slices):
    finalist = json.loads((PORTAL / "finalists.json").read_text(encoding="utf-8"))[index]
    names, pieces, axes = portal_pieces(finalist)
    key = names.index(finalist["key"])
    assert finalist["pivot"] == kind and finalist["door_depth"] == depth

    # world A: square sticks. Nothing turns, and it is the sliding map.
    square = TwistEvaluator(pieces, axes=axes, axle_turns=True)
    world = square.explore()
    assert world.status == CAPTIVE and world.n_positions == finalist["A_size"] == 14
    assert twist_summary(world)["twist_steps"] == 0

    # rounding the key just enough for its deepest turn
    distance = world.distances(0, moves=True)
    options = doors_by_rounding(square, world, key, kind)
    a, _k, _turn, need, kept = max(options, key=lambda o: distance[o[0]])
    assert distance[a] == depth and sorted(need) == slices
    assert kept >= 0.75                               # no more than rounding costs
    profiles = [None] * len(pieces)
    profiles[key] = {(sl, x, y) for sl, ids in need.items() for x, y in ids}
    keyed = TwistEvaluator(pieces, axes=axes, axle_turns=True, profiles=profiles)

    # one door: the rounded key turns in that position of world A and no other
    doors = [b for b, state in enumerate(world.positions)
             if any(keyed.can_turn(state, key, k, t) for k in range(len(keyed.pivots(key))) for t in (1, -1))]
    assert doors == [a]
    # and no other stick has gained a turn
    assert not any(keyed.can_turn(state, p, k, t) for state in world.positions
                   for p in range(len(pieces)) if p != key
                   for k in range(len(keyed.pivots(p))) for t in (1, -1))
    assert keyed.explore(6000).status == ESCAPES


def test_a_profile_rounded_in_the_middle_is_the_old_middle_switch():
    found = json.loads((Path(__file__).resolve().parents[1] / "results" / "search"
                        / "c6-twist-probe1.json").read_text(encoding="utf-8"))
    layout = classic_six()
    for genome in found["genomes"][:12]:
        pieces = layout.build(genome)
        old = TwistEvaluator(pieces, axes=layout.axes, rounded="middle").explore()
        profiles = [round_profile(p, axis, slices=(2, 3)) for p, axis in zip(pieces, layout.axes)]
        new = TwistEvaluator(pieces, axes=layout.axes, profiles=profiles).explore()
        assert new.status == old.status and new.n_positions == old.n_positions
        assert twist_summary(new) == twist_summary(old)


def roomy_cage():
    cage = {(x, y, z) for x in range(-4, 6) for y in range(-4, 6) for z in range(-1, 7)}
    return cage - {(x, y, z) for x in range(-2, 4) for y in range(-2, 4) for z in range(0, 6)}


def test_a_plain_stick_with_uneven_rounding_does_turn():
    plain = bar(2, 0, 0, 0, 5)
    square = TwistEvaluator([roomy_cage(), plain], axes=[None, 2]).explore()
    assert twist_summary(square)["twist_steps"] == 0          # every turn leaves it looking the same
    marked = TwistEvaluator([roomy_cage(), plain], axes=[None, 2], profiles=[None, {(2, 0, 0)}]).explore()
    assert {s[1][3] for s in marked.positions} == {0, 1, 2, 3}


def test_an_axle_turn_carries_the_stick_one_cell_sideways():
    stick = bar(2, 0, 0, 0, 5) - {(1, 1, 2), (1, 1, 3)}
    centre_only = TwistEvaluator([roomy_cage(), stick], axes=[None, 2]).explore()
    assert {s[1][:3] for s in centre_only.positions} >= {(0, 0, 0)}
    assert all(twist_pivot(label) == 0 for t in centre_only.transitions for (label, _s) in t if is_twist(label))
    with_axles = TwistEvaluator([roomy_cage(), stick], axes=[None, 2], axle_turns=True)
    home = with_axles.home
    k = next(k for k, (kind, pivot) in enumerate(with_axles.pivots(1)) if kind == "axle")
    assert with_axles.can_turn(home, 1, k, 1)
    moved = with_axles.turned(home, 1, k, 1)
    assert sorted(abs(v) for v in moved[:3]) == [0, 0, 1] and moved[2] == 0 and moved[3] == 1
    result = with_axles.explore(20000)
    assert any(twist_pivot(label) > 0 for t in result.transitions for (label, _s) in t if is_twist(label))


def test_a_quarter_turn_is_one_move_and_a_half_turn_is_two():
    stick = bar(2, 0, 0, 0, 5) - {(1, 1, 2), (1, 1, 3)}
    result = TwistEvaluator([roomy_cage(), stick], axes=[None, 2]).explore()
    distance = result.distances(0, moves=True)
    by_turns = {s[1][3]: distance[a] for a, s in enumerate(result.positions) if s[1][:3] == (0, 0, 0)}
    assert by_turns == {0: 0, 1: 1, 2: 2, 3: 1}


def test_the_old_switch_takes_no_profiles():
    with pytest.raises(ValueError):
        TwistEvaluator([bar(2, 0, 0, 0, 5)], rounded="middle", profiles=[None])

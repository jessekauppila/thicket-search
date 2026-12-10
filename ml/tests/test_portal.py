"""Keys and doors: published rotating-stick burrs and the twist portal prototype's finalists."""
import json
from collections import Counter
from functools import lru_cache
from pathlib import Path

import pytest

from thicket import kaenel, portal
from thicket.evaluator import CAPTIVE, COMES_APART, Evaluator, disassembly
from thicket.layouts import neck
from thicket.twist import TwistEvaluator

PORTAL = Path(__file__).resolve().parents[2] / "docs" / "research" / "twist-portal" / "out"

CLASSIC = (1, 256, 824, 928, 975, 1024)
#: published burrs that need a stick to rotate: (pieces, assemblies, {moves to take apart: assemblies})
ROTATING = [
    ((103, 359, 871, 928, 975, 1024), 12, {6: 12}),
    ((103, 615, 792, 824, 928, 1024), 12, {6: 12}),
    ((359, 615, 911, 975, 975, 1024), 24, {6: 24}),
    ((52, 188, 615, 928, 1007, 1024), 36, {6: 12, 7: 24}),
    ((103, 359, 911, 975, 1007, 1024), 12, {6: 12}),
]


def test_kaenel_pieces():
    assert kaenel.cells(1) == kaenel.FULL
    assert len(kaenel.cells(1024)) == 14 and neck(kaenel.cells(1024), 0) == 1
    assert len(kaenel.orientations(kaenel.cells(1))) == 1
    assert len(kaenel.orientations(kaenel.cells(1024))) == 8
    with pytest.raises(ValueError):
        kaenel.cells(0)


def test_the_classic_burr_opens_by_slides_in_every_assembly():
    found = list(kaenel.assemblies(CLASSIC))
    assert len(found) == 24
    for pieces, _order in found:
        assert disassembly(pieces) == COMES_APART
        assert portal.analyse(pieces, kaenel.AXES)["label"] == portal.OPENS_WITHOUT_KEY
        assert portal.take_apart(TwistEvaluator(pieces, axes=kaenel.AXES)) == 5


@pytest.mark.parametrize("numbers, count, apart", ROTATING)
def test_published_rotating_burrs_open_only_when_piece_1024_is_rounded(numbers, count, apart):
    found = list(kaenel.assemblies(numbers))
    assert len(found) == count
    moves = Counter()
    for pieces, order in found:
        assert Evaluator(pieces).explore().status == CAPTIVE          # no slide opens it
        result = portal.analyse(pieces, kaenel.AXES)
        assert result["label"] == portal.HAS_OPTIONS and result["world_a"] == 1
        assert result["options"]
        for option in result["options"]:
            # the only stick worth rounding is 1024, turning about its one-cell crossbeam, at home
            assert order[option.key] == 1024 and option.kind == "axle"
            assert option.label == portal.OPENS_BY_KEY and option.door_at_home
            # rounding the crossbeam, plus a sliver off the cells that swing round it
            assert option.kept >= 0.75 and option.beyond_rounding < 0.02
        moves[min(o.take_apart for o in result["options"])] += 1
    assert dict(moves) == apart


@lru_cache(maxsize=None)
def analysed(genome):
    from test_twist import portal_pieces
    finalist = next(f for f in finalists() if tuple(f["g"]) == genome)
    names, pieces, axes = portal_pieces(finalist)
    return names, portal.analyse(pieces, axes, budget=6000, max_options=40)


@lru_cache(maxsize=None)
def finalists():
    return json.loads((PORTAL / "finalists.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("index", range(20))
def test_the_prototypes_finalists_come_out_the_same(index):
    finalist = finalists()[index]
    names, result = analysed(tuple(finalist["g"]))
    assert result["world_a"] == finalist["A_size"]
    matches = [o for o in result["options"]
               if names[o.key] == finalist["key"] and o.kind == finalist["pivot"]
               and list(o.trim_slices) == finalist["trim_slices"] and o.door_depth == finalist["door_depth"]]
    assert matches, "no option with that key, turn, rounding and door depth"
    option = matches[0]
    assert len(option.door_positions) == 1 and not option.door_at_home
    assert option.label == finalist["label"]
    assert option.opens_in == finalist["opens_in"]
    assert option.take_apart == finalist.get("take_apart_moves")
    assert option.ends_trimmed == finalist["ends_trimmed"]
    if option.label == portal.CAPTIVE_WITH_KEY:
        assert option.positions == finalist["F_size"]
        assert option.world_b == finalist["F_size"] - finalist["A_size"]


def test_the_route_through_portal_14_ends_with_the_turn_and_the_release():
    from test_twist import portal_pieces
    finalist = finalists()[0]
    names, result = analysed(tuple(finalist["g"]))
    option = next(o for o in result["options"] if names[o.key] == "Z1" and o.kind == "centre")
    _names, pieces, axes = portal_pieces(finalist)
    profiles = [None] * 6
    profiles[option.key] = option.trim
    found = portal.search_moves(TwistEvaluator(pieces, axes=axes, axle_turns=True, profiles=profiles))
    moves, before, _apart, group, last = found.escape
    route = found.route(before) + [last]
    assert moves == len(route) == 6
    assert [m[0] for m in route] == ["slide"] * 4 + ["turn", "slide"]
    assert route[4][1] == option.key and len(group) in (1, 5)


def test_a_design_with_no_room_to_turn_has_no_door():
    solid = [frozenset(kaenel.place(name, c) for c in kaenel.cells(1)) for name in ("X1", "X2")]
    result = portal.analyse(solid, [0, 0])
    assert result["label"] == portal.OPENS_WITHOUT_KEY

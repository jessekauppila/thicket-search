"""Our evaluator against answers recorded from BurrTools.

The recorded file is made by ml/scripts/burrtools_compare.py, which runs
BurrTools' solver as an outside program on our own designs. See
docs/solutions/tooling/burrtools-as-an-outside-oracle.md.
"""
import json
from pathlib import Path

from thicket.burrtools_io import to_xmpuzzle
from thicket.evaluator import CAPTIVE, COMES_APART, STAYS_TOGETHER, disassembly, explore
from thicket.level import level

ORACLE = json.loads((Path(__file__).parent / "data" / "burrtools_oracle.json").read_text(encoding="utf-8"))


def pieces_of(entry):
    return [frozenset(tuple(c) for c in cells) for cells in entry["pieces"].values()]


def test_the_oracle_file_is_complete():
    designs = ORACLE["designs"]
    assert len(designs) == 96
    assert all("error" not in d["burrtools"] for d in designs)


def test_captive_designs_have_an_assembly_but_no_disassembly():
    captive = [d for d in ORACLE["designs"] if d["name"].startswith(("captive", "shortlist"))]
    assert len(captive) == 16
    for d in captive:
        assert d["burrtools"]["assemblies"] >= 1
        assert d["burrtools"]["solutions"] == 0
        assert explore(pieces_of(d)).status == CAPTIVE
        assert level(pieces_of(d)) is None
        assert disassembly(pieces_of(d)) == STAYS_TOGETHER


def test_levels_match_exactly_when_burrtools_finds_one_assembly():
    single = [d for d in ORACLE["designs"]
              if d["burrtools"]["assemblies"] == 1 and d["burrtools"]["solutions"] == 1]
    assert len(single) >= 40
    for d in single:
        (levels,) = d["burrtools"]["levels"]
        assert level(pieces_of(d)) == levels[0], d["name"]
        assert disassembly(pieces_of(d), budget=20000) == COMES_APART, d["name"]


def test_one_assembly_that_never_comes_fully_apart():
    # Something escapes, but what is left stays locked together.
    stuck = [d for d in ORACLE["designs"] if d["name"].startswith(("escapes", "unsettled"))
             and d["burrtools"]["assemblies"] == 1 and d["burrtools"]["solutions"] == 0]
    assert stuck
    for d in stuck:
        assert level(pieces_of(d)) is not None
        assert disassembly(pieces_of(d), budget=20000) == STAYS_TOGETHER, d["name"]


def test_our_answer_is_among_burrtools_answers_when_there_are_several_assemblies():
    several = [d for d in ORACLE["designs"] if d["name"].startswith(("escapes", "unsettled"))
               and d["burrtools"]["assemblies"] > 1]
    assert len(several) >= 25
    for d in several:
        b = d["burrtools"]
        if disassembly(pieces_of(d), budget=20000) == COMES_APART:
            assert level(pieces_of(d)) in {levels[0] for levels in b["levels"]}, d["name"]
        else:
            assert b["solutions"] < b["assemblies"], d["name"]


def test_the_designs_the_prototype_could_not_settle_all_come_apart_in_burrtools():
    unsettled = [d for d in ORACLE["designs"] if d["name"].startswith("unsettled")]
    assert len(unsettled) == 20
    assert all(d["burrtools"]["solutions"] >= 1 for d in unsettled)


def test_puzzle_file_voxel_order():
    text = to_xmpuzzle([{(0, 0, 0), (1, 0, 0), (0, 1, 0)}, {(1, 1, 0), (1, 1, 1)}], ["a", "b"])
    assert '<voxel x="2" y="2" z="2" name="Result" type="0">####___#</voxel>' in text
    assert '<voxel x="2" y="2" z="1" name="a" type="0">###_</voxel>' in text
    assert '<voxel x="1" y="1" z="2" name="b" type="0">##</voxel>' in text

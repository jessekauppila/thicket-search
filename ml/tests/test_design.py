"""The design format: validation, round trips, and loading prototype data."""
import json
from pathlib import Path

import pytest

from thicket.design import FORMAT, Design, DesignError, load_prototype_file

REPO = Path(__file__).resolve().parents[2]
SHORTLIST = REPO / "docs" / "research" / "prototype" / "captive_shortlist.json"


def test_shortlist_loads_as_six_six_piece_designs():
    designs = load_prototype_file(SHORTLIST)
    assert [d.meta["name"] for d in designs] == list("ABCDEF")
    for d in designs:
        assert d.layout == "C6"
        assert d.labels == ("Z1", "Z2", "X1", "X2", "Y1", "Y2")
        assert len(d.stick_ids()) == 6


def test_the_prototype_id_is_kept_as_a_legacy_label():
    raw = json.loads(SHORTLIST.read_text(encoding="utf-8"))
    designs = load_prototype_file(SHORTLIST)
    assert [d.meta["legacy_id"] for d in designs] == [e["id"] for e in raw]
    assert all(d.id != d.meta["legacy_id"] for d in designs)


def test_save_and_load_round_trip(tmp_path):
    for d in load_prototype_file(SHORTLIST):
        path = tmp_path / f"{d.meta['name']}.json"
        d.save(path)
        back = Design.load(path)
        assert back == d
        assert back.id == d.id
        assert back.meta == d.meta
        assert json.loads(path.read_text(encoding="utf-8"))["format"] == FORMAT


def test_cells_given_as_lists_or_tuples_are_the_same_design():
    a = Design((frozenset([(0, 0, 0), (1, 0, 0)]),))
    b = Design.from_dict({"format": FORMAT, "pieces": [{"label": "P1", "cells": [[1, 0, 0], [0, 0, 0]]}]})
    assert a == b and a.id == b.id


@pytest.mark.parametrize("pieces, message", [
    ((), "at least one piece"),
    ((frozenset(),), "empty"),
    ((frozenset([(0, 0, 0), (2, 0, 0)]),), "connected"),
    ((frozenset([(0, 0, 0), (1, 1, 0)]),), "connected"),   # touching at an edge only
    ((frozenset([(0, 0, 0)]), frozenset([(0, 0, 0), (1, 0, 0)])), "overlap"),
])
def test_invalid_designs_are_rejected(pieces, message):
    with pytest.raises(DesignError, match=message):
        Design(pieces)


def test_duplicate_labels_are_rejected():
    with pytest.raises(DesignError, match="unique"):
        Design((frozenset([(0, 0, 0)]), frozenset([(1, 0, 0)])), labels=("a", "a"))


def test_wrong_format_tag_is_rejected():
    with pytest.raises(DesignError, match="format"):
        Design.from_dict({"format": "something-else/9", "pieces": []})

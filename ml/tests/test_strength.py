"""Link profiles, grades, and what rounding does to a key's joints."""
import pytest

from thicket import kaenel, strength
from thicket.layouts import LAYOUTS, neck

from test_portal import analysed, finalists
from test_twist import bar, portal_pieces


@pytest.mark.parametrize("number, links, grade", [
    (1, [4, 4, 4, 4, 4], "strong"),
    (256, [2, 2, 2, 2, 2], "strong"),
    (824, [2, 1, 1, 2, 4], "weak"),
    (928, [2, 1, 2, 1, 2], "weak"),
    (975, [4, 2, 1, 1, 2], "weak"),
    (1024, [2, 1, 1, 1, 2], "fragile"),
])
def test_the_classic_burrs_sticks(number, links, grade):
    stick = kaenel.cells(number)
    found = strength.stick_strength(stick, 0)
    assert found["links"] == links and found["grade"] == grade
    assert found["neck"] == neck(stick, 0) == min(links)


def test_portal_14_has_one_strong_stick():
    names, pieces, axes = portal_pieces(finalists()[0])
    found = strength.design_strength(pieces, axes, names)
    assert {n: s["links"] for n, s in found["sticks"].items()} == {
        "X1": [2, 2, 2, 1, 2], "X2": [3, 2, 2, 3, 4], "Y1": [3, 1, 1, 1, 3],
        "Y2": [2, 1, 1, 1, 2], "Z1": [3, 2, 2, 1, 2], "Z2": [2, 1, 1, 2, 2],
    }
    assert [n for n, s in found["sticks"].items() if s["grade"] == "strong"] == ["X2"]
    assert found["grade"] == "fragile" and found["strong_sticks"] == 1
    assert found["sticks"]["Y1"]["thin_run"] == 2 and found["sticks"]["X1"]["thin_run"] == 0


def test_a_cube_hanging_by_one_face_is_a_tab():
    stick = bar(2, 0, 0, 0, 5)
    assert strength.tabs(stick) == 0
    assert strength.tabs(stick | {(2, 0, 3)}) == 1
    assert strength.grade(stick | {(2, 0, 3)}, 2) == "weak"


def test_a_corner_neck_is_further_from_the_centre_line_than_a_centred_one():
    wide = bar(2, 0, 0, 0, 5)
    corner = wide - {c for c in wide if c[2] == 3 and (c[0], c[1]) != (0, 0)}
    assert strength.neck_offset(wide, 2) == 0.0
    assert strength.neck_offset(corner, 2) == pytest.approx(0.707, abs=0.001)


#: the write-up's table: key, finalist, turn, joints before, joints after
PIVOT_PROBLEM = [
    (0, "Z1", "centre", [3, 2, 2, 1, 2], [3.00, 1.56, 1.56, 0.78, 2.00]),
    (1, "Y2", "axle", [2, 1, 1, 1, 2], [1.94, 0.89, 0.83, 0.83, 2.00]),
    (5, "Z1", "centre", [3, 1, 1, 1, 2], [3.00, 0.78, 0.78, 0.78, 2.00]),
    (9, "Z2", "axle", [2, 1, 1, 1, 2], [1.94, 0.78, 0.78, 0.83, 2.00]),
]


def option_for(index, key, kind):
    finalist = finalists()[index]
    names, result = analysed(tuple(finalist["g"]))
    return names, result, next(o for o in result["options"] if names[o.key] == key and o.kind == kind
                               and list(o.trim_slices) == finalist["trim_slices"])


@pytest.mark.parametrize("index, key, kind, before, after", PIVOT_PROBLEM)
def test_rounding_cuts_into_the_keys_joints_as_the_write_up_measured(index, key, kind, before, after):
    _names, _result, option = option_for(index, key, kind)
    report = option.key_strength
    assert report["joints_before"] == before
    assert report["joints_after"] == pytest.approx(after, abs=0.011)
    assert report["grip"] == ["low", "high"]              # both ends stick out of the knot
    assert not report["passes_key_rule"] and report["tier"] == "single face"


def test_portal_14s_centre_key_fails_the_key_rule_on_one_joint_only():
    _names, _result, option = option_for(0, "Z1", "centre")
    report = option.key_strength
    assert report["joints_below_rule"] == [3]              # between the fourth and fifth slices
    assert report["turn_joint"] == 3 and report["turn_joint_before"] == 1
    assert report["turn_joint_after"] == pytest.approx(0.78, abs=0.011)
    assert report["turn_joint_is_thinnest"]
    # gripped by its other end the twist never reaches that joint
    assert report["turn_joint_best_end"] == pytest.approx(1.56, abs=0.011)
    assert report["weakest_share_of_section"] == pytest.approx(0.195, abs=0.005)


def test_options_come_strongest_key_first_and_portal_14_has_a_key_that_passes():
    names, result, _option = option_for(0, "Z1", "centre")
    joints = [o.key_strength["turn_joint_after"] for o in result["options"]]
    assert joints == sorted(joints, reverse=True)
    best = result["options"][0]
    assert names[best.key] == "X2" and best.kind == "centre" and best.door_depth == 4
    assert best.key_strength["passes_key_rule"] and best.key_strength["tier"] == "ideal"
    # but it is rounded on an end, where it shows, and it has three doors, not one
    assert best.ends_trimmed and len(best.door_positions) == 3


def test_the_key_rules_numbers_can_be_changed():
    _names, pieces, axes = portal_pieces(finalists()[0])
    _n, _result, option = option_for(0, "Z1", "centre")
    lenient = strength.key_report(pieces[option.key], axes[option.key], option.cut, 12,
                                  min_before=1, min_turn_joint=0.75)
    assert lenient["passes_key_rule"]


def test_a_stick_inside_a_closed_frame_cannot_be_gripped_and_one_in_an_open_frame_can():
    for name, expected in (("FW6-t1", (False, False)),):
        layout = LAYOUTS[name]()
        pieces = layout.build([owners[0] for _c, owners in layout.variable])
        assert strength.exposed_ends(pieces, 1, layout.axes[1]) == expected
    # the classic burr at home: every stick's ends stand clear
    for pieces, _order in list(kaenel.assemblies((1, 256, 824, 928, 975, 1024)))[:3]:
        for i in range(6):
            assert strength.exposed_ends(pieces, i, kaenel.AXES[i]) == (True, True)

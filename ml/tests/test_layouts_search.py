"""Layouts and the search that runs over them."""
import json
import random
from collections import Counter
from pathlib import Path

import pytest

from thicket import mechanism, search
from thicket.evaluator import CAPTIVE, explore
from thicket.layouts import EMPTY, LAYOUTS, classic_six, frame_weave, neck


def test_classic_six_matches_the_literature():
    layout = classic_six()
    assert layout.labels == ("Z1", "Z2", "X1", "X2", "Y1", "Y2")
    assert len(layout.variable) == 32                       # contested cells
    per_stick = Counter(o for _c, owners in layout.variable for o in owners)
    assert set(per_stick.values()) == {12}                  # removable cubes per stick
    assert sum(1 for _c, owners in layout.variable if len(owners) == 3) == 8
    assert all(len(f) == 12 for f in layout.fixed)


def test_neck_of_simple_sticks():
    full = frozenset((x, y, z) for x in (0, 1) for y in (0, 1) for z in range(6))
    assert neck(full, 2) == 4
    assert neck(full - {(0, 0, 3), (0, 1, 3), (1, 0, 3)}, 2) == 1


def test_frame_weave_shape():
    layout = frame_weave(travel=2)
    assert layout.labels[0] == "frame" and len(layout.labels) == 7
    assert layout.axes == (None, 0, 0, 1, 1, 2, 2)
    owners = Counter(len(o) for _c, o in layout.variable)
    assert owners[2] + owners[3] == 28                     # cells two or three sticks compete for
    assert all(0 not in o for _c, o in layout.variable)    # the frame is never up for design
    # more travel opens more cells to design
    assert len(frame_weave(travel=1).variable) < len(layout.variable)


def test_frame_designs_are_captive_and_only_slide_along_their_length():
    layout = frame_weave(travel=1)
    rng = random.Random(4)
    moving = 0
    for _ in range(25):
        genome = search.random_genome(layout, rng, 0.4)
        assert genome is not None
        pieces = layout.build(genome)
        assert layout.valid(pieces)
        result = explore(pieces, budget=2000)
        assert result.status == CAPTIVE
        moving += result.n_positions > 1
        for (group, axis) in result.labels():
            assert len(group) == 1                          # one stick at a time
            (stick,) = group
            assert layout.axes[stick] == axis               # along its own length
        for state in result.positions:
            assert all(abs(v) <= 1 for offset in state for v in offset)   # within the travel
    assert moving >= 10


def test_sticks_in_the_frame_keep_at_least_half_their_thickness():
    layout = frame_weave(travel=2)
    rng = random.Random(5)
    for _ in range(10):
        pieces = layout.build(search.random_genome(layout, rng, 0.5))
        for piece, axis in zip(pieces, layout.axes):
            if axis is not None:
                assert neck(piece, axis) >= 2


def test_mutation_keeps_designs_sound_and_changes_something():
    layout = classic_six()
    rng = random.Random(6)
    genome = search.random_genome(layout, rng, 0.15)
    for _ in range(50):
        new = search.mutate(layout, genome, rng)
        assert new is not None and new != genome
        assert layout.valid(layout.build(new))
        assert all(o == EMPTY or o in owners for (_c, owners), o in zip(layout.variable, new))
        genome = new


def test_size_bands():
    assert [search.size_band(n) for n in (1, 2, 4, 5, 8, 9, 16, 17)] == [0, 1, 2, 3, 3, 4, 4, 5]


def test_a_short_search_fills_niches_and_can_continue():
    layout = frame_weave(travel=1)
    first = search.run_island(layout, seed=1, seconds=1.5, budget=500, empty_share=0.4, elites=[])
    assert first["tried"] > 0 and len(first["archive"]) >= 2
    for genome, m in first["archive"]:
        assert search.niche(m) == search.niche(search.evaluate(layout, genome, 500))
    archive = {}
    assert search.merge(archive, first["archive"]) == len(first["archive"])
    assert search.merge(archive, first["archive"]) == 0     # nothing new the second time
    again = search.run_island(layout, seed=2, seconds=1.0, budget=500, empty_share=0.4,
                              elites=list(archive.values()))
    assert len(again["archive"]) >= len(first["archive"])


# --- saved search results --------------------------------------------------------

RESULTS = Path(__file__).resolve().parents[1] / "results" / "search"


@pytest.mark.parametrize("name, designs", [("c6-run1", 61), ("fw6_t1-run1", 50), ("fw6_t2-run1", 148)])
def test_saved_search_results_rebuild_into_sound_designs(name, designs):
    saved = json.loads((RESULTS / f"{name}.json").read_text(encoding="utf-8"))
    layout = LAYOUTS[saved["layout"]]()
    assert len(saved["genomes"]) == designs
    for genome in saved["genomes"]:
        assert len(genome) == len(layout.variable)
        assert layout.valid(layout.build(genome))


def test_the_classic_search_found_seven_true_circuits():
    saved = json.loads((RESULTS / "c6-run1.json").read_text(encoding="utf-8"))
    layout = LAYOUTS[saved["layout"]]()
    kinds = Counter()
    for genome in saved["genomes"]:
        result = explore(layout.build(genome))
        assert result.status == "captive"
        kinds[mechanism.movement_type(result)] += 1
    assert kinds == {"circuit": 7, "sequence": 23, "interlocked": 23, "slider": 6,
                     "independent sliders": 1, "locked": 1}


def test_most_frame_designs_need_their_end_walls():
    """With the tunnel ends open, only the other sticks can keep a stick in.
    Of the 50 designs kept by the one-cell search, 14 hold that way."""
    saved = json.loads((RESULTS / "fw6_t1-run1.json").read_text(encoding="utf-8"))
    closed, opened = frame_weave(travel=1), frame_weave(travel=1, open_ends=True)
    assert closed.variable == opened.variable and closed.fixed[1:] == opened.fixed[1:]
    status = Counter(explore(opened.build(genome), budget=20000).status for genome in saved["genomes"])
    assert status == {"captive": 14, "escapes": 36}



# --- doors in the search -------------------------------------------------------

def test_open_ended_layouts_decide_the_same_cells_as_the_closed_ones():
    from thicket.layouts import LAYOUTS
    closed, opened = LAYOUTS["FW6-t2"](), LAYOUTS["FW6-t2-open"]()
    assert opened.variable == closed.variable and opened.fixed[1:] == closed.fixed[1:]
    assert len(opened.fixed[0]) < len(closed.fixed[0])            # the tunnels run right through


def test_door_measures_find_the_key_that_lets_a_stick_out_of_an_open_frame():
    import json
    from pathlib import Path
    from thicket import search
    from thicket.layouts import LAYOUTS
    saved = json.loads((Path(__file__).resolve().parents[1] / "results" / "search"
                        / "fw6_t2-run1.json").read_text(encoding="utf-8"))
    layout = LAYOUTS["FW6-t2-open"]()
    genome = tuple(saved["genomes"][141])
    plain = search.evaluate(layout, genome, 1500)
    assert plain is not None and "door_outcome" not in plain and len(search.niche(plain)) == 4
    m = search.evaluate(layout, genome, 1500, doors=True)
    assert m["positions"] == plain["positions"] == 10
    assert (m["door_outcome"], m["door_key"], m["door_count"], m["door_depth"], m["opens_in"]) == \
        (search.OPENS, "Y2", 1, 1, 3)
    assert not m["door_at_home"] and m["blind_find"] == 10 * 12
    assert m["score"] == round(plain["score"] + m["door_score"], 2)
    assert search.niche(m)[2:5] == (search.OPENS, 1, 0)
    # a design that slides apart with the ends open is not kept at all
    assert search.evaluate(layout, tuple(saved["genomes"][22]), 1500, doors=True) is None


def test_frameless_layouts_share_one_builder_and_the_classic_six_is_unchanged():
    from thicket.layouts import LAYOUTS
    six, long_six, nine = LAYOUTS["C6"](), LAYOUTS["C6-long"](), LAYOUTS["C9"]()
    assert len(six.variable) == 32 and all(len(f) == 12 for f in six.fixed)
    # longer sticks contest the same cells; only the ends grow
    assert [c for c, _o in long_six.variable] == [c for c, _o in six.variable]
    assert all(len(f) == 28 for f in long_six.fixed)
    assert nine.n_pieces == 9 and len(nine.variable) == 56 and None not in nine.axes
    # giving every contested cell to its first owner makes the three Z sticks whole
    pieces = nine.build([owners[0] for _c, owners in nine.variable])
    assert [len(p) for p in pieces[:3]] == [32, 32, 32]
    assert sum(len(p) for p in pieces) == len(set().union(*pieces))


def test_a_layout_in_threes_always_gives_three_shapes_three_times_each():
    import random
    from thicket import search
    from thicket.layouts import LAYOUTS
    nine = LAYOUTS["C9-threes"]()
    rng = random.Random(3)
    genome = search.random_genome(nine, rng, 0.2)
    pieces = nine.build(genome)
    assert sum(len(p) for p in pieces) == len(set().union(*pieces))
    assert search.shape_measures(nine, pieces)["shapes"] <= 3
    assert search.shape_measures(nine, pieces)["symmetries"] >= 3


def test_copying_a_shape_never_adds_shapes_and_keeps_sticks_sound():
    import json
    import random
    from pathlib import Path
    from thicket import search
    from thicket.layouts import LAYOUTS
    nine = LAYOUTS["C9"]()
    saved = json.loads((Path(__file__).resolve().parents[1] / "results" / "search" / "c9-doors1.json").read_text())
    genome, rng = tuple(saved["genomes"][0]), random.Random(2)
    before = search.shape_measures(nine, nine.build(genome))["shapes"]
    for _ in range(30):
        genome = search.copy_shape(nine, genome, rng) or genome
    assert nine.valid(nine.build(genome))
    assert search.shape_measures(nine, nine.build(genome))["shapes"] < before


def test_a_fitted_key_is_round_on_few_slices_and_says_whether_its_ends_are_square():
    import json
    from pathlib import Path
    from thicket import search
    from thicket.layouts import LAYOUTS
    six = LAYOUTS["C6"]()
    saved = json.loads((Path(__file__).resolve().parents[1] / "results" / "search" / "c6-doors1.json").read_text())
    m = search.evaluate(six, tuple(saved["genomes"][0]), 1500, search.FIT)
    assert m["door_outcome"] == search.OPENS and m["door_depth"] == 8
    assert m["key_slices"] == [1, 2, 3] and m["square_ends"] and m["rounded_slices"] < m["key_length"]


def test_mirroring_sticks_brings_a_design_nearer_to_symmetric():
    import json
    import random
    from pathlib import Path
    from thicket import search
    from thicket.layouts import LAYOUTS
    nine = LAYOUTS["C9"]()
    saved = json.loads((Path(__file__).resolve().parents[1] / "results" / "search" / "c9-doors1.json").read_text())
    genome, rng = tuple(saved["genomes"][0]), random.Random(2)
    before = search.shape_measures(nine, nine.build(genome))
    assert before["sticks"] == 9 and 0 <= before["sticks_matched"] <= 9
    for _ in range(40):
        genome = search.mirror_stick(nine, genome, rng) or genome
    assert nine.valid(nine.build(genome))
    assert search.shape_measures(nine, nine.build(genome))["sticks_matched"] > before["sticks_matched"]


def test_outer_layout_keeps_six_sticks_symmetric_and_leaves_the_middle_free():
    import random
    from thicket import search
    from thicket.layouts import LAYOUTS
    outer, rng = LAYOUTS["C9-outer"](), random.Random(3)
    seen = set()
    for _ in range(6):
        genome = search.random_genome(outer, rng, 0.2)
        assert genome is not None
        pieces = outer.build(genome)
        assert sum(len(p) for p in pieces) == len(set().union(*pieces))      # no cell given twice
        assert outer.valid(pieces)
        measures = search.shape_measures(outer, pieces)
        assert measures["sticks_matched"] >= 6
        seen.add(measures["shapes"])
    assert max(seen) > 3                                                     # the middle sticks are free to differ


def test_hidden_round_part_and_the_key_as_its_own_shape():
    import json
    from pathlib import Path
    from thicket import search
    from thicket.layouts import LAYOUTS
    outer = LAYOUTS["C9-outer"]()
    saved = json.loads((Path(__file__).resolve().parents[1] / "results" / "search" / "c9_outer-1.json").read_text())
    hidden = search.evaluate(outer, tuple(saved["genomes"][11]), 1500, search.FIT)
    showing = search.evaluate(outer, tuple(saved["genomes"][0]), 1500, search.FIT)
    assert hidden["round_showing"] == 0 and showing["round_showing"] > 0
    # the key is an outer stick with two twins; rounded, it is a shape of its own
    pieces = outer.build(tuple(saved["genomes"][11]))
    key = outer.labels.index(hidden["door_key"])
    assert search.shape_measures(outer, pieces, key)["shapes"] == search.shape_measures(outer, pieces)["shapes"] + 1


def test_hand_and_magnet_measures_on_a_known_design():
    import json
    from pathlib import Path
    from thicket import search
    from thicket.layouts import LAYOUTS
    outer = LAYOUTS["C9-outer"]()
    saved = json.loads((Path(__file__).resolve().parents[1] / "results" / "search" / "c9_outer-1.json").read_text())
    m = search.evaluate(outer, tuple(saved["genomes"][11]), 1500, search.FIT)
    # the door is reached one stick at a time: two moves along x, two along z, two along y
    assert m["door_carry"] == 1 and m["hand_door"] == 6
    assert [axis for _stick, axis, _sign in m["hand_route"]] == ["x", "x", "z", "z", "y", "y"]
    assert m["route_rhythm"] == 2 and m["route_axes"] == 3
    assert m["click_pairs"] >= 1                       # Z3 and X2 sit together only at home
    # the circuit needs four sticks carried at once on the way to its door
    assert search.evaluate(outer, tuple(saved["genomes"][0]), 1500, search.FIT)["door_carry"] == 4


def test_grouped_routes_have_a_rhythm_and_route_marks_are_recorded():
    import json
    from pathlib import Path
    from thicket import search
    from thicket.layouts import LAYOUTS
    saved = json.loads((Path(__file__).resolve().parents[1] / "results" / "search" / "c9-sym4.json").read_text())
    layout = LAYOUTS["C9"]()
    # fourteen pushes in groups: three along z, three along y, three along z, five along y
    m = search.evaluate(layout, tuple(saved["genomes"][5]), 1500, search.FIT)
    assert m["hand_door"] == 14 and m["route_rhythm"] == 2
    assert m["route_stops"] == 14 and m["route_marks"] == 0
    # two of this design's five stops could be marked by an attracting pair of faces
    m = search.evaluate(layout, tuple(saved["genomes"][708]), 1500, search.FIT)
    assert (m["route_marks"], m["route_stops"]) == (2, 5)


def test_mirror_nine_stick_layouts_give_handed_twins():
    import random
    from thicket import search
    from thicket.geometry import SYMMETRIES, canonical_form
    from thicket.layouts import LAYOUTS
    for name, groups in (("C9-point", [("Z1", "Z3"), ("X1", "X3"), ("Y1", "Y3")]),
                         ("C9-six", [("Z1", "Z3", "X1", "X3", "Y1", "Y3")])):
        layout = LAYOUTS[name]()
        rng, made = random.Random(3), 0
        for _ in range(8):
            genome = search.random_genome(layout, rng, 0.3)
            if genome is None:
                continue
            made += 1
            pieces = layout.build(genome)
            shape = {label: canonical_form([piece], SYMMETRIES) for label, piece in zip(layout.labels, pieces)}
            assert all(len({shape[label] for label in group}) == 1 for group in groups)
            assert len(set().union(*pieces)) == sum(len(piece) for piece in pieces)      # no cell used twice
        assert made >= 4


def test_a_kit_counts_the_sticks_already_owned():
    REPO = Path(__file__).resolve().parents[2]
    kit = json.loads((REPO / "ml/configs/kit_favourite.json").read_text())
    genome = json.loads((REPO / "ml/results/search/c9_outer-4.json").read_text())["genomes"][1]
    layout = LAYOUTS["C9-outer"]()
    plain = search.evaluate(layout, tuple(genome), 1500, "fit")
    owned = search.evaluate(layout, tuple(genome), 1500, "fit", kit)
    assert (owned["kit_sticks"], owned["kit_missing"]) == (9, 0)
    assert "kit_sticks" not in plain and owned["score"] == plain["score"] + 13.5
    assert search.niche(owned)[:-2] == search.niche(plain) and search.niche(owned)[-2:] == (0, False)
    # the favourite is the toy the kit already builds, so it is not a new way to play
    assert search.route_shape(owned["hand_route"]) == kit["toys"][0]["route"] and owned["kit_new_play"] is False
    assert search.route_shape([("Y3", 2, 1), ("Y2", 2, 1), ("Y2", 1, -1)]) == "0a 1a 1b"
    # a rounded key does not stand in for a square stick: take the key away and one is missing
    short = search.evaluate(layout, tuple(genome), 1500, "fit", {"sticks": kit["sticks"]})
    assert (short["kit_sticks"], short["kit_missing"]) == (8, 1)


def test_worlds_and_refrains_are_counted():
    REPO = Path(__file__).resolve().parents[2]
    layout = LAYOUTS["C9"]()
    # the favourite: the key turns either way from home, and only one way holds anything new
    genome = json.loads((REPO / "ml/results/search/c9_outer-4-as-c9.json").read_text())["genomes"][1]
    m = search.evaluate(layout, tuple(genome), 1500, "fit")
    assert m["world_new"] == [161, 78, 0] and m["worlds"] == 2
    assert (m["route_refrain"], m["route_answer"]) == (0, 0)
    # a chain of four worlds, the key going all the way round
    genome = json.loads((REPO / "ml/results/search/c9_kit-2.json").read_text())["genomes"][1832]
    m = search.evaluate(layout, tuple(genome), 1500, "fit")
    assert m["world_new"] == [41, 47, 73, 6] and m["worlds"] == 4
    route = [("Z1", "x", 1), ("Z2", "x", 1), ("Y1", "z", 1), ("Z1", "x", 1), ("Z2", "x", 1)]
    assert search.route_refrain(route) == {"route_refrain": 2, "route_answer": 2}
    assert search.route_refrain(route[:3] + [("Z1", "y", 1), ("Z2", "y", 1)]) == {"route_refrain": 0, "route_answer": 2}


def test_further_hidden_keys_are_fitted():
    REPO = Path(__file__).resolve().parents[2]
    layout = LAYOUTS["C9"]()
    genomes = json.loads((REPO / "ml/results/search/c9_worlds-1.json").read_text())["genomes"]
    # a second key that turns only once the first has, and adds a world
    m = search.evaluate(layout, tuple(genomes[54]), 1500, "fit-keys")
    assert (m["door_key"], m["keys"], m["extra_keys"]) == ("Y1", 2, [["Y3", [3, 4]]])
    assert (m["keys_outcome"], m["keys_in_turn"], m["worlds"]) == ("worlds", True, 3)
    # two keys in turn open a toy that either one alone leaves shut
    m = search.evaluate(layout, tuple(genomes[53]), 1500, "fit-keys")
    assert (m["keys"], m["extra_keys"], m["keys_outcome"], m["keys_in_turn"]) == (2, [["Y2", [3]]], "opens", True)
    # the plain fitted search is unchanged
    assert "keys" not in search.evaluate(layout, tuple(genomes[53]), 1500, "fit")

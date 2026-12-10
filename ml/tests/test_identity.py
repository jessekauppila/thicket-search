"""Identity rules: what must share an ID, what must not, and IDs that are frozen."""
import random
from pathlib import Path

import pytest

from thicket import identity
from thicket.design import Design, DesignError, from_prototype, load_prototype_file
from thicket.geometry import (
    ROTATIONS, SYMMETRIES, apply, canonical_form, determinant, is_chiral, transform, translate,
)

REPO = Path(__file__).resolve().parents[2]
SHORTLIST = REPO / "docs" / "research" / "prototype" / "captive_shortlist.json"

MIRROR = ((0, 1, 2), (-1, 1, 1))

# A flat L: equal to its mirror image.
L_FLAT = [(0, 0, 0), (1, 0, 0), (2, 0, 0), (0, 1, 0)]
# A 3D "screw" of four cells: differs from its mirror image.
SCREW = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (1, 1, 1)]


def shortlist():
    return load_prototype_file(SHORTLIST)


def scrambled(pieces, rng, symmetries=SYMMETRIES):
    """A copy that is rotated/mirrored, moved, and has its pieces reordered."""
    out = transform(rng.choice(symmetries), pieces)
    out = translate(out, tuple(rng.randint(-9, 9) for _ in range(3)))
    rng.shuffle(out)
    return out


# --- the symmetry group -------------------------------------------------

def test_there_are_48_symmetries_and_24_rotations():
    assert len(set(SYMMETRIES)) == 48
    assert len(ROTATIONS) == 24
    assert sum(1 for s in SYMMETRIES if determinant(s) == -1) == 24


def test_symmetries_are_distinct_maps_and_closed():
    probe = [(1, 2, 3), (0, 0, 1), (5, -1, 2)]
    images = {tuple(apply(s, c) for c in probe) for s in SYMMETRIES}
    assert len(images) == 48
    for a in ROTATIONS:
        for b in ROTATIONS:
            assert tuple(apply(a, apply(b, c)) for c in probe) in {
                tuple(apply(r, c) for c in probe) for r in ROTATIONS
            }


# --- designs --------------------------------------------------------------

def test_rotated_mirrored_moved_and_reordered_copies_share_a_design_id():
    rng = random.Random(7)
    for design in shortlist():
        for _ in range(12):
            assert identity.design_id(scrambled(design.pieces, rng)) == design.id


def test_rotated_copies_share_the_handed_id():
    rng = random.Random(8)
    for design in shortlist():
        for _ in range(6):
            assert identity.design_handed_id(scrambled(design.pieces, rng, ROTATIONS)) == design.handed_id


def test_a_mirror_image_keeps_the_id_and_flips_the_hand():
    for design in shortlist():
        mirror = transform(MIRROR, design.pieces)
        assert identity.design_id(mirror) == design.id
        if design.handedness == "none":
            assert identity.design_handed_id(mirror) == design.handed_id
        else:
            assert identity.design_handed_id(mirror) != design.handed_id
            assert {design.handedness, identity.handedness(mirror)} == {"a", "b"}


def test_changing_one_cell_changes_the_design_id():
    for design in shortlist():
        pieces = [set(p) for p in design.pieces]
        # remove an end cell from the first piece that leaves it connected
        for cell in sorted(pieces[0]):
            trial = [frozenset(pieces[0] - {cell})] + [frozenset(p) for p in pieces[1:]]
            try:
                Design(tuple(trial), design.labels)
            except DesignError:
                continue
            assert identity.design_id(trial) != design.id
            break
        else:
            pytest.fail("no removable cell found")


def test_moving_a_cell_between_pieces_changes_the_design_id():
    a = [frozenset([(0, 0, 0), (1, 0, 0)]), frozenset([(2, 0, 0), (3, 0, 0), (4, 0, 0)])]
    b = [frozenset([(0, 0, 0), (1, 0, 0), (2, 0, 0)]), frozenset([(3, 0, 0), (4, 0, 0)])]
    c = [frozenset([(0, 0, 0)]), frozenset([(1, 0, 0), (2, 0, 0), (3, 0, 0), (4, 0, 0)])]
    assert identity.design_id(a) == identity.design_id(b)   # b is a turned around
    assert identity.design_id(a) != identity.design_id(c)


def test_labels_layout_and_meta_do_not_affect_ids():
    design = shortlist()[0]
    other = Design(design.pieces, tuple(f"x{i}" for i in range(6)), layout="other", meta={"k": 1})
    assert other.id == design.id and other.handed_id == design.handed_id


def test_shortlist_designs_are_all_distinct():
    ids = [d.id for d in shortlist()]
    assert len(set(ids)) == 6


# --- sticks -----------------------------------------------------------------

def test_stick_ids_ignore_rotation_mirror_and_position():
    rng = random.Random(9)
    for design in shortlist():
        for piece in design.pieces:
            for _ in range(4):
                (copy,) = scrambled([piece], rng)
                assert identity.stick_id(copy) == identity.stick_id(piece)


def test_handed_stick_ids_tell_mirror_images_apart():
    (mirror,) = transform(MIRROR, [SCREW])
    assert is_chiral([SCREW])
    assert identity.stick_id(mirror) == identity.stick_id(SCREW)
    assert identity.stick_handed_id(mirror) != identity.stick_handed_id(SCREW)
    assert {identity.handedness([SCREW]), identity.handedness([mirror])} == {"a", "b"}

    (mirror,) = transform(MIRROR, [L_FLAT])
    assert not is_chiral([L_FLAT])
    assert identity.stick_handed_id(mirror) == identity.stick_handed_id(L_FLAT)
    assert identity.handedness([L_FLAT]) == "none"


def test_a_stick_id_does_not_depend_on_which_design_it_is_in():
    stick = frozenset(L_FLAT)
    d1 = Design((stick, frozenset([(5, 5, 5)])))
    d2 = Design((frozenset([(9, 9, 9), (9, 9, 8)]), frozenset(translate([stick], (3, 3, 3))[0])))
    assert identity.stick_id(stick) in d1.stick_ids().values()
    assert identity.stick_id(stick) in d2.stick_ids().values()


# --- frozen IDs ---------------------------------------------------------------
# These must never change. If a test here fails, the ID scheme was altered:
# give the new scheme a new SCHEME tag instead of editing these values.

GOLDEN_DESIGN_IDS = {
    "A": "d7d25bd5eee587f68ef88",
    "B": "dfad934a85fddd4a746ec",
    "C": "dd57bd82caea258adfda5",
    "D": "d79f8a7fde38fceb6995b",
    "E": "d1f7bf6555c52e68ba24e",
    "F": "d6eab6ebac2d0e555e300",
}
GOLDEN_STICK_IDS = {
    "L_FLAT": "s2c22de22fa3c85032d1f",
    "SCREW": "s0d5f4dcd5ad303829f9b",
}


def test_shortlist_design_ids_are_frozen():
    got = {d.meta["name"]: d.id for d in shortlist()}
    assert got == GOLDEN_DESIGN_IDS


def test_reference_stick_ids_are_frozen():
    assert identity.stick_id(L_FLAT) == GOLDEN_STICK_IDS["L_FLAT"]
    assert identity.stick_id(SCREW) == GOLDEN_STICK_IDS["SCREW"]


def test_canonical_form_is_at_the_origin_and_sorted():
    form = canonical_form([[(5, 5, 5), (6, 5, 5)], [(5, 6, 5)]])
    cells = [c for piece in form for c in piece]
    assert min(c[0] for c in cells) == min(c[1] for c in cells) == min(c[2] for c in cells) == 0
    assert list(form) == sorted(form)


# --- keys and readable spellings ------------------------------------------

def _favourite():
    """The favourite twist portal: c9_outer-4 #1, key X1 round at slices 3 and 4."""
    import json
    from thicket.layouts import LAYOUTS
    layout = LAYOUTS["C9-outer"]()
    genome = json.loads((REPO / "ml/results/search/c9_outer-4.json").read_text())["genomes"][1]
    pieces = layout.build(genome)
    key = layout.labels.index("X1")
    return layout, pieces, key, identity.round_cells(pieces[key], layout.axes[key], [3, 4])


def test_a_whole_stick_spells_all_f_and_rotated_copies_spell_the_same():
    whole = [(x, y, z) for x in range(2) for y in range(2) for z in range(8)]
    assert identity.stick_spelling(whole) == "FFFFFFFF"
    rng = random.Random(3)
    _layout, pieces, _key, _rounded = _favourite()
    for piece in pieces:
        text = identity.stick_spelling(piece)
        assert len(text) == 8 and text[0] == "F" and text[-1] == "F"
        for _ in range(6):
            (copy,) = scrambled([piece], rng, ROTATIONS)
            assert identity.stick_spelling(copy) == text


def test_spellings_tell_printable_parts_apart_exactly_as_handed_ids_do():
    _layout, pieces, _key, _rounded = _favourite()
    by_id = {identity.stick_handed_id(p): identity.stick_spelling(p) for p in pieces}
    assert len(set(by_id.values())) == len(by_id)
    (mirror,) = transform(MIRROR, [SCREW])
    assert identity.stick_spelling(SCREW) != identity.stick_spelling(mirror)
    with pytest.raises(ValueError):
        identity.stick_spelling([(x, y, 0) for x in range(3) for y in range(3)])


def test_a_key_is_named_by_its_round_slices_and_changes_the_toy_id():
    layout, pieces, key, rounded = _favourite()
    text = identity.stick_spelling(pieces[key], rounded)
    assert text.startswith(identity.stick_spelling(pieces[key])) and text.endswith(("-R45",))
    elsewhere = identity.round_cells(pieces[key], layout.axes[key], [2, 3])
    assert identity.key_id(pieces[key], rounded) != identity.key_id(pieces[key], elsewhere)
    assert identity.toy_id(pieces, rounded) != identity.toy_id(pieces, elsewhere)
    other = identity.round_cells(pieces[key + 1], layout.axes[key + 1], [3, 4])
    assert identity.toy_id(pieces, rounded) != identity.toy_id(pieces, other)
    rng = random.Random(5)
    for _ in range(4):
        copy = scrambled([*pieces, rounded], rng)
        marked = next(p for p in copy if any(p < q for q in copy))
        rest = [p for p in copy if p is not marked]
        assert identity.toy_id(rest, marked) == identity.toy_id(pieces, rounded)
    assert identity.design_id(pieces) == "d2bbe4f1e45eb669a76d5"
    # frozen: the favourite's names and IDs must never change under this scheme
    assert identity.toy_id(pieces, rounded) == "t505a94eedc10974da11a"
    assert identity.key_handed_id(pieces[key], rounded) == "k38992358477f4afbab24"
    assert text == "FFF1DFFF-R45"
    assert sorted({identity.stick_spelling(p) for p in pieces}) == ["F115331F", "F151117F", "FFF15FFF", "FFF1DFFF"]

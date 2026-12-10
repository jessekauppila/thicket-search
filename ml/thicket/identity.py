"""Stable IDs derived from geometry.

Rules (see docs/superpowers/specs/2026-11-24-phase1-foundation-design.md):

- A Design ID depends only on the shape at home: which cells each piece holds.
  Rotated, mirrored, translated and piece-reordered copies share an ID.
- A Stick ID is the same idea for one piece on its own.
- Each also has a "handed" ID that tells a shape from its mirror image, because
  a mirrored stick is a different part to print.
- IDs never change. The scheme tag below is hashed in, so a future rule change
  must use a new tag and produce visibly new IDs rather than silently reusing
  old ones. Golden tests pin the IDs of the stage-B shortlist.

IDs are keys. Names and codes are labels and live elsewhere.
"""
from __future__ import annotations

import hashlib
from typing import Iterable

from .geometry import ROTATIONS, SYMMETRIES, CanonicalForm, Cell, canonical_form, transform

SCHEME = "thicket-shape-v1"
ID_HEX_LENGTH = 20  # 80 bits: collisions are not a practical concern below ~10^11 shapes

_MIRROR = ((0, 1, 2), (-1, 1, 1))


def _digest(kind: str, form: CanonicalForm) -> str:
    text = ";".join(",".join(f"{x}.{y}.{z}" for x, y, z in piece) for piece in form)
    h = hashlib.sha256(f"{SCHEME}|{kind}|{text}".encode("ascii")).hexdigest()
    return h[:ID_HEX_LENGTH]


def design_id(pieces: Iterable[Iterable[Cell]]) -> str:
    """ID shared by a design and all its rotated and mirrored copies."""
    return "d" + _digest("design", canonical_form(pieces, SYMMETRIES))


def design_handed_id(pieces: Iterable[Iterable[Cell]]) -> str:
    """ID shared by rotated copies only; a mirror image gets a different one
    unless the design is its own mirror image."""
    return "d" + _digest("design-handed", canonical_form(pieces, ROTATIONS))


def stick_id(cells: Iterable[Cell]) -> str:
    """ID of one stick shape, shared with its rotated and mirrored copies."""
    return "s" + _digest("stick", canonical_form([cells], SYMMETRIES))


def stick_handed_id(cells: Iterable[Cell]) -> str:
    """ID of one printable part: rotated copies share it, mirror images do not."""
    return "s" + _digest("stick-handed", canonical_form([cells], ROTATIONS))


def handedness(pieces: Iterable[Iterable[Cell]]) -> str:
    """'none' if the shape equals its mirror image, otherwise 'a' or 'b'.

    'a' is whichever of the two mirror forms has the smaller canonical form, so
    the label is stable and a shape and its mirror always get opposite labels.
    """
    pieces = [frozenset(p) for p in pieces]
    mine = canonical_form(pieces, ROTATIONS)
    other = canonical_form(transform(_MIRROR, pieces), ROTATIONS)
    if mine == other:
        return "none"
    return "a" if mine < other else "b"


# --- keys, and names a person can check against the part ------------------

def round_cells(cells: Iterable[Cell], axis: int, slices: Iterable[int]) -> frozenset:
    """The cells of a key that are printed round: `slices` count along the
    stick's long axis from its low end, as the door search records them."""
    cells = frozenset(cells)
    low, chosen = min(c[axis] for c in cells), set(slices)
    return frozenset(c for c in cells if c[axis] - low in chosen)


def key_id(cells: Iterable[Cell], rounded: Iterable[Cell]) -> str:
    """ID of a key: a stick shape plus which of its cells are round. Rotated
    and mirrored copies share it."""
    return "k" + _digest("key", canonical_form([cells, rounded], SYMMETRIES))


def key_handed_id(cells: Iterable[Cell], rounded: Iterable[Cell]) -> str:
    """ID of one printable key: rotated copies share it, mirror images do not."""
    return "k" + _digest("key-handed", canonical_form([cells, rounded], ROTATIONS))


def toy_id(pieces: Iterable[Iterable[Cell]], rounded: Iterable[Cell]) -> str:
    """ID of a design together with its key's round cells. Two toys with the
    same sticks at home but a different key, or a key rounded in a different
    place, get different IDs; rotated and mirrored copies share one."""
    return "t" + _digest("toy", canonical_form([*pieces, rounded], SYMMETRIES))


def toy_handed_id(pieces: Iterable[Iterable[Cell]], rounded: Iterable[Cell]) -> str:
    """As toy_id, but a mirror image gets a different ID."""
    return "t" + _digest("toy-handed", canonical_form([*pieces, rounded], ROTATIONS))


def stick_spelling(cells: Iterable[Cell], rounded: Iterable[Cell] = ()) -> str:
    """A name read off the part itself: one character per slice along the
    stick, saying which of the four cubes of that slice are there.

    Each character is a hex digit, the sum of 1, 2, 4 and 8 for the four
    corners of the slice (looking along the stick: 1 and 2 on the bottom row,
    4 and 8 above them). F is a whole slice, 0 an empty one, and 3, 5, A and C
    are half slices. A key adds "-R" and its round slices counted from 1, as
    in "FFF33FFF-R45".

    Of all the ways to hold the stick, the one whose spelling sorts first is
    used, so the spelling names the printable part: rotated copies spell the
    same and a mirror image spells differently unless the stick is its own
    mirror image. Only for sticks, at most two cubes wide and two high.
    """
    cells, rounded = frozenset(cells), frozenset(rounded)
    if not cells or not rounded <= cells:
        raise ValueError("a spelling needs a stick, and round cells that belong to it")
    best = None
    for sym in ROTATIONS:
        stick, marked = transform(sym, [cells, rounded])
        lo = [min(c[a] for c in stick) for a in range(3)]
        size = [max(c[a] for c in stick) - lo[a] + 1 for a in range(3)]
        if size[0] > 2 or size[1] > 2:
            continue
        # a stick one cube wide can sit on either side of its slot
        for dx in range(3 - size[0]):
            for dy in range(3 - size[1]):
                digits = [0] * size[2]
                for x, y, z in stick:
                    digits[z - lo[2]] += 1 << ((x - lo[0] + dx) + 2 * (y - lo[1] + dy))
                slices = tuple(sorted({z - lo[2] + 1 for _x, _y, z in marked}))
                found = ("".join("%X" % d for d in digits), slices)
                if best is None or found < best:
                    best = found
    if best is None:
        raise ValueError("not a stick: more than two cubes wide in every direction but one")
    text, slices = best
    return text + ("-R" + ("" if len(text) < 10 else ".").join(str(s) for s in slices) if slices else "")

"""Cell-set geometry on the cubic grid: symmetries and canonical forms.

A cell is an (x, y, z) tuple of ints. A shape is a collection of pieces, each a
set of cells. Nothing here knows about layouts, sticks or movement.
"""
from __future__ import annotations

from itertools import permutations, product
from typing import Iterable

Cell = tuple[int, int, int]
Piece = frozenset  # frozenset[Cell]

# A symmetry is (perm, signs): new[a] = signs[a] * old[perm[a]].
Symmetry = tuple[tuple[int, int, int], tuple[int, int, int]]

FACE_DIRS: tuple[Cell, ...] = (
    (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1),
)


def _perm_parity(perm: tuple[int, int, int]) -> int:
    inversions = sum(1 for i in range(3) for j in range(i) if perm[j] > perm[i])
    return -1 if inversions % 2 else 1


def determinant(sym: Symmetry) -> int:
    """+1 for a rotation, -1 for a mirror image."""
    perm, signs = sym
    return _perm_parity(perm) * signs[0] * signs[1] * signs[2]


#: All 48 symmetries of the cube (24 rotations and 24 mirror images).
SYMMETRIES: tuple[Symmetry, ...] = tuple(
    (perm, signs)
    for perm in permutations(range(3))
    for signs in product((1, -1), repeat=3)
)
#: The 24 proper rotations.
ROTATIONS: tuple[Symmetry, ...] = tuple(s for s in SYMMETRIES if determinant(s) == 1)


def apply(sym: Symmetry, cell: Cell) -> Cell:
    perm, signs = sym
    return (signs[0] * cell[perm[0]], signs[1] * cell[perm[1]], signs[2] * cell[perm[2]])


def transform(sym: Symmetry, pieces: Iterable[Iterable[Cell]]) -> list[frozenset]:
    return [frozenset(apply(sym, c) for c in piece) for piece in pieces]


def translate(pieces: Iterable[Iterable[Cell]], offset: Cell) -> list[frozenset]:
    dx, dy, dz = offset
    return [frozenset((x + dx, y + dy, z + dz) for x, y, z in piece) for piece in pieces]


def is_connected(cells: Iterable[Cell]) -> bool:
    """True if the cells form one face-connected solid."""
    cells = set(cells)
    if not cells:
        return False
    start = next(iter(cells))
    seen = {start}
    stack = [start]
    while stack:
        x, y, z = stack.pop()
        for dx, dy, dz in FACE_DIRS:
            n = (x + dx, y + dy, z + dz)
            if n in cells and n not in seen:
                seen.add(n)
                stack.append(n)
    return len(seen) == len(cells)


CanonicalForm = tuple[tuple[Cell, ...], ...]


def _normalized(pieces: list[frozenset]) -> CanonicalForm:
    """Move the shape's lowest corner to the origin; sort cells and pieces."""
    lo = [min(c[a] for piece in pieces for c in piece) for a in range(3)]
    return tuple(sorted(
        tuple(sorted((x - lo[0], y - lo[1], z - lo[2]) for x, y, z in piece))
        for piece in pieces
    ))


def canonical_form(pieces: Iterable[Iterable[Cell]],
                   symmetries: tuple[Symmetry, ...] = SYMMETRIES) -> CanonicalForm:
    """The smallest normalized form of the shape over the given symmetries.

    Two shapes get the same canonical form exactly when one can be turned into
    the other by one of the symmetries plus a translation, ignoring piece order.
    """
    pieces = [frozenset(p) for p in pieces]
    return min(_normalized(transform(sym, pieces)) for sym in symmetries)


def is_chiral(pieces: Iterable[Iterable[Cell]]) -> bool:
    """True if the shape differs from its mirror image (it is "handed")."""
    pieces = [frozenset(p) for p in pieces]
    mirror = transform(((0, 1, 2), (-1, 1, 1)), pieces)
    return canonical_form(pieces, ROTATIONS) != canonical_form(mirror, ROTATIONS)

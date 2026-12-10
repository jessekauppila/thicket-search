"""Standard six-piece burr sticks by their Kaenel numbers, and their assemblies.

A notchable 2x2x6 burr stick is numbered 1 to 4096: the number minus one is a
set of twelve bits, one per cube that may be cut out of the middle four
slices. Piece 1 is the plain stick, piece 1024 has ten cubes cut. The bit
layout is the one documented on Rob's Puzzle Page and used by puzzlecad.

Sticks here are in *local* cells (along, a, c): `along` runs 0 to 5 down the
stick and (a, c) is the place in its 2x2 cross-section.

`assemblies` puts six sticks into the classic burr. The burr's slots are the
conventional arrangement (the same one the twist portal prototype uses), not
`layouts.classic_six`, which is its mirror image: piece numbers are handed, so
the two do not always assemble alike.
"""
from __future__ import annotations

from typing import Iterator, Sequence

from .geometry import Cell

LENGTH = 6
FULL = frozenset((along, a, c) for along in range(LENGTH) for a in range(2) for c in range(2))

#: slot name -> (axis, low corner of the 2x2 column on its first and second local cross axes)
SLOTS = {"X1": (0, 2, 1), "X2": (0, 2, 3), "Y1": (1, 2, 1), "Y2": (1, 2, 3), "Z1": (2, 2, 1), "Z2": (2, 2, 3)}


def cells(number: int) -> frozenset:
    """Local cells of the stick with this Kaenel number."""
    if not 1 <= number <= 4096:
        raise ValueError("Kaenel numbers run from 1 to 4096")
    bits = number - 1
    out = set(FULL)
    for b in range(12):
        if bits >> b & 1:
            if b < 4:
                out.discard((1 + b, 0, 1))
            elif b < 8:
                out.discard((b - 3, 1, 1))
            elif b < 10:
                out.discard((b - 6, 0, 0))
            else:
                out.discard((b - 8, 1, 0))
    return frozenset(out)


def orientations(stick: frozenset) -> list[frozenset]:
    """The distinct ways a stick fits a slot: four turns about its length, end for end or not."""
    found = []
    for flip in (False, True):
        for turned in range(4):
            placed = set()
            for along, a, c in stick:
                if flip:
                    along, c = LENGTH - 1 - along, 1 - c
                for _ in range(turned):
                    a, c = 1 - c, a
                placed.add((along, a, c))
            found.append(frozenset(placed))
    return list(dict.fromkeys(found))


def place(slot: str, cell: Cell) -> Cell:
    """A local cell of the stick in this slot, on the 6x6x6 grid. Handedness is kept."""
    axis, o1, o2 = SLOTS[slot]
    along, a, c = cell
    return ((along, o1 + a, o2 + c), (o2 + c, along, o1 + a), (o1 + a, o2 + c, along))[axis]


def assemblies(numbers: Sequence[int], limit: int = 400) -> Iterator[tuple[list[frozenset], list[int]]]:
    """Every way of putting the six sticks into the six slots with no two
    sharing a cell. Yields (pieces in slot order, piece numbers in slot order).
    Two sticks with the same number are not told apart."""
    if len(numbers) != len(SLOTS):
        raise ValueError("six piece numbers are required")
    names = list(SLOTS)
    choices = [orientations(cells(n)) for n in numbers]
    count = 0

    def fill(slot: int, used: frozenset, taken: frozenset, chosen: list) -> Iterator:
        nonlocal count
        if count >= limit:
            return
        if slot == len(names):
            count += 1
            yield [w for w, _n in chosen], [n for _w, n in chosen]
            return
        tried = set()
        for i, number in enumerate(numbers):
            if i in used:
                continue
            for local in choices[i]:
                if (number, local) in tried:
                    continue
                tried.add((number, local))
                world = frozenset(place(names[slot], c) for c in local)
                if world & taken:
                    continue
                yield from fill(slot + 1, used | {i}, taken | world, chosen + [(world, number)])

    yield from fill(0, frozenset(), frozenset(), [])


AXES = tuple(axis for axis, _o1, _o2 in SLOTS.values())

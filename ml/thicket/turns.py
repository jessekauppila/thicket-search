"""The geometry of a quarter turn: what a stick sweeps, point by point.

Everything here is flat: it looks at a stick end-on. The stick's slot is a
square `width` cells across with its corner at the origin, so its cells are
(i, j) with 0 <= i, j < width. `twist.py` places these tables in space.

Pivots
------
A stick turns about a line parallel to its length. Two kinds are modelled:

- *centre*: the centre line of the slot. The stick spins in place.
- *axle*: the centre line of one cell. That cell is the axle; the rest of the
  stick swings round it and the stick lands one cell over (`turn_shift`).

Samples
-------
Each cell is cut into `n` x `n` small squares, the *samples* (12 x 12 unless
said otherwise). A sample is named by its place on the whole end-on view:
(a, b) with 0 <= a, b < width * n. Lengths in this module are in sample units
unless a name says cells, which keeps the arithmetic in whole numbers.

A sample *needs trimming* for a turn when the space it sweeps through passes
through a cell that something else occupies. A stick's rounding is the set of
samples trimmed away (its *trim profile*), and a turn is allowed only when
every sample that needs trimming is in it. A square stick has an empty profile.

The space a sample sweeps is worked out exactly, not by stepping through
angles: its edge is traced by the sample's corners, and the cells a corner's
arc passes through follow from where the arc crosses the grid lines. Cells
touched only along an edge or at a corner do not count.

Rounding and cutting
--------------------
Rounding means taking a stick back to its *turning circle*: the circle that
fits the slot for a centre turn, the circle that fits the axle cell for an axle
turn. `beyond_circle` says whether a sample reaches outside it. Trimming such a
sample is rounding; trimming any other sample is a cut into the body, which the
analysis does not allow.
"""
from __future__ import annotations

import math
from functools import lru_cache

SAMPLES = 12            # samples along one cell edge; even, so every pivot lies on a sample corner
CENTRE = "centre"
AXLE = "axle"

_SHORT = 1e-6           # arcs shorter than this (radians) are grid lines met at a corner, not crossed

Square = tuple[int, int]
Pivot = tuple[int, int]           # in sample units


def pivots(width: int, n: int = SAMPLES) -> list[tuple[str, Pivot]]:
    """The pivots of a slot `width` cells across: its centre, then each cell's centre."""
    if n % 2:
        raise ValueError("the number of samples per cell must be even")
    out = []
    if width % 2 == 0:
        out.append((CENTRE, (width * n // 2, width * n // 2)))
    out += [(AXLE, (i * n + n // 2, j * n + n // 2)) for i in range(width) for j in range(width)]
    return out


def turn_shift(pivot: Pivot, width: int, turn: int, n: int = SAMPLES) -> Square:
    """A quarter turn about `pivot` is a quarter turn about the slot's centre
    followed by this shift, in cells."""
    dx, dy = 2 * pivot[0] - width * n, 2 * pivot[1] - width * n      # twice the offset from the centre
    sx, sy = (dx + dy, dy - dx) if turn > 0 else (dx - dy, dy + dx)
    if sx % (2 * n) or sy % (2 * n):
        raise ValueError("this pivot does not put the stick back on the grid")
    return sx // (2 * n), sy // (2 * n)


def quarter(a: int, b: int, size: int, turn: int) -> Square:
    """Where square (a, b) of a `size` x `size` grid lands after a quarter turn
    about the grid's centre. `turn` is +1 for counter-clockwise, -1 for clockwise."""
    return (size - 1 - b, a) if turn > 0 else (b, size - 1 - a)


def home_sample(a: int, b: int, width: int, turned: int, n: int = SAMPLES) -> Square:
    """The name a sample had before the stick made `turned` quarter turns
    (counter-clockwise, about the slot's centre). A trim profile is kept in
    these names, so it stays with the stick as the stick turns."""
    for _ in range(turned % 4):
        a, b = quarter(a, b, width * n, -1)
    return a, b


@lru_cache(maxsize=None)
def arc_cells(x: int, y: int, pivot: Pivot, turn: int, n: int = SAMPLES) -> frozenset:
    """Cells whose inside the point (x, y) passes through in a quarter turn about `pivot`."""
    px, py = pivot
    dx, dy = x - px, y - py
    if dx == 0 and dy == 0:
        return frozenset()
    r = math.hypot(dx, dy)
    start = math.atan2(dy, dx)
    lo, hi = sorted((start, start + turn * math.pi / 2))
    cuts = [lo, hi]

    def add(angle: float) -> None:
        for whole in (-2 * math.pi, 0.0, 2 * math.pi):
            if lo < angle + whole < hi:
                cuts.append(angle + whole)

    for k in range(math.ceil((px - r) / n), math.floor((px + r) / n) + 1):
        t = math.acos(max(-1.0, min(1.0, (k * n - px) / r)))
        add(t)
        add(-t)
    for k in range(math.ceil((py - r) / n), math.floor((py + r) / n) + 1):
        t = math.asin(max(-1.0, min(1.0, (k * n - py) / r)))
        add(t)
        add(math.pi - t)
    cuts.sort()
    cells = set()
    for a, b in zip(cuts, cuts[1:]):
        if b - a < _SHORT:
            continue
        mid = (a + b) / 2
        cells.add((math.floor((px + r * math.cos(mid)) / n), math.floor((py + r * math.sin(mid)) / n)))
    return frozenset(cells)


@lru_cache(maxsize=None)
def sample_sweep(a: int, b: int, pivot: Pivot, turn: int, n: int = SAMPLES) -> frozenset:
    """Cells the sample (a, b) passes through in a quarter turn about `pivot`,
    including the cells it starts and ends in.

    Exact. The swept shape is bounded by the arcs of the sample's four corners
    and by the sample itself at the start and the end. (The point of the
    sample nearest the pivot is always a corner, because pivots lie on sample
    corners.) The shape is far thinner than a cell, so it cannot surround one:
    every cell it enters, one of those arcs enters too.
    """
    px, py = pivot
    ex, ey = a - px, b - py                       # the sample's low corner, seen from the pivot
    end = (px - ey - 1, py + ex) if turn > 0 else (px + ey, py - ex - 1)
    cells = {(a // n, b // n), (end[0] // n, end[1] // n)}
    for x, y in ((a, b), (a + 1, b), (a, b + 1), (a + 1, b + 1)):
        cells |= arc_cells(x, y, pivot, turn, n)
    return frozenset(cells)


@lru_cache(maxsize=None)
def cell_sweeps(i: int, j: int, pivot: Pivot, turn: int, n: int = SAMPLES) -> dict:
    """For the cell (i, j): every cell it passes through in a quarter turn
    about `pivot`, each with the samples of (i, j) that pass through it.

    If something occupies one of those cells, those are the samples that need
    trimming. The keys together are everything the whole cell sweeps.
    """
    through: dict[Square, set] = {}
    for a in range(i * n, (i + 1) * n):
        for b in range(j * n, (j + 1) * n):
            for cell in sample_sweep(a, b, pivot, turn, n):
                through.setdefault(cell, set()).add((a, b))
    return {cell: frozenset(samples) for cell, samples in through.items()}


@lru_cache(maxsize=None)
def cell_centre_sweeps(i: int, j: int, pivot: Pivot, turn: int, n: int = SAMPLES) -> dict:
    """Like `cell_sweeps`, but a sample counts for a cell only when its middle
    point passes through. `cell_sweeps` errs on the side of trimming (a sample
    is in the way if any of it is), which is right for deciding whether a turn
    is allowed. This one errs neither way, which is right for areas: how much
    of a cell a turn costs."""
    through: dict[Square, set] = {}
    for a in range(i * n, (i + 1) * n):
        for b in range(j * n, (j + 1) * n):
            # work on a grid twice as fine so the middle of a sample is a whole number
            for cell in arc_cells(2 * a + 1, 2 * b + 1, (2 * pivot[0], 2 * pivot[1]), turn, 2 * n):
                through.setdefault(cell, set()).add((a, b))
    return {cell: frozenset(samples) for cell, samples in through.items()}


def turning_radius(kind: str, width: int, n: int = SAMPLES) -> int:
    """Radius of the turning circle: half the slot for a centre turn, half a cell for an axle."""
    return width * n // 2 if kind == CENTRE else n // 2


def beyond_circle(a: int, b: int, pivot: Pivot, radius: int) -> bool:
    """Does any of the sample (a, b) lie outside the circle of `radius` about `pivot`?
    If so, trimming it is rounding; if not, trimming it cuts into the body."""
    far_x = max(abs(a - pivot[0]), abs(a + 1 - pivot[0]))
    far_y = max(abs(b - pivot[1]), abs(b + 1 - pivot[1]))
    return far_x * far_x + far_y * far_y > radius * radius


def centre_beyond_circle(a: int, b: int, pivot: Pivot, radius: int) -> bool:
    """Is the middle of the sample outside the circle? Used for areas: a
    rounded sample that straddles the circle is cut back to it, not removed,
    and counting by the middle gives the right area on average."""
    x, y = 2 * (a - pivot[0]) + 1, 2 * (b - pivot[1]) + 1
    return x * x + y * y > 4 * radius * radius

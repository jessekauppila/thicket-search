"""Twisting: quarter turns of a stick about its own long axis, added to sliding.

The sliding evaluator (`evaluator.py`) is unchanged. `TwistEvaluator` extends it
with one more kind of step: a stick turns 90 degrees about the centre line of
its own slot, staying where it is along that line. Everything else (pushing,
escape, the map of positions) works as before.

Model
-----
A stick with an even-width slot (2x2 here, 4x4 on the fine grid) turns about
the grid line down the middle of that slot. A quarter turn puts every cube back
on the grid, so positions stay exact. The turn is allowed only when nothing
else lies in the space the stick sweeps through on the way. That space is
larger than the slot: the corners of a square swing outside it.

A position is each stick's offset *and* how many quarter turns it has made
(0 to 3). Turns that leave a stick looking the same share one position, so a
stick that is the same after a half turn has two orientations, not four.

A twist is a step named `(stick, 3 + axis + 3 * pivot)` with sign +1
(counter-clockwise seen from the positive end of the axis) or -1. Slides keep
axes 0 to 2. `pivot` is 0 for the centre line and 1 upward for an axle, named
by the cell of the stick that is the axle (see `twist_pivot`).

Rounding
--------
Two models of a stick that is not square:

- *Trim profile* (the model to use). `profiles[i]` is the set of small squares
  trimmed off stick i, as (slice along the stick, a, b) in the sample grid of
  `turns.py`. A turn is allowed only when every sample whose path crosses
  another piece is in the profile, and the place the stick ends up is free.
  No profile means a square stick. With `axle_turns` a stick may also turn
  about the centre line of one of its cells, landing one cell over.
- *The switch* (`rounded="middle"` or `"all"`): the first, coarser model, kept
  so its published figures can be reproduced. Centre turns only.

Slides are worked out on whole cubes in both: trimming never opens a slide.

Limits: only single sticks twist, only about a line parallel to their length,
only by quarter turns. Tilting a stick about a cross axis is not modelled.
"""
from __future__ import annotations

import math
from functools import lru_cache
from typing import Iterable, Iterator, Optional, Sequence

from . import turns
from .evaluator import DIRECTIONS, Evaluator, MoveKey
from .geometry import Cell

Profile = frozenset            # of (slice, a, b): samples trimmed off a stick, named as at home

TwistState = tuple[tuple[int, int, int, int], ...]   # (dx, dy, dz, quarter turns) per piece

_SAMPLES = 360          # angles tried across the quarter turn
_EPS = 1e-9


def _quarter(i: int, j: int, turn: int) -> tuple[int, int]:
    """Where the unit square [i,i+1]x[j,j+1] lands after a quarter turn about the origin."""
    return (-j - 1, i) if turn > 0 else (j, -i - 1)


@lru_cache(maxsize=None)
def swept_squares(i: int, j: int, turn: int) -> frozenset:
    """Grid squares the unit square [i,i+1]x[j,j+1] passes through during a
    quarter turn about the origin, including where it starts and ends.

    Worked out by stepping through the turn and testing for overlap of
    interiors. Squares that are only touched along an edge or at a corner do
    not count.
    """
    if turn < 0:
        # a clockwise turn is the mirror image of a counter-clockwise one
        return frozenset((k, -l - 1) for k, l in swept_squares(i, -j - 1, 1))
    corners = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
    hit = set()
    for n in range(_SAMPLES + 1):
        t = (math.pi / 2) * n / _SAMPLES
        c, s = math.cos(t), math.sin(t)
        quad = [(x * c - y * s, x * s + y * c) for x, y in corners]
        xs, ys = [p[0] for p in quad], [p[1] for p in quad]
        # the turned square's own two edge directions
        axes = ((c, s), (-s, c))
        spans = [(min(p[0] * ax + p[1] * ay for p in quad), max(p[0] * ax + p[1] * ay for p in quad))
                 for ax, ay in axes]
        for k in range(int(math.floor(min(xs))) - 1, int(math.ceil(max(xs))) + 1):
            if k + 1 <= min(xs) + _EPS or k >= max(xs) - _EPS:
                continue
            for l in range(int(math.floor(min(ys))) - 1, int(math.ceil(max(ys))) + 1):
                if (k, l) in hit or l + 1 <= min(ys) + _EPS or l >= max(ys) - _EPS:
                    continue
                cell = [(k, l), (k + 1, l), (k + 1, l + 1), (k, l + 1)]
                apart = False
                for (ax, ay), (lo, hi) in zip(axes, spans):
                    proj = [x * ax + y * ay for x, y in cell]
                    if max(proj) <= lo + _EPS or min(proj) >= hi - _EPS:
                        apart = True
                        break
                if not apart:
                    hit.add((k, l))
    return frozenset(hit)


@lru_cache(maxsize=None)
def _home_table(i: int, j: int, pivot: tuple, turn: int, turned: int, width: int, n: int,
                middles: bool = False) -> dict:
    """`turns.cell_sweeps` (or `cell_centre_sweeps`) for a stick that has
    already made `turned` quarter turns, with the samples given the names
    they had at home."""
    table = turns.cell_centre_sweeps if middles else turns.cell_sweeps
    return {cell: frozenset(turns.home_sample(a, b, width, turned, n) for a, b in samples)
            for cell, samples in table(i, j, pivot, turn, n).items()}


def round_profile(piece: Iterable[Cell], axis: int, slices: Optional[Iterable[int]] = None,
                  axle: Optional[tuple[int, int]] = None, n: int = turns.SAMPLES) -> Profile:
    """The trim profile of a stick rounded to its turning circle.

    `slices` are counted from the stick's low end; None rounds the whole
    length. With `axle` (a cell of the cross-section, counted from the slot's
    low corner) that cell is rounded to the circle that fits it; otherwise the
    stick is rounded to the circle that fits the slot.
    """
    piece = list(piece)
    b, c = [k for k in range(3) if k != axis]
    lo = min(x[axis] for x in piece)
    ob, oc = min(x[b] for x in piece), min(x[c] for x in piece)
    width = max(x[b] for x in piece) - ob + 1
    wanted = None if slices is None else set(slices)
    if axle is None:
        pivot, radius = (width * n // 2, width * n // 2), turns.turning_radius(turns.CENTRE, width, n)
    else:
        pivot = (axle[0] * n + n // 2, axle[1] * n + n // 2)
        radius = turns.turning_radius(turns.AXLE, width, n)
    out = set()
    for x in piece:
        sl, i, j = x[axis] - lo, x[b] - ob, x[c] - oc
        if (wanted is not None and sl not in wanted) or (axle is not None and (i, j) != tuple(axle)):
            continue
        out.update((sl, a, bb) for a in range(i * n, (i + 1) * n) for bb in range(j * n, (j + 1) * n)
                   if turns.beyond_circle(a, bb, pivot, radius))
    return frozenset(out)


def stick_axis(piece: Iterable[Cell]) -> Optional[int]:
    """The long axis of a stick, or None if no one axis is longest."""
    piece = list(piece)
    spans = [max(c[a] for c in piece) - min(c[a] for c in piece) for a in range(3)]
    longest = max(spans)
    return spans.index(longest) if spans.count(longest) == 1 else None


class TwistEvaluator(Evaluator):
    """The sliding evaluator plus quarter turns of sticks about their long axes.

    `axes[i]` is the long axis of piece i, or None for a piece that never
    twists (a frame). A stick whose slot is not an even width cannot twist
    either. Positions in the result are `TwistState`s.
    """

    def __init__(self, pieces: Iterable[Iterable[Cell]], axes: Optional[Sequence[Optional[int]]] = None,
                 rounded: Optional[str] = None, profiles: Optional[Sequence[Optional[Iterable]]] = None,
                 axle_turns: bool = False, samples: int = turns.SAMPLES):
        super().__init__(pieces)
        if rounded is not None and (profiles is not None or axle_turns):
            raise ValueError("the rounded switch is the old model; it takes no profiles or axle turns")
        #: Samples per cell edge in the trim profiles.
        self.samples = samples
        self.axle_turns = axle_turns
        #: Where sticks are turned round (corners taken off down to the circle
        #: that fits the slot), so that a twist there sweeps nothing outside
        #: the slot. None: nowhere, sticks are square. "middle": the middle
        #: third of each stick, where the sticks cross; the ends stay square.
        #: "all": the whole length. Slides by whole cells are unaffected: a
        #: rounded cube still fills the middle of its cell.
        if rounded not in (None, "middle", "all"):
            raise ValueError("rounded must be None, 'middle' or 'all'")
        self.rounded = rounded
        self.axes = list(axes) if axes is not None else [stick_axis(p) for p in self.pieces]
        if len(self.axes) != self.n:
            raise ValueError("one axis per piece is required")
        given = list(profiles) if profiles is not None else [None] * self.n
        if len(given) != self.n:
            raise ValueError("one profile per piece is required (None for a square stick)")
        #: profiles[i]: samples trimmed off piece i, as (slice, a, b) named at home
        self.profiles: list[Profile] = [frozenset(tuple(t) for t in g) if g else frozenset() for g in given]
        self.shapes: list[list[frozenset]] = []       # shapes[i][r]: cells after r quarter turns
        self.canon: list[list[int]] = []              # canon[i][r]: first r that looks the same
        self._sweeps: list[list[dict[int, frozenset]]] = []   # _sweeps[i][r][turn] (the old switch)
        self._slots: list[Optional[tuple]] = []       # (axis, b, c, low b, low c, width, low end)
        self._pivots: list[list[tuple[str, tuple[int, int]]]] = []
        self._trimmed: list[dict[int, frozenset]] = []    # per piece: slice -> trimmed (a, b)
        for piece, axis, profile in zip(self.pieces, self.axes, self.profiles):
            turned, sweeps = self._orientations(piece, axis, rounded)
            self.shapes.append(turned)
            self._sweeps.append(sweeps)
            slot = self._slot(piece, axis) if len(turned) > 1 else None
            self._slots.append(slot)
            by_slice: dict[int, set] = {}
            for sl, a, b in profile:
                by_slice.setdefault(sl, set()).add((a, b))
            self._trimmed.append({sl: frozenset(v) for sl, v in by_slice.items()})
            if slot is None:
                self._pivots.append([])
                self.canon.append([turned.index(s) for s in turned])
                continue
            width = slot[5]
            found = turns.pivots(width, samples) if width == slot[6] else []
            self._pivots.append([p for p in found if axle_turns or p[0] == turns.CENTRE])
            # a turned stick looks the same only if its rounding does too
            size = width * samples
            looks = []
            for r, shape in enumerate(turned):
                trim = profile
                for _ in range(r):
                    trim = frozenset((sl,) + turns.quarter(a, b, size, 1) for sl, a, b in trim)
                looks.append((shape, trim))
            self.canon.append([looks.index(x) for x in looks])
        self._needs: dict[tuple, dict] = {}
        self._blo = [[tuple(min(c[a] for c in s) for a in range(3)) for s in shapes] for shapes in self.shapes]
        self._bhi = [[tuple(max(c[a] for c in s) for a in range(3)) for s in shapes] for shapes in self.shapes]
        self._blocked: dict[tuple, bool] = {}
        self.home = tuple((0, 0, 0, 0) for _ in range(self.n))

    @staticmethod
    def _slot(piece: frozenset, axis: int) -> tuple:
        """(axis, the two cross axes, the slot's low corner on each, its width
        on the first, its width on the second, the stick's low end)."""
        b, c = [k for k in range(3) if k != axis]
        ob, oc = min(x[b] for x in piece), min(x[c] for x in piece)
        return (axis, b, c, ob, oc, max(x[b] for x in piece) - ob + 1,
                max(x[c] for x in piece) - oc + 1, min(x[axis] for x in piece))

    @staticmethod
    def _orientations(piece: frozenset, axis: Optional[int], rounded: Optional[str] = None):
        if axis is None:
            return [piece], [{}]
        b, c = [k for k in range(3) if k != axis]
        widths = [max(x[k] for x in piece) - min(x[k] for x in piece) + 1 for k in (b, c)]
        if widths[0] % 2 or widths[1] % 2:
            return [piece], [{}]
        # the grid line down the middle of the stick's slot
        pb = min(x[b] for x in piece) + widths[0] // 2
        pc = min(x[c] for x in piece) + widths[1] // 2

        lo = min(x[axis] for x in piece)
        length = max(x[axis] for x in piece) - lo + 1

        def is_round(cell: Cell) -> bool:
            if rounded == "all":
                return True
            return rounded == "middle" and length <= 3 * (cell[axis] - lo) < 2 * length

        def in_slot(k: int, l: int) -> bool:
            return -widths[0] // 2 <= k < widths[0] // 2 and -widths[1] // 2 <= l < widths[1] // 2

        def place(cell: Cell, i: int, j: int) -> Cell:
            out = list(cell)
            out[b], out[c] = pb + i, pc + j
            return tuple(out)

        turned = [piece]
        for _ in range(3):
            turned.append(frozenset(
                place(x, *_quarter(x[b] - pb, x[c] - pc, 1)) for x in turned[-1]))
        sweeps = []
        for shape in turned:
            sweeps.append({
                turn: frozenset(place(x, k, l) for x in shape
                                for k, l in swept_squares(x[b] - pb, x[c] - pc, turn)
                                if in_slot(k, l) or not is_round(x))
                for turn in (1, -1)
            })
        return turned, sweeps

    def cells(self, state: TwistState) -> list[frozenset]:
        """Where every piece is in a position, as cells."""
        return [frozenset((x + o[0], y + o[1], z + o[2]) for x, y, z in self.shapes[i][o[3]])
                for i, o in enumerate(state)]

    # --- geometry of one position ------------------------------------------
    def overlap(self, i: int, j: int, oi, oj) -> bool:
        dx, dy, dz = oi[0] - oj[0], oi[1] - oj[1], oi[2] - oj[2]
        key = (i, oi[3], j, oj[3], dx, dy, dz)
        hit = self._overlaps.get(key)
        if hit is None:
            a, b = self.shapes[i][oi[3]], self.shapes[j][oj[3]]
            if len(a) <= len(b):
                hit = any((x + dx, y + dy, z + dz) in b for x, y, z in a)
            else:
                hit = any((x - dx, y - dy, z - dz) in a for x, y, z in b)
            self._overlaps[key] = hit
            self._overlaps[(j, oj[3], i, oi[3], -dx, -dy, -dz)] = hit
        return hit

    def pushed_group(self, state: TwistState, p: int, d: Cell) -> frozenset:
        group = {p}
        frontier = [p]
        while frontier:
            i = frontier.pop()
            oi = state[i]
            moved = (oi[0] + d[0], oi[1] + d[1], oi[2] + d[2], oi[3])
            for j in range(self.n):
                if j not in group and self.overlap(i, j, moved, state[j]):
                    group.add(j)
                    frontier.append(j)
        return frozenset(group)

    def separated_group(self, state: TwistState) -> Optional[frozenset]:
        for axis in range(3):
            lo = [self._blo[i][o[3]][axis] + o[axis] for i, o in enumerate(state)]
            hi = [self._bhi[i][o[3]][axis] + o[axis] for i, o in enumerate(state)]
            order = sorted(range(self.n), key=lo.__getitem__)
            reach = hi[order[0]]
            for k in range(1, self.n):
                i = order[k]
                if lo[i] > reach:
                    return frozenset(order[:k])
                reach = max(reach, hi[i])
        return None

    @staticmethod
    def normalize(state) -> TwistState:
        state = tuple(state)
        ox, oy, oz = state[0][:3]
        return tuple((x - ox, y - oy, z - oz, r) for x, y, z, r in state)

    def label(self, group: frozenset, d) -> MoveKey:
        if len(d) == 3 and isinstance(d[0], str):     # a twist: ("twist", axis + 3 * pivot, turn)
            return (group, 3 + d[1]), d[2]
        return super().label(group, d)

    def touching(self, state: TwistState, group: Iterable[int]) -> bool:
        group = list(group)
        seen = {group[0]}
        stack = [group[0]]
        while stack:
            i = stack.pop()
            oi = state[i]
            for j in group:
                if j in seen:
                    continue
                if any(self.overlap(i, j, (oi[0] + d[0], oi[1] + d[1], oi[2] + d[2], oi[3]), state[j])
                       for d in DIRECTIONS):
                    seen.add(j)
                    stack.append(j)
        return len(seen) == len(group)

    def can_twist(self, state: TwistState, p: int, turn: int) -> bool:
        """Is the space piece p sweeps through in a quarter turn clear of every other piece?"""
        op = state[p]
        sweep = self._sweeps[p][op[3]].get(turn)
        if sweep is None:
            return False
        for j in range(self.n):
            if j == p:
                continue
            oj = state[j]
            dx, dy, dz = op[0] - oj[0], op[1] - oj[1], op[2] - oj[2]
            key = (p, op[3], turn, j, oj[3], dx, dy, dz)
            hit = self._blocked.get(key)
            if hit is None:
                other = self.shapes[j][oj[3]]
                hit = any((x + dx, y + dy, z + dz) in other for x, y, z in sweep)
                self._blocked[key] = hit
            if hit:
                return False
        return True

    # --- turns under a trim profile ----------------------------------------
    def pivots(self, p: int) -> list[tuple[str, tuple[int, int]]]:
        """The pivots piece p may turn about: (kind, place in sample units), centre first."""
        return self._pivots[p]

    def pivot_name(self, p: int, r: int, pivot_index: int) -> int:
        """0 for the centre line; for an axle, 1 + the axle cell's number on
        the stick as it sits at home, so an axle keeps its name as the stick
        turns and moves."""
        kind, (px, py) = self._pivots[p][pivot_index]
        if kind == turns.CENTRE:
            return 0
        width = self._slots[p][5]
        i, j = turns.home_sample(px // self.samples, py // self.samples, width, r, 1)
        return 1 + i * width + j

    def turned(self, state: TwistState, p: int, pivot_index: int, turn: int) -> tuple[int, int, int, int]:
        """Where piece p is after a quarter turn about one of its pivots."""
        _axis, b, c, _ob, _oc, width, _w2, _lo = self._slots[p]
        o = list(state[p])
        shift = turns.turn_shift(self._pivots[p][pivot_index][1], width, turn, self.samples)
        o[b] += shift[0]
        o[c] += shift[1]
        o[3] = self.canon[p][(o[3] + turn) % 4]
        return tuple(o)

    def _need(self, p: int, r: int, pivot_index: int, turn: int, middles: bool = False) -> dict:
        """For piece p turned r times: every cell it sweeps in this turn (in
        its own frame), each with the samples that pass through it, as a list
        of (slice, samples named at home)."""
        key = (p, r, pivot_index, turn, middles)
        table = self._needs.get(key)
        if table is None:
            axis, b, c, ob, oc, width, _w2, lo = self._slots[p]
            pivot = self._pivots[p][pivot_index][1]
            table = {}
            for x in self.shapes[p][r]:
                sl = x[axis] - lo
                for (k, l), ids in _home_table(x[b] - ob, x[c] - oc, pivot, turn, r, width, self.samples, middles).items():
                    q = list(x)
                    q[b], q[c] = ob + k, oc + l
                    table.setdefault(tuple(q), []).append((sl, ids))
            self._needs[key] = table
        return table

    def turn_needs(self, state: TwistState, p: int, pivot_index: int, turn: int,
                   middles: bool = False) -> Optional[dict]:
        """What piece p would have to lose to make this turn here, whatever
        its profile: {slice: samples named at home} with an entry for every
        slice that meets another piece on the way. Empty when the turn is
        free. None when the turn cannot be made by trimming: the place the
        stick would end up is taken, or the turn changes nothing.

        As given, this is the profile that allows the turn: a sample is
        included if any of it is in the way. With `middles` a sample is
        included only if its middle point is, which is the fair measure of
        how much material the turn costs."""
        new = self.turned(state, p, pivot_index, turn)
        if new == state[p]:
            return None
        if any(j != p and self.overlap(p, j, new, state[j]) for j in range(self.n)):
            return None
        op = state[p]
        table = self._need(p, op[3], pivot_index, turn, middles)
        out: dict[int, set] = {}
        for j in range(self.n):
            if j == p:
                continue
            oj = state[j]
            dx, dy, dz = op[0] - oj[0], op[1] - oj[1], op[2] - oj[2]
            other = self.shapes[j][oj[3]]
            for (x, y, z), reqs in table.items():
                if (x + dx, y + dy, z + dz) in other:
                    for sl, ids in reqs:
                        out.setdefault(sl, set()).update(ids)
        return {sl: frozenset(v) for sl, v in out.items()}

    def can_turn(self, state: TwistState, p: int, pivot_index: int, turn: int) -> bool:
        """Can piece p, with the rounding it has, make this turn here?"""
        new = self.turned(state, p, pivot_index, turn)
        if new == state[p]:
            return False              # a turn that changes nothing is not a step
        op = state[p]
        trimmed = self._trimmed[p]
        nothing = frozenset()
        for j in range(self.n):
            if j == p:
                continue
            oj = state[j]
            if self.overlap(p, j, new, oj):
                return False
            dx, dy, dz = op[0] - oj[0], op[1] - oj[1], op[2] - oj[2]
            key = (p, op[3], pivot_index, turn, j, oj[3], dx, dy, dz)
            hit = self._blocked.get(key)
            if hit is None:
                other = self.shapes[j][oj[3]]
                hit = False
                for (x, y, z), reqs in self._need(p, op[3], pivot_index, turn).items():
                    if (x + dx, y + dy, z + dz) in other and any(
                            not ids <= trimmed.get(sl, nothing) for sl, ids in reqs):
                        hit = True
                        break
                self._blocked[key] = hit
            if hit:
                return False
        return True

    def steps(self, state: TwistState) -> Iterator[tuple[frozenset, tuple, TwistState]]:
        """Every cell step and every quarter turn from a position."""
        seen = set()
        for d in DIRECTIONS:
            for p in range(self.n):
                group = self.pushed_group(state, p, d)
                if len(group) == self.n or (group, d) in seen:
                    continue
                seen.add((group, d))
                yield group, d, self.normalize(
                    (s[0] + d[0], s[1] + d[1], s[2] + d[2], s[3]) if i in group else s
                    for i, s in enumerate(state)
                )
        for p in range(self.n):
            if len(self.shapes[p]) == 1:
                continue
            r = state[p][3]
            if self.rounded is not None:              # the old switch: centre turns only
                for turn in (1, -1):
                    new_r = self.canon[p][(r + turn) % 4]
                    if new_r == r or not self.can_twist(state, p, turn):
                        continue          # a turn that changes nothing is not a step
                    yield frozenset((p,)), ("twist", self.axes[p], turn), tuple(
                        (s[0], s[1], s[2], new_r) if i == p else s for i, s in enumerate(state)
                    )
                continue
            for k in range(len(self._pivots[p])):
                for turn in (1, -1):
                    if not self.can_turn(state, p, k, turn):
                        continue
                    new = self.turned(state, p, k, turn)
                    yield (frozenset((p,)), ("twist", self.axes[p] + 3 * self.pivot_name(p, r, k), turn),
                           self.normalize(new if i == p else s for i, s in enumerate(state)))


def is_twist(label) -> bool:
    """Is this step label a twist (rather than a slide)?"""
    return label[1] >= 3


def twist_axis(label) -> int:
    """The axis a twist turns about."""
    return (label[1] - 3) % 3


def twist_pivot(label) -> int:
    """0 for a turn about the stick's centre line; otherwise 1 + the number of
    the cell that is the axle (cells of the cross-section counted at home,
    first cross axis major)."""
    return (label[1] - 3) // 3


def twist_summary(result) -> dict:
    """What twisting adds to a fully explored design."""
    twist_steps = sum(1 for t in result.transitions for (label, _s) in t if is_twist(label)) // 2
    twisters = set()
    for t in result.transitions:
        for (label, _s) in t:
            if is_twist(label):
                twisters |= label[0]
    return {
        "twist_steps": twist_steps,
        "sticks_that_twist": len(twisters),
        "positions_twisted": sum(1 for s in result.positions if any(o[3] for o in s)),
    }

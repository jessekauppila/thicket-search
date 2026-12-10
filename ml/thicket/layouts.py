"""Layouts: families of designs that share an arrangement of sticks.

A layout fixes where each stick sits and which of its cells are open to design:

- `fixed[i]`: cells piece i always has.
- `variable`: cells that a design decides. Each lists the pieces allowed to own
  it; a design gives it to one of them or leaves it empty.

A *genome* is that list of decisions: one entry per variable cell, holding the
owner's piece index or -1 for empty. `Layout.build` turns a genome into pieces.
The search works on genomes, so it needs to know nothing else about a layout.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

from .geometry import FACE_DIRS, Cell, is_connected

EMPTY = -1


@dataclass(frozen=True)
class Layout:
    name: str
    labels: tuple[str, ...]
    fixed: tuple[frozenset, ...]
    variable: tuple[tuple[Cell, tuple[int, ...]], ...]
    #: long axis of each piece, or None for a piece that is not a stick (a frame)
    axes: tuple[Optional[int], ...]
    #: thinnest allowed link along a stick, in touching cube faces between slices
    min_neck: int = 1
    #: for a layout with symmetry built in: copies[k] lists the cells that
    #: follow variable cell k, each as (cell, owners) where owners[i] is the
    #: piece that gets that cell when piece i gets cell k
    copies: tuple = ()
    #: mirror twins (a left- and a right-handed stick) count as one shape and share a colour
    handed: bool = False

    @property
    def n_pieces(self) -> int:
        return len(self.fixed)

    def build(self, genome: Sequence[int]) -> list[frozenset]:
        cells = [set(f) for f in self.fixed]
        if not self.copies:
            for (cell, _owners), owner in zip(self.variable, genome):
                if owner != EMPTY:
                    cells[owner].add(cell)
            return [frozenset(c) for c in cells]
        # symmetry built in: a cell given to a stick the symmetry carries along
        # settles its whole matching set; cells left over go to whoever asks
        taken, later = set(), []
        for k, ((cell, _owners), owner) in enumerate(zip(self.variable, genome)):
            if owner == EMPTY:
                continue
            follow = [(other, to[owner]) for other, to in self.copies[k] if to[owner] is not None]
            if not follow:
                later.append((cell, owner))
                continue
            cells[owner].add(cell)
            taken.add(cell)
            for other, j in follow:
                cells[j].add(other)
                taken.add(other)
        for cell, owner in later:
            if cell not in taken:
                cells[owner].add(cell)
        return [frozenset(c) for c in cells]

    def valid(self, pieces: Sequence[frozenset]) -> bool:
        """Every stick is one solid and nowhere thinner than the minimum neck."""
        for piece, axis in zip(pieces, self.axes):
            if axis is None:
                continue
            if not is_connected(piece) or neck(piece, axis) < self.min_neck:
                return False
        return True

    def empties(self, genome: Sequence[int]) -> int:
        return sum(1 for g in genome if g == EMPTY)

    def as_entry(self, genome: Sequence[int]) -> dict:
        """The design in the JSON shape the research archives use."""
        pieces = self.build(genome)
        return {"pieces": {label: sorted(list(c) for c in piece)
                           for label, piece in zip(self.labels, pieces)}}


def neck(cells: frozenset, axis: int) -> int:
    """Thinnest link along a stick: the fewest touching cube faces between two
    neighbouring slices. A full 2x2 stick scores 4; a one-cube neck scores 1."""
    lo = min(c[axis] for c in cells)
    hi = max(c[axis] for c in cells)
    slices = [set() for _ in range(hi - lo + 1)]
    for c in cells:
        slices[c[axis] - lo].add(c[:axis] + c[axis + 1:])
    return min((len(slices[k] & slices[k + 1]) for k in range(len(slices) - 1)), default=len(cells))


def _box(lo: Cell, hi: Cell) -> set:
    return {(x, y, z) for x in range(lo[0], hi[0] + 1)
            for y in range(lo[1], hi[1] + 1) for z in range(lo[2], hi[2] + 1)}


def _stick(axis: int, a: int, b: int, start: int, end: int, width: int = 2) -> set:
    """Cells of a stick along `axis` from `start` to `end`, whose other two
    coordinates begin at a and b (in axis order) and span `width`."""
    lo, hi = [0, 0, 0], [0, 0, 0]
    others = [k for k in range(3) if k != axis]
    lo[axis], hi[axis] = start, end
    lo[others[0]], hi[others[0]] = a, a + width - 1
    lo[others[1]], hi[others[1]] = b, b + width - 1
    return _box(tuple(lo), tuple(hi))


def cluster(name: str, slots: dict, length: int, start: int = 0, min_neck: int = 1) -> Layout:
    """Sticks with no frame: 2x2 sticks `length` long from `start`, placed by
    `slots` as label -> (axis, first other coord, second other coord). Every
    cell that two or more sticks pass through is contested: a design gives it
    to one of them or leaves it empty. Nothing but the other sticks holds a
    stick in place."""
    labels = tuple(slots)
    full = [frozenset(_stick(axis, a, b, start, start + length - 1)) for axis, a, b in slots.values()]
    count: dict[Cell, list[int]] = {}
    for i, cells in enumerate(full):
        for c in cells:
            count.setdefault(c, []).append(i)
    variable = tuple(sorted((c, tuple(owners)) for c, owners in count.items() if len(owners) > 1))
    contested = {c for c, _ in variable}
    return Layout(
        name=name, labels=labels,
        fixed=tuple(frozenset(f - contested) for f in full),
        variable=variable,
        axes=tuple(axis for axis, _a, _b in slots.values()),
        min_neck=min_neck,
    )


#: The classic six: two sticks along each axis, crossing in the middle of a 6x6x6 grid.
SIX = {
    "Z1": (2, 1, 2), "Z2": (2, 3, 2),      # (axis, first other coord, second other coord)
    "X1": (0, 1, 2), "X2": (0, 3, 2),
    "Y1": (1, 2, 1), "Y2": (1, 2, 3),
}

#: Nine: three sticks side by side along each axis, crossing in the middle of
#: an 8x8x8 grid. The middle stick of each axis crosses all three of another.
NINE = {
    "Z1": (2, 1, 3), "Z2": (2, 3, 3), "Z3": (2, 5, 3),
    "X1": (0, 1, 3), "X2": (0, 3, 3), "X3": (0, 5, 3),
    "Y1": (1, 3, 1), "Y2": (1, 3, 3), "Y3": (1, 3, 5),
}


def classic_six() -> Layout:
    """The classic six-stick burr: 2x2x6 sticks, two along each axis, crossing
    in the middle of a 6x6x6 grid. 32 cells are contested between sticks."""
    return cluster("C6", SIX, 6)


def half_turns(size: int) -> tuple:
    """The three half turns about the middle of a grid `size` cells across:
    about the x, y and z axes. Together with doing nothing they form a group."""
    m = size - 1
    return (lambda c: (c[0], m - c[1], m - c[2]),
            lambda c: (m - c[0], c[1], m - c[2]),
            lambda c: (m - c[0], m - c[1], c[2]))


#: The mirror through the centre point of an 8-cell grid.
POINT_MIRROR = lambda c: (7 - c[0], 7 - c[1], 7 - c[2])          # noqa: E731
#: The third turns, the point mirror, and the two together (8-cell grid).
SIXFOLD = (lambda c: (c[2], c[0], c[1]), lambda c: (c[1], c[2], c[0]), POINT_MIRROR,
           lambda c: (7 - c[2], 7 - c[0], 7 - c[1]), lambda c: (7 - c[1], 7 - c[2], 7 - c[0]))

#: The two third-turns about the long diagonal of the grid: x to y to z and back.
THIRD_TURNS = (lambda c: (c[2], c[0], c[1]), lambda c: (c[1], c[2], c[0]))


def symmetric(base: Layout, maps: Sequence, name: str, free: Sequence[str] = (), handed: bool = False) -> Layout:
    """The designs of `base` that look the same after each of `maps`.

    `maps` must be every member of a symmetry group of the layout except
    doing nothing; each sends a cell to a cell. Sticks that the maps carry
    onto one another always come out the same shape, so they can share a
    colour. A design decides one cell of each matching set and the rest follow.

    Sticks named in `free` are left out of the symmetry: the others still
    match one another, but each free stick takes or leaves its cells on its
    own. The maps must carry free sticks onto free sticks.
    """
    n = base.n_pieces
    full = [set(f) | {c for c, owners in base.variable if i in owners} for i, f in enumerate(base.fixed)]
    perms = []
    for g in maps:
        to = []
        for i in range(n):
            image = {g(c) for c in full[i]}
            match = [j for j in range(n) if full[j] == image]
            if len(match) != 1:
                raise ValueError("a map does not carry the layout onto itself")
            to.append(match[0])
        perms.append(tuple(to))
    loose = {base.labels.index(label) for label in free}
    if any({to[i] for i in loose} != loose for to in perms):
        raise ValueError("the maps do not carry the free sticks onto free sticks")
    perms = [tuple(None if i in loose else j for i, j in enumerate(to)) for to in perms]
    owners_of = dict(base.variable)
    variable, copies, done = [], [], set()
    for cell, owners in base.variable:
        if cell in done:
            continue
        images = [(g(cell), to) for g, to in zip(maps, perms)]
        done.add(cell)
        done.update(c for c, _to in images)
        # an owner must stay put under every map that leaves the cell where it is
        allowed = tuple(i for i in owners
                        if i in loose or all(to[i] == i for c, to in images if c == cell))
        follow = {}
        for c, to in images:
            if c != cell:
                follow.setdefault(c, to)
        if allowed:                                    # else no stick can have it: always empty
            variable.append((cell, allowed))
            copies.append(tuple(follow.items()))
        # the other cells of the set, for when a free stick wants one of them
        for c in follow:
            mine = tuple(i for i in owners_of[c] if i in loose)
            if mine:
                variable.append((c, mine))
                copies.append(())
    return Layout(name=name, labels=base.labels, fixed=base.fixed, variable=tuple(variable),
                  axes=base.axes, min_neck=base.min_neck, copies=tuple(copies), handed=handed)


#: Six sticks woven so that every crossing overlaps by one layer only: two along
#: each axis, eight crossings. Coordinates are the first cell of each stick's
#: 2x2 cross-section, inside an 8-cell-long working zone.
WEAVE_SIX = {
    "X1": (0, 1, 2), "X2": (0, 5, 4),      # (axis, y, z)
    "Y1": (1, 2, 3), "Y2": (1, 5, 3),      # (axis, x, z)
    "Z1": (2, 3, 2), "Z2": (2, 4, 4),      # (axis, x, y)
}


def frame_weave(travel: int = 2, length: int = 8, placements: Optional[dict] = None,
                min_neck: int = 2, name: Optional[str] = None, open_ends: bool = False) -> Layout:
    """Sticks sliding in tunnels through a solid frame.

    The frame keeps each stick on its own line, so a stick can only slide along
    its length, by up to `travel` cells either way. Sticks cross one another
    with a shallow overlap; the cells in and around each overlap are what a
    design decides. Because overlaps are one layer deep, a stick always keeps
    at least half its thickness.

    The frame here is closed at the tunnel ends, which sets the travel. A real
    toy would let the stick ends stick out and stop them some other way; the
    movement is the same.

    With `open_ends` the tunnels run right through the frame. The cells a
    design decides are unchanged, so a genome means the same sticks either
    way; only the frame differs. Nothing but the other sticks then keeps a
    stick in, which is the test of whether a design holds itself together.
    """
    placements = placements or WEAVE_SIX
    labels = ("frame",) + tuple(placements)
    lo, hi = -travel, length - 1 + travel            # tunnels run this far
    tunnels = [_stick(axis, a, b, lo, hi) for axis, a, b in placements.values()]
    sticks = [_stick(axis, a, b, 0, length - 1) for axis, a, b in placements.values()]
    block = _box((lo - 1,) * 3, (hi + 1,) * 3)
    cut = [_stick(axis, a, b, lo - 1, hi + 1) for axis, a, b in placements.values()] if open_ends else tunnels
    frame = frozenset(block - set().union(*cut))
    if not is_connected(frame):
        raise ValueError("the tunnels cut the frame into separate parts")

    axes = [axis for axis, _a, _b in placements.values()]
    owners: dict[Cell, set[int]] = {}
    for i, (stick, axis) in enumerate(zip(sticks, axes)):
        for j, tunnel in enumerate(tunnels):
            if i == j or axes[j] == axis:
                continue
            crossing = tunnels[i] & tunnel
            if not crossing:
                continue
            # cells of stick i that can enter the crossing as it slides
            across = {c[:axis] + c[axis + 1:] for c in crossing}
            c_lo = min(c[axis] for c in crossing) - travel
            c_hi = max(c[axis] for c in crossing) + travel
            for c in stick:
                if c_lo <= c[axis] <= c_hi and c[:axis] + c[axis + 1:] in across:
                    owners.setdefault(c, set()).add(i + 1)
            # cells in the crossing itself may also belong to the other stick
            for c in crossing & sticks[j]:
                if c in stick:
                    owners.setdefault(c, set()).add(j + 1)
    variable = tuple(sorted((c, tuple(sorted(o))) for c, o in owners.items()))
    open_cells = set(owners)
    return Layout(
        name=name or f"FW6-t{travel}", labels=labels,
        fixed=(frame,) + tuple(frozenset(s - open_cells) for s in sticks),
        variable=variable,
        axes=(None,) + tuple(axes),
        min_neck=min_neck,
    )


LAYOUTS = {
    "C6": classic_six,
    # no frame, more room: the same six with sticks ten long, and nine sticks
    "C6-long": lambda: cluster("C6-long", SIX, 10, start=-2),
    "C9": lambda: cluster("C9", NINE, 8),
    "C9-long": lambda: cluster("C9-long", NINE, 12, start=-2),
    # The same, keeping only designs with a symmetry, so that sticks repeat
    # and one colour can stand for one shape.
    # threes: unchanged by a third-turn about the long diagonal. Each stick has
    #   two twins, one along each other axis: C9 has 3 shapes, C6 has 2.
    # pairs: unchanged by the three half turns, C6 only: the two sticks of each
    #   axis match, 3 shapes. C9 cannot have pairs: a middle stick unchanged by
    #   a half turn needs a whole layer of the centre, and there are three
    #   middle sticks and two layers.
    "C9-threes": lambda: symmetric(cluster("C9", NINE, 8), THIRD_TURNS, "C9-threes"),
    # outer: the six outer sticks match under the third-turn and the three
    #   middle sticks are free, the pattern the near-symmetry search kept finding
    "C9-outer": lambda: symmetric(cluster("C9", NINE, 8), THIRD_TURNS, "C9-outer", free=("X2", "Y2", "Z2")),
    # nine sticks with mirror symmetry. A half turn cannot be built in: it carries two
    # outer sticks onto themselves, and such a stick and the middle stick it crosses cannot
    # both stay whole. The mirror through the centre point pairs the outer sticks as three
    # left- and right-handed twins; with the third turns as well, all six are one shape in
    # two hands. Twins of opposite hand count as one shape (one colour) in these layouts.
    "C9-point": lambda: symmetric(cluster("C9", NINE, 8), (POINT_MIRROR,), "C9-point",
                                  free=("X2", "Y2", "Z2"), handed=True),
    "C9-six": lambda: symmetric(cluster("C9", NINE, 8), SIXFOLD, "C9-six", free=("X2", "Y2", "Z2"), handed=True),
    "C6-threes": lambda: symmetric(classic_six(), THIRD_TURNS, "C6-threes"),
    "C6-pairs": lambda: symmetric(classic_six(), half_turns(6), "C6-pairs"),
    "FW6-t1": lambda: frame_weave(travel=1),
    "FW6-t2": lambda: frame_weave(travel=2),
    # the same frames with the tunnels running right through: nothing but the
    # other sticks keeps a stick in, and a stick that leaves has escaped
    "FW6-t1-open": lambda: frame_weave(travel=1, open_ends=True, name="FW6-t1-open"),
    "FW6-t2-open": lambda: frame_weave(travel=2, open_ends=True, name="FW6-t2-open"),
}

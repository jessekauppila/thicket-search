"""Keys and doors: what one rounded stick does to a design.

A *key* is a stick rounded so that it can make a quarter turn. A *door* is a
position where it can. *World A* is everything a design can reach with square
sticks; *world B* is what the turned key adds.

`analyse` maps world A, then tries rounding one stick at a time just enough
for one turn somewhere in world A, and reports what that one rounded stick does
everywhere: where else it can turn, and whether the design then comes apart,
gains a second world, or neither. Each way of rounding is an *option*.

Labels
------
For the design:

- `opens without a key`: it comes apart with square sticks.
- `captive, no door possible`: no stick can be rounded to turn anywhere.
- `has door options`: at least one stick can; see the options.
- `not proven`: world A was not fully explored within the budget.

For each option:

- `opens by key`: with that stick rounded, something comes free.
- `captive with key`: still captive; the turn leads to a second world.
- `not proven`: the budget ran out.

The trimming rule
-----------------
Rounding may cost a cell no more than a set share (`max_cut`, a quarter by
default). Rounding a stick to its turning circle costs just over a fifth, so
this allows rounding and little else. It is a stand-in for how prints behave
and is measured by sample middles (see `turns.cell_centre_sweeps`).

Moves are counted the way a hand counts: a slide of any length is one move, a
quarter turn is one move, and the move that frees a group is one move.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Iterable, Optional, Sequence

from . import strength, turns
from .evaluator import CAPTIVE, DEFAULT_BUDGET, ESCAPES, NOT_PROVEN
from .geometry import Cell
from .twist import TwistEvaluator, stick_axis

OPENS_WITHOUT_KEY = "opens without a key"
NO_DOOR = "captive, no door possible"
HAS_OPTIONS = "has door options"
OPENS_BY_KEY = "opens by key"
CAPTIVE_WITH_KEY = "captive with key"

MAX_CUT = 0.25


# --- searching in whole moves ---------------------------------------------------

@dataclass
class MoveSearch:
    """Positions reached from a start, counted in moves."""
    distance: dict
    parent: dict                      # position -> (position before, move) ; the start -> None
    #: (moves, position before the freeing move, position once apart, group that is free, move)
    escape: Optional[tuple] = None
    #: every way something comes free in that same number of moves, in the same form
    escapes: list = field(default_factory=list)
    complete: bool = True             # False when the budget ran out

    def route(self, state) -> list:
        """The moves from the start to a position."""
        out = []
        while self.parent[state] is not None:
            state, move = self.parent[state]
            out.append(move)
        return out[::-1]


def search_moves(ev: TwistEvaluator, start=None, budget: int = DEFAULT_BUDGET) -> MoveSearch:
    """Breadth-first search in whole moves, stopping at the first level where
    something comes free. A move is ("slide", group, direction, cells) or
    ("turn", piece, axis code, +1 or -1)."""
    start = ev.normalize(start if start is not None else ev.home)
    found = MoveSearch({start: 0}, {start: None})
    if ev.n > 1:
        free = ev.separated_group(start)
        if free is not None:
            found.escape = (0, start, start, free, None)
            found.escapes.append(found.escape)
            return found
    steps: dict = {}

    def steps_from(state):
        if state not in steps:
            steps[state] = list(ev.steps(state))
        return steps[state]

    queue = deque([start])
    while queue:
        s = queue.popleft()
        here = found.distance[s]
        if found.escape is not None and here + 1 > found.escape[0]:
            break
        for group, d, new in steps_from(s):
            turn = isinstance(d[0], str)
            cells, cur = 1, new
            while True:
                move = ("turn", min(group), d[1], d[2]) if turn else ("slide", group, d, cells)
                free = ev.separated_group(cur)
                if free is not None:
                    found.escapes.append((here + 1, s, cur, free, move))
                    if found.escape is None:
                        found.escape = found.escapes[0]
                    break
                if cur not in found.distance:
                    if len(found.distance) >= budget:
                        found.complete = False
                        return found
                    found.distance[cur] = here + 1
                    found.parent[cur] = (s, move)
                    queue.append(cur)
                if turn:
                    break
                onward = next((n for g2, d2, n in steps_from(cur) if g2 == group and d2 == d), None)
                if onward is None:
                    break
                cells, cur = cells + 1, onward
    return found


def _part(ev: TwistEvaluator, members: Sequence[int]) -> TwistEvaluator:
    """The same evaluator for some of its pieces only."""
    return TwistEvaluator([ev.pieces[i] for i in members], axes=[ev.axes[i] for i in members],
                          profiles=[ev.profiles[i] for i in members],
                          axle_turns=ev.axle_turns, samples=ev.samples)


def take_apart(ev: TwistEvaluator, start=None, budget: int = DEFAULT_BUDGET) -> Optional[int]:
    """Moves to separate every piece from every other, or None if they cannot
    be (or the budget ran out). Each part is freed by a shortest route in
    turn, which is how a hand does it; where several groups can come free
    equally soon, the one that leads to the fewest moves overall is taken.
    The total is not guaranteed to be the least possible by any route."""
    if ev.n <= 1:
        return 0
    found = search_moves(ev, start, budget)
    best = None
    tried = set()
    for moves, _before, apart, group, _move in found.escapes:
        if (apart, group) in tried:
            continue
        tried.add((apart, group))
        total = max(moves, 1)         # lifting apart two parts that already lie apart is still a move
        for side in (sorted(group), sorted(set(range(ev.n)) - group)):
            rest = take_apart(_part(ev, side), [apart[i] for i in side], budget)
            if rest is None:
                total = None
                break
            total += rest
        if total is not None and (best is None or total < best):
            best = total
    return best


# --- keys ---------------------------------------------------------------------

@dataclass
class Option:
    """One way of rounding one stick, and what it does."""
    key: int                          # the piece that is rounded
    kind: str                         # "centre" or "axle"
    pivot: int                        # 0 for the centre line, else 1 + the axle cell (see twist.twist_pivot)
    designed_at: int                  # the world A position whose turn set the rounding
    #: the rounding that allows the turn: samples as (slice, a, b), named at home
    trim: frozenset = field(repr=False, default=frozenset())
    #: the fair measure of what is cut away (a subset of `trim`), for areas
    cut: frozenset = field(repr=False, default=frozenset())
    kept: float = 1.0                 # smallest share of any cell left after the cut
    beyond_rounding: float = 0.0      # largest share of a cell cut that rounding to the turning circle would not take
    trim_slices: tuple = ()
    ends_trimmed: bool = False
    door_positions: tuple = ()        # world A positions where the rounded key can turn
    door_turns: int = 0               # turns available at those positions, all pivots and both ways
    door_depth: int = 0               # moves from home to the nearest door
    door_at_home: bool = False
    label: str = ""
    world_a: int = 0
    positions: int = 0                # positions reached with the key rounded (before anything comes free)
    world_b: Optional[int] = None     # positions beyond world A, when captive with key
    opens_in: Optional[int] = None    # moves until the first group comes free
    take_apart: Optional[int] = None  # moves to take it fully apart
    #: joints before and after rounding, the turn joint and the key rule (`strength.key_report`)
    key_strength: dict = field(repr=False, default_factory=dict)

    def summary(self) -> dict:
        skip = {"trim", "cut", "door_positions"}
        out = {k: v for k, v in self.__dict__.items() if k not in skip}
        out["door_count"] = len(self.door_positions)
        out["trim_slices"] = list(self.trim_slices)
        return out


def _shares(ev: TwistEvaluator, key: int, pivot_index: int, r: int, cut: dict) -> tuple[float, float]:
    """(smallest share of a cell kept, largest share of a cell cut beyond rounding)."""
    n = ev.samples
    kind, pivot = ev.pivots(key)[pivot_index]
    width = ev._slots[key][5]
    radius = turns.turning_radius(kind, width, n)
    # the pivot as it lies on the stick at home, to judge samples named at home
    centre = (width * n // 2, width * n // 2)
    if kind == turns.CENTRE:
        home_pivot, axle_cell = centre, None
    else:
        i, j = turns.home_sample(pivot[0] // n, pivot[1] // n, width, r, 1)
        home_pivot, axle_cell = (i * n + n // 2, j * n + n // 2), (i, j)
    lost: dict = {}
    beyond: dict = {}
    for sl, ids in cut.items():
        for a, b in ids:
            cell = (sl, a // n, b // n)
            lost[cell] = lost.get(cell, 0) + 1
            rounding = (axle_cell is None or cell[1:] == axle_cell) and \
                turns.centre_beyond_circle(a, b, home_pivot, radius)
            if not rounding:
                beyond[cell] = beyond.get(cell, 0) + 1
    area = n * n
    return 1 - max(lost.values(), default=0) / area, max(beyond.values(), default=0) / area


def analyse(pieces: Iterable[Iterable[Cell]], axes: Optional[Sequence[Optional[int]]] = None,
            budget: int = DEFAULT_BUDGET, max_cut: float = MAX_CUT, max_options: int = 6,
            axle_turns: bool = True, keys: Optional[Iterable[int]] = None) -> dict:
    """Classify a design by what one rounded stick can do. See the module notes.

    Returns {"label", "world_a", "depth", "options": [Option, ...], "world": Exploration or None}.
    The `max_options` distinct roundings with the deepest doors are followed
    through, and returned strongest key first (by its turn joint). `keys` limits which pieces may be the key.
    """
    pieces = [frozenset(tuple(c) for c in p) for p in pieces]
    axes = list(axes) if axes is not None else [stick_axis(p) for p in pieces]
    square = TwistEvaluator(pieces, axes=axes, axle_turns=axle_turns)
    world = square.explore(budget)
    out = {"label": "", "world_a": world.n_positions, "depth": None, "options": [], "world": None}
    if world.status == ESCAPES:
        out["label"] = OPENS_WITHOUT_KEY
        return out
    if world.status == NOT_PROVEN:
        out["label"] = NOT_PROVEN
        return out
    out["world"] = world
    distance = world.distances(0, moves=True)
    out["depth"] = max(distance)
    allowed = set(range(len(pieces))) if keys is None else set(keys)

    # every turn in world A that trimming could allow, within the rule
    seen: dict = {}
    for a in sorted(range(world.n_positions), key=lambda a: -distance[a]):       # deepest first
        state = world.positions[a]
        for p in sorted(allowed):
            for k in range(len(square.pivots(p))):
                for turn in (1, -1):
                    need = square.turn_needs(state, p, k, turn)
                    if not need:
                        continue                  # impossible, or free already and so part of world A
                    cut = square.turn_needs(state, p, k, turn, middles=True)
                    kept, beyond = _shares(square, p, k, state[p][3], cut)
                    if 1 - kept > max_cut + 1e-9:
                        continue
                    trim = frozenset((sl, x, y) for sl, ids in need.items() for x, y in ids)
                    if (p, trim) not in seen:
                        seen[(p, trim)] = (a, k, state[p][3], cut, kept, beyond)
    if not seen:
        out["label"] = NO_DOOR
        return out
    out["label"] = HAS_OPTIONS

    in_a = set(world.positions)
    for (p, trim), (a, k, r, cut, kept, beyond) in list(seen.items())[:max_options]:
        kind = square.pivots(p)[k][0]
        profiles: list = [None] * len(pieces)
        profiles[p] = trim
        keyed = TwistEvaluator(pieces, axes=axes, axle_turns=axle_turns, profiles=profiles)
        doors, door_turns = [], 0
        for b, state in enumerate(world.positions):
            here = sum(1 for kk in range(len(keyed.pivots(p))) for t in (1, -1) if keyed.can_turn(state, p, kk, t))
            if here:
                doors.append(b)
                door_turns += here
        slices = tuple(sorted({t[0] for t in trim}))
        length = max(c[axes[p]] for c in pieces[p]) - min(c[axes[p]] for c in pieces[p]) + 1
        option = Option(
            key=p, kind=kind, pivot=square.pivot_name(p, r, k), designed_at=a, trim=trim,
            cut=frozenset((sl, x, y) for sl, ids in cut.items() for x, y in ids),
            kept=round(kept, 3), beyond_rounding=round(beyond, 3), trim_slices=slices,
            ends_trimmed=bool(slices) and (slices[0] == 0 or slices[-1] == length - 1),
            door_positions=tuple(doors), door_turns=door_turns,
            door_depth=min(distance[b] for b in doors), door_at_home=0 in doors,
            world_a=world.n_positions,
        )
        ends = strength.exposed_ends(square.cells(world.positions[a]), p, axes[p])
        option.key_strength = strength.key_report(pieces[p], axes[p], option.cut, square.samples, ends)
        full = keyed.explore(budget)
        option.positions = full.n_positions
        if full.status == CAPTIVE:
            option.label = CAPTIVE_WITH_KEY
            option.world_b = sum(1 for s in full.positions if s not in in_a)
        elif full.status == ESCAPES:
            option.label = OPENS_BY_KEY
            found = search_moves(keyed, budget=budget)
            option.opens_in = found.escape[0] if found.escape else None
            option.take_apart = take_apart(keyed, budget=budget)
        else:
            option.label = NOT_PROVEN
        out["options"].append(option)
    # the stronger key first; then the centre key, the owner's preference; then the deeper door
    out["options"].sort(key=lambda o: (-o.key_strength["turn_joint_after"], o.kind != turns.CENTRE, -o.door_depth))
    return out

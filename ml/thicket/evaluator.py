"""The evaluator: every position a design can reach by sliding, and what that shows.

Model
-----
Pieces sit on the cubic grid. A *cell step* slides a group of pieces one cell
along an axis. Pushing a piece carries along every piece it would run into, so
the group that moves is the smallest set that can move with it; such a group is
always in contact (each member is pushed by another member).

A *position* is the arrangement of all pieces relative to one another. Sliding
the whole assembly is not a move.

A design *escapes* when some group of pieces can be pulled away from the rest:
a plane perpendicular to an axis separates them. It is *captive* when every
reachable position has been visited and none lets anything escape. If the
position budget runs out first the answer is *not proven*: that is not the same
as captive and is reported separately.

Limits of the model: no twisting or rotating moves, and no moves at an angle to
the grid. "Captive" means captive under axis-aligned slides.

Two ways of counting
--------------------
- *cell steps*: one cell of travel is one step (what the research prototype counted).
- *moves*: one slide of any length by the same group in the same direction is
  one move, the way a hand counts.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Iterable, Iterator, Optional

from .geometry import Cell

CAPTIVE = "captive"
ESCAPES = "escapes"
NOT_PROVEN = "not_proven"

DIRECTIONS: tuple[Cell, ...] = (
    (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1),
)

State = tuple[Cell, ...]                      # offset of each piece from home; piece 0 at (0,0,0)
MoveLabel = tuple[frozenset, int]             # (pieces that move, axis); 3 and up is a turn (twist.py)
MoveKey = tuple[MoveLabel, int]               # (label, +1 or -1)

DEFAULT_BUDGET = 4000


@dataclass
class Exploration:
    """The result of exploring a design."""
    status: str
    n_pieces: int
    positions: list[State]
    #: transitions[a][(label, sign)] = b : one cell step from position a to position b
    transitions: list[dict[MoveKey, int]]
    #: when status is 'escapes': the group that comes free and the position it does so in
    escape_group: Optional[frozenset] = None
    escape_state: Optional[State] = None
    _step_adj: Optional[list[list[int]]] = field(default=None, repr=False)
    _move_adj: Optional[list[list[int]]] = field(default=None, repr=False)

    @property
    def n_positions(self) -> int:
        return len(self.positions)

    # --- the two graphs ---------------------------------------------------
    def step_neighbors(self) -> list[list[int]]:
        """Positions one cell step away from each position."""
        if self._step_adj is None:
            self._step_adj = [sorted(set(t.values()) - {a}) for a, t in enumerate(self.transitions)]
        return self._step_adj

    def move_neighbors(self) -> list[list[int]]:
        """Positions one move away: any distance, same group, same direction."""
        if self._move_adj is None:
            adj = []
            for a, t in enumerate(self.transitions):
                reach = set()
                for key in t:
                    if key[0][1] >= 3:
                        reach.add(t[key])     # a quarter turn is one move; turns do not run on
                        continue
                    cur = a
                    while key in self.transitions[cur]:
                        cur = self.transitions[cur][key]
                        reach.add(cur)
                reach.discard(a)
                adj.append(sorted(reach))
            self._move_adj = adj
        return self._move_adj

    # --- measurements -------------------------------------------------------
    def labels(self) -> set[MoveLabel]:
        return {label for t in self.transitions for (label, _sign) in t}

    def n_step_edges(self) -> int:
        return sum(len(n) for n in self.step_neighbors()) // 2

    def distances(self, start: int = 0, moves: bool = False) -> list[int]:
        adj = self.move_neighbors() if moves else self.step_neighbors()
        dist = [-1] * len(adj)
        dist[start] = 0
        queue = deque([start])
        while queue:
            a = queue.popleft()
            for b in adj[a]:
                if dist[b] < 0:
                    dist[b] = dist[a] + 1
                    queue.append(b)
        return dist

    def depth(self, moves: bool = False) -> int:
        """How far the farthest position is from home."""
        return max(self.distances(0, moves))

    def longest_route(self, moves: bool = False) -> int:
        """The greatest shortest-path distance between any two positions."""
        return max(max(self.distances(a, moves)) for a in range(self.n_positions))

    def longest_slide(self) -> int:
        """The longest single move, in cells."""
        best = 0
        for a, t in enumerate(self.transitions):
            for key in t:
                (label, sign) = key
                if label[1] >= 3 or (label, -sign) in t:
                    continue          # a turn, or not the start of a run in this direction
                length, cur = 0, a
                while key in self.transitions[cur]:
                    cur = self.transitions[cur][key]
                    length += 1
                best = max(best, length)
        return best

    def freedom(self) -> float:
        """Average number of axes (0 to 3) along which something can slide. A proxy for rattle."""
        total = sum(len({label[1] for (label, _s) in t}) for t in self.transitions)
        return total / self.n_positions

    def summary(self) -> dict:
        """Counts for a fully explored (captive) design."""
        labels = self.labels()
        degree = [len(n) for n in self.step_neighbors()]
        moving = set().union(*[label[0] for label in labels]) if labels else set()
        return {
            "status": self.status,
            "positions": self.n_positions,
            "step_edges": self.n_step_edges(),
            "longest_route_steps": self.longest_route(moves=False),
            "longest_route_moves": self.longest_route(moves=True),
            "depth_steps": self.depth(moves=False),
            "depth_moves": self.depth(moves=True),
            "dead_ends": sum(1 for d in degree if d == 1),
            "max_degree": max(degree) if degree else 0,
            "distinct_moves": len(labels),
            "pieces_moving": len(moving),
            "group_moves": sum(1 for label in labels if len(label[0]) > 1),
            "longest_slide": self.longest_slide(),
            "freedom": round(self.freedom(), 2),
        }


class Evaluator:
    """Explores the positions of one set of pieces."""

    def __init__(self, pieces: Iterable[Iterable[Cell]]):
        self.pieces: list[frozenset] = [frozenset(tuple(c) for c in p) for p in pieces]
        self.n = len(self.pieces)
        if self.n == 0:
            raise ValueError("no pieces")
        self._lo = [tuple(min(c[a] for c in p) for a in range(3)) for p in self.pieces]
        self._hi = [tuple(max(c[a] for c in p) for a in range(3)) for p in self.pieces]
        # Overlap answers are remembered per (i, j, relative offset). They are
        # worked out on demand, which keeps start-up cheap for large pieces
        # such as a frame.
        self._overlaps: dict[tuple[int, int, Cell], bool] = {}
        self.home: State = tuple((0, 0, 0) for _ in range(self.n))

    # --- geometry of one position ------------------------------------------
    def overlap(self, i: int, j: int, oi: Cell, oj: Cell) -> bool:
        """Do pieces i and j share a cell when placed at offsets oi and oj?"""
        delta = (oi[0] - oj[0], oi[1] - oj[1], oi[2] - oj[2])
        key = (i, j, delta)
        hit = self._overlaps.get(key)
        if hit is None:
            dx, dy, dz = delta
            a, b = self.pieces[i], self.pieces[j]
            if len(a) <= len(b):
                hit = any((x + dx, y + dy, z + dz) in b for x, y, z in a)
            else:
                hit = any((x - dx, y - dy, z - dz) in a for x, y, z in b)
            self._overlaps[key] = hit
            self._overlaps[(j, i, (-dx, -dy, -dz))] = hit
        return hit

    def pushed_group(self, state: State, p: int, d: Cell) -> frozenset:
        """The smallest set of pieces that must move when piece p steps in direction d."""
        group = {p}
        frontier = [p]
        while frontier:
            i = frontier.pop()
            oi = state[i]
            moved = (oi[0] + d[0], oi[1] + d[1], oi[2] + d[2])
            for j in range(self.n):
                if j not in group and self.overlap(i, j, moved, state[j]):
                    group.add(j)
                    frontier.append(j)
        return frozenset(group)

    def separated_group(self, state: State) -> Optional[frozenset]:
        """A group that a plane separates from the rest, or None.

        Checks every way of splitting the pieces, not only the group that just moved.
        """
        for axis in range(3):
            order = sorted(range(self.n), key=lambda i: self._lo[i][axis] + state[i][axis])
            reach = self._hi[order[0]][axis] + state[order[0]][axis]
            for k in range(1, self.n):
                i = order[k]
                if self._lo[i][axis] + state[i][axis] > reach:
                    return frozenset(order[:k])
                reach = max(reach, self._hi[i][axis] + state[i][axis])
        return None

    @staticmethod
    def normalize(state: Iterable[Cell]) -> State:
        state = tuple(state)
        ox, oy, oz = state[0]
        return tuple((x - ox, y - oy, z - oz) for x, y, z in state)

    def label(self, group: frozenset, d: Cell) -> MoveKey:
        """Name a cell step. A group moving one way is the same relative motion as
        the rest moving the other way, so the smaller side is used as the name."""
        rest = frozenset(range(self.n)) - group
        if len(group) > len(rest) or (len(group) == len(rest) and 0 in group):
            group, d = rest, (-d[0], -d[1], -d[2])
        axis = 0 if d[0] else (1 if d[1] else 2)
        return (group, axis), d[0] + d[1] + d[2]

    def steps(self, state: State) -> Iterator[tuple[frozenset, Cell, State]]:
        """Every cell step from a position: (group that is pushed, direction, new position)."""
        seen = set()
        for d in DIRECTIONS:
            for p in range(self.n):
                group = self.pushed_group(state, p, d)
                if len(group) == self.n or (group, d) in seen:
                    continue
                seen.add((group, d))
                yield group, d, self.normalize(
                    (s[0] + d[0], s[1] + d[1], s[2] + d[2]) if i in group else s
                    for i, s in enumerate(state)
                )

    def touching(self, state: State, group: Iterable[int]) -> bool:
        """True if the pieces of the group form one body through face contact."""
        group = list(group)
        seen = {group[0]}
        stack = [group[0]]
        while stack:
            i = stack.pop()
            for j in group:
                if j in seen:
                    continue
                oi, oj = state[i], state[j]
                if any(self.overlap(i, j, (oi[0] + d[0], oi[1] + d[1], oi[2] + d[2]), oj)
                       for d in DIRECTIONS):
                    seen.add(j)
                    stack.append(j)
        return len(seen) == len(group)

    # --- exploration ---------------------------------------------------------
    def explore(self, budget: int = DEFAULT_BUDGET) -> Exploration:
        """Visit every reachable position, stopping early if something escapes
        or the budget of positions is used up."""
        free = self.separated_group(self.home) if self.n > 1 else None
        if free is not None:
            return Exploration(ESCAPES, self.n, [self.home], [{}], free, self.home)
        index = {self.home: 0}
        positions = [self.home]
        transitions: list[dict[MoveKey, int]] = [{}]
        queue = deque([0])
        while queue:
            a = queue.popleft()
            for group, d, new in self.steps(positions[a]):
                b = index.get(new)
                if b is None:
                    free = self.separated_group(new)
                    if free is not None:
                        return Exploration(ESCAPES, self.n, positions, transitions, free, new)
                    if len(positions) >= budget:
                        return Exploration(NOT_PROVEN, self.n, positions, transitions)
                    b = len(positions)
                    index[new] = b
                    positions.append(new)
                    transitions.append({})
                    queue.append(b)
                (label, sign) = self.label(group, d)
                transitions[a][(label, sign)] = b
                # The way back is the same sticks sliding the other way. It is
                # not always a "smallest pushed group" seen from b (several
                # sticks may each be free to return alone), so record it here
                # to keep every step two-way.
                transitions[b].setdefault((label, -sign), a)
        return Exploration(CAPTIVE, self.n, positions, transitions)


def explore(pieces: Iterable[Iterable[Cell]], budget: int = DEFAULT_BUDGET) -> Exploration:
    return Evaluator(pieces).explore(budget)


# --- taking a design fully apart ----------------------------------------------

COMES_APART = "comes_apart"
STAYS_TOGETHER = "stays_together"


def disassembly(pieces: Iterable[Iterable[Cell]], budget: int = DEFAULT_BUDGET) -> str:
    """Can the pieces be separated into single pieces by sliding?

    Returns 'comes_apart', 'stays_together' or 'not_proven'.

    When some group escapes, each side is checked on its own. Which escape is
    taken first does not change the answer: slides are reversible, so a group
    that cannot come apart on its own cannot come apart inside a larger assembly
    either. The answer is exact within the model unless a budget runs out.
    """
    pieces = [frozenset(tuple(c) for c in p) for p in pieces]
    if len(pieces) <= 1:
        return COMES_APART
    result = Evaluator(pieces).explore(budget)
    if result.status == CAPTIVE:
        return STAYS_TOGETHER
    if result.status == NOT_PROVEN:
        return NOT_PROVEN
    state, group = result.escape_state, result.escape_group
    moved = [
        frozenset((x + o[0], y + o[1], z + o[2]) for x, y, z in p)
        for p, o in zip(pieces, state)
    ]
    side_a = [p for i, p in enumerate(moved) if i in group]
    side_b = [p for i, p in enumerate(moved) if i not in group]
    answers = (disassembly(side_a, budget), disassembly(side_b, budget))
    if STAYS_TOGETHER in answers:
        return STAYS_TOGETHER
    if NOT_PROVEN in answers:
        return NOT_PROVEN
    return COMES_APART

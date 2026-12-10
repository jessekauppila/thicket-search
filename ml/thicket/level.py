"""The level of an assembly: how many moves it takes to remove the first piece.

This follows the convention puzzle solvers such as BurrTools use, so the two
can be compared:

- a move slides any group of pieces any distance along one axis, as long as
  nothing is in the way;
- the move that takes a piece (or group) away for good counts as a move;
- the level is the smallest number of moves that removes something.

It differs from `Exploration.longest_route(moves=True)` in one way: here a
group may be any set of pieces that can move together, not only the smallest
set pushed by one piece. Two unrelated sticks sliding the same way at once is
one move here.
"""
from __future__ import annotations

from collections import deque
from typing import Iterable, Optional

from .evaluator import DIRECTIONS, Evaluator, State
from .geometry import Cell


def _closed_groups(ev: Evaluator, state: State, d: Cell) -> set[frozenset]:
    """Every set of pieces that can step in direction d together."""
    minimal = {ev.pushed_group(state, p, d) for p in range(ev.n)}
    minimal = [g for g in minimal if len(g) < ev.n]
    groups: set[frozenset] = set()
    frontier = set(minimal)
    while frontier:
        groups |= frontier
        frontier = {a | b for a in frontier for b in minimal if len(a | b) < ev.n} - groups
    return groups


def _runs_free(ev: Evaluator, state: State, group: frozenset, d: Cell, far: int) -> bool:
    """Can the group keep sliding in direction d without ever hitting the rest?"""
    rest = [j for j in range(ev.n) if j not in group]
    for k in range(1, far + 1):
        for i in group:
            o = state[i]
            moved = (o[0] + d[0] * k, o[1] + d[1] * k, o[2] + d[2] * k)
            if any(ev.overlap(i, j, moved, state[j]) for j in rest):
                return False
    return True


def first_removal(pieces: Iterable[Iterable[Cell]], budget: int = 20000):
    """Search by moves for the quickest removal.

    Returns (level, group removed, state before removal), or None if nothing
    can ever be removed, or the string 'not_proven' if the budget ran out.
    """
    ev = Evaluator(pieces)
    if ev.n < 2:
        return None
    # farther than this and two pieces can no longer touch
    far = sum(max(ev._hi[i][a] - ev._lo[i][a] + 1 for a in range(3)) for i in range(ev.n)) + 1
    seen = {ev.home: 0}
    queue = deque([ev.home])
    while queue:
        state = queue.popleft()
        depth = seen[state]
        steps = []
        for d in DIRECTIONS:
            for group in _closed_groups(ev, state, d):
                if _runs_free(ev, state, group, d, far):
                    return depth + 1, group, state
                steps.append((group, d))
        for group, d in steps:
            rest = [j for j in range(ev.n) if j not in group]
            k = 1
            while True:
                moved = {i: (state[i][0] + d[0] * k, state[i][1] + d[1] * k, state[i][2] + d[2] * k)
                         for i in group}
                if any(ev.overlap(i, j, moved[i], state[j]) for i in group for j in rest):
                    break
                new = ev.normalize(moved.get(i, state[i]) for i in range(ev.n))
                if new not in seen:
                    if len(seen) >= budget:
                        return "not_proven"
                    seen[new] = depth + 1
                    queue.append(new)
                k += 1
    return None


def level(pieces: Iterable[Iterable[Cell]], budget: int = 20000) -> Optional[int]:
    """Moves to remove the first piece; None if captive. Raises if not proven."""
    found = first_removal(pieces, budget)
    if found == "not_proven":
        raise RuntimeError("ran out of budget before finding a removal or proving there is none")
    return None if found is None else found[0]

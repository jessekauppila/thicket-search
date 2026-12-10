"""Best-of-each-niche search over a layout's designs.

The search keeps an archive with one design per *niche* (a combination of
movement type, map size, number of sticks moving and so on) and keeps the
highest-scoring design found for each. New candidates are made by changing a
few cells of a design already in the archive. This is the same idea as the
research prototype's stage-B search, rewritten for any layout.

The score is a placeholder until real prints have been rated by hand.

With `doors` switched on, every captive design is also tried with each stick
in turn as a round key (`door_measures`), and the niches and score take the
best key into account: whether it has a door, how hidden the door is, and what
lies behind it.
"""
from __future__ import annotations

import random
import time
from typing import Optional, Sequence

import math

from . import mechanism, strength
from .evaluator import CAPTIVE, ESCAPES, Evaluator
from .layouts import EMPTY, Layout

Genome = tuple[int, ...]


def _unsound(layout: Layout, genome: Sequence[int]) -> int:
    """How many sticks are broken or too thin."""
    pieces = layout.build(genome)
    from .geometry import is_connected
    from .layouts import neck
    return sum(
        1 for piece, axis in zip(pieces, layout.axes)
        if axis is not None and (not is_connected(piece) or neck(piece, axis) < layout.min_neck)
    )


def random_genome(layout: Layout, rng: random.Random, empty_share: float, tries: int = 4000) -> Optional[Genome]:
    """A random sound design: give every open cell to a random owner, repair
    until every stick is sound, then carve cells out while it stays sound."""
    genome = [rng.choice(owners) for _cell, owners in layout.variable]
    bad = _unsound(layout, genome)
    for _ in range(tries):
        if bad == 0:
            break
        k = rng.randrange(len(genome))
        owners = layout.variable[k][1]
        if len(owners) < 2:
            continue
        old = genome[k]
        genome[k] = rng.choice(owners)
        now = _unsound(layout, genome)
        if now <= bad:
            bad = now
        else:
            genome[k] = old
    if bad:
        return None
    order = list(range(len(genome)))
    rng.shuffle(order)
    for k in order[:int(len(genome) * min(1.0, empty_share * 1.5))]:
        if rng.random() < 0.67:
            old = genome[k]
            genome[k] = EMPTY
            if not layout.valid(layout.build(genome)):
                genome[k] = old
    return tuple(genome)


def mutate(layout: Layout, genome: Genome, rng: random.Random, tries: int = 30) -> Optional[Genome]:
    """Change one to three cells; keep the first result whose sticks are sound."""
    for _ in range(tries):
        new = list(genome)
        for _ in range(rng.choice((1, 1, 1, 2, 2, 3))):
            k = rng.randrange(len(new))
            choices = [o for o in layout.variable[k][1] + (EMPTY,) if o != new[k]]
            new[k] = rng.choice(choices)
        new = tuple(new)
        if new != genome and layout.valid(layout.build(new)):
            return new
    return None


_TWINS: dict = {}


def _twin_maps(layout: Layout) -> list:
    """Every way of laying one stick's slot onto another's: (from, to, cell map)."""
    if layout.name not in _TWINS:
        from .geometry import ROTATIONS, apply
        full = [set(f) | {c for c, owners in layout.variable if i in owners} for i, f in enumerate(layout.fixed)]
        maps = []
        for i, a in enumerate(full):
            for j, b in enumerate(full):
                if i == j or layout.axes[i] is None or layout.axes[j] is None:
                    continue
                low = [min(c[k] for c in b) for k in range(3)]
                for rot in ROTATIONS:
                    turned = {c: apply(rot, c) for c in a}
                    shift = [low[k] - min(t[k] for t in turned.values()) for k in range(3)]
                    cells = {c: (t[0] + shift[0], t[1] + shift[1], t[2] + shift[2]) for c, t in turned.items()}
                    if set(cells.values()) == b:
                        maps.append((i, j, cells))
        _TWINS[layout.name] = maps
    return _TWINS[layout.name]


def _box_maps(layout: Layout) -> list:
    """The 47 ways of turning or mirroring the layout's box onto itself, each
    as a function of a cell (doing nothing is left out)."""
    import itertools
    cells = [c for f in layout.fixed for c in f] + [c for c, _o in layout.variable]
    lo = [min(c[k] for c in cells) for k in range(3)]
    hi = [max(c[k] for c in cells) for k in range(3)]
    if len({hi[k] - lo[k] for k in range(3)}) != 1:
        return []
    out = []
    for perm in itertools.permutations(range(3)):
        for flip in itertools.product((False, True), repeat=3):
            if perm == (0, 1, 2) and not any(flip):
                continue
            out.append(lambda c, perm=perm, flip=flip: tuple(
                lo[k] + hi[perm[k]] - c[perm[k]] if flip[k] else lo[k] + c[perm[k]] - lo[perm[k]] for k in range(3)))
    return out


_MIRRORS: dict = {}


def _mirror_maps(layout: Layout) -> list:
    """Every way one of the layout's own symmetries carries a stick's slot
    onto another stick's slot: (from, to, cell map). Unlike `_twin_maps`
    the map is of the whole toy, so the copy sits where the symmetry puts it."""
    if layout.name not in _MIRRORS:
        full = [set(f) | {c for c, owners in layout.variable if i in owners} for i, f in enumerate(layout.fixed)]
        sticks = [i for i, axis in enumerate(layout.axes) if axis is not None]
        maps = []
        for g in _box_maps(layout):
            images = {i: {g(c) for c in full[i]} for i in sticks}
            to = {i: [j for j in sticks if full[j] == images[i]] for i in sticks}
            if any(len(m) != 1 for m in to.values()):
                continue                               # not a symmetry of this layout
            maps += [(i, to[i][0], {c: g(c) for c in full[i]}) for i in sticks if to[i][0] != i]
        _MIRRORS[layout.name] = maps
    return _MIRRORS[layout.name]


def mirror_stick(layout: Layout, genome: Genome, rng: random.Random, tries: int = 12) -> Optional[Genome]:
    """Make one stick the image of another under a symmetry of the whole
    layout, so the toy comes one stick closer to looking the same from two sides."""
    return copy_shape(layout, genome, rng, tries, _mirror_maps(layout))


def copy_shape(layout: Layout, genome: Genome, rng: random.Random, tries: int = 12,
               maps: Optional[list] = None) -> Optional[Genome]:
    """Make one stick the same shape as another, where the layout allows it:
    lay the first stick's slot onto the second's and give the second stick
    the matching cells. This is how designs with repeated shapes are found
    in a layout that does not force them."""
    maps = _twin_maps(layout) if maps is None else maps
    if not maps or layout.copies:
        return None
    index = {cell: k for k, (cell, _owners) in enumerate(layout.variable)}
    for _ in range(tries):
        i, j, cells = rng.choice(maps)
        new = list(genome)
        has = layout.build(genome)[i]
        for c, d in cells.items():
            k = index.get(d)
            if k is None:
                continue                               # a cell stick j always has
            owners = layout.variable[k][1]
            if c in has:
                if j in owners:
                    new[k] = j
            elif new[k] == j:
                others = [o for o in owners if o != j]
                new[k] = rng.choice(others + [EMPTY]) if rng.random() < 0.5 else EMPTY
        new = tuple(new)
        if new != genome and layout.valid(layout.build(new)):
            return new
    return None


def size_band(positions: int) -> int:
    """1, 2-4, 5-8, 9-16, ... as 0, 1, 2, 3, ..."""
    band = 0
    while (1 << band) < positions:
        band += 1
    return band


OPENS = "opens"          # the turned key lets something come free
SECOND = "second"        # the turn reaches arrangements sliding never does
LOCK = "lock"            # the turn leads nowhere new, but holds the toy still
TURNS = "turns"          # the key turns and nothing else changes
NO_KEY = "none"


FIT = "fit"              # value of `doors` that rounds the key only where its door needs it
FIT_KEYS = "fit-keys"    # as FIT, and then looks for a second, third and fourth hidden key


def round_showing(pieces: Sequence[frozenset], key: int, axis: int, slices: Sequence[int]) -> int:
    """How much of the key's round part can be seen with the toy at home:
    cube faces of its rounded slices that open onto the space outside the
    toy. 0 means the closed toy shows square sticks only."""
    from .geometry import FACE_DIRS
    occupied = set().union(*pieces)
    lo = [min(c[k] for c in occupied) - 1 for k in range(3)]
    hi = [max(c[k] for c in occupied) + 1 for k in range(3)]
    outside, todo = {tuple(lo)}, [tuple(lo)]
    while todo:
        x, y, z = todo.pop()
        for dx, dy, dz in FACE_DIRS:
            n = (x + dx, y + dy, z + dz)
            if n not in outside and n not in occupied and all(lo[k] <= n[k] <= hi[k] for k in range(3)):
                outside.add(n)
                todo.append(n)
    low, rounded = min(c[axis] for c in pieces[key]), set(slices)
    return sum(1 for (x, y, z) in pieces[key] if (x, y, z)[axis] - low in rounded
               for dx, dy, dz in FACE_DIRS if (x + dx, y + dy, z + dz) in outside)


def shape_measures(layout: Layout, pieces: Sequence[frozenset], key: Optional[int] = None) -> dict:
    """How many different stick shapes a design has (turning a stick over does
    not make it a different shape; its mirror image does), and how many cube
    faces sticks of the same shape share at home. A rounded `key` is a shape
    of its own, whatever square stick it was cut from."""
    from .geometry import FACE_DIRS, ROTATIONS, SYMMETRIES, canonical_form
    sticks = [i for i, axis in enumerate(layout.axes) if axis is not None]
    # in a layout built on a mirror, a left- and a right-handed twin are one shape
    same = SYMMETRIES if layout.handed else ROTATIONS
    shape = {i: canonical_form([pieces[i]], same) for i in sticks}
    if key is not None:
        shape[key] = "key"
    touching = 0
    for n, i in enumerate(sticks):
        for j in sticks[n + 1:]:
            if shape[i] == shape[j]:
                touching += sum(1 for (x, y, z) in pieces[i] for dx, dy, dz in FACE_DIRS
                                if (x + dx, y + dy, z + dz) in pieces[j])
    # how many of the cube's 48 symmetries (mirror images included) leave the
    # assembled toy looking the same, sticks told apart only by where they are
    from .geometry import SYMMETRIES, _normalized, transform
    solid = [frozenset(pieces[i]) for i in sticks]
    home = _normalized(solid)
    same = sum(1 for sym in SYMMETRIES if _normalized(transform(sym, solid)) == home)
    # near symmetry: the most sticks that one turn or mirroring of the whole toy
    # (other than doing nothing) lands exactly on a stick
    have = set(solid)
    matched = max((sum(1 for p in solid if frozenset(g(c) for c in p) in have) for g in _box_maps(layout)), default=0)
    return {"shapes": len(set(shape.values())), "same_shape_touching": touching, "symmetries": same,
            "sticks_matched": matched, "sticks": len(sticks)}


def hand_measures(full, labels: Sequence[str], axes: Sequence[Optional[int]], world_a: int) -> dict:
    """What the hands have to do to reach the door.

    Every step in the map is one push: a stick is pushed and carries whatever
    is in its way. The *carry* of a step is how many sticks move, counted on
    the smaller side (five moving one way is four moving the other). A move
    with carry 1 is one stick sliding alone.

    `door_carry`: the smallest carry that still gets from home to a door.
    `hand_door`: moves to the nearest door with that carry, a run of the same
    step counting once. `hand_route`: one such route, as stick(s), direction.
    `solo_reach`: the share of positions reached one stick at a time.
    `route_rhythm`: something to remember the route by. 2 when it goes
    direction by direction in three or more equal runs (two moves along x,
    two along z, two along y) or repeats a phrase three times; 1 for two
    equal runs, a phrase played twice, or a route whose directions read the
    same backwards; else 0. Groups count too: three or more runs, each of two
    moves or more, in at most two lengths score 2, other such groups 1. Runs of a single move do not count as equal runs. `route_axes`: directions the route uses.
    `route_sideways`: moves on the route where a stick travels across its length.
    """
    from collections import deque
    from .twist import is_twist
    T = full.transitions
    n = full.n_pieces

    def to_door(carry: int):
        parent, queue = {0: None}, deque([0])
        while queue:
            a = queue.popleft()
            if any(is_twist(label) for (label, _s) in T[a]):
                route, stops = [], []
                while parent[a] is not None:
                    stops.append(a)
                    a, key = parent[a]
                    route.append(key)
                return route[::-1], stops[::-1]
            for key in T[a]:
                if is_twist(key[0]) or len(key[0][0]) > carry:
                    continue
                cur = a
                while key in T[cur]:
                    cur = T[cur][key]
                    if cur not in parent:
                        parent[cur] = (a, key)
                        queue.append(cur)
        return None

    carry, route, stops = 0, None, []
    for carry in range(1, n // 2 + 1):
        found = to_door(carry)
        if found is not None:
            route, stops = found
            break
    seen, queue = {0}, deque([0])
    while queue:
        a = queue.popleft()
        for (label, _s), b in T[a].items():
            if not is_twist(label) and len(label[0]) == 1 and b not in seen:
                seen.add(b)
                queue.append(b)
    route = route or []
    runs = []
    for (_group, axis), _sign in route:
        if runs and runs[-1][0] == axis:
            runs[-1][1] += 1
        else:
            runs.append([axis, 1])
    even = len({length for _axis, length in runs}) == 1 and runs[0][1] >= 2
    # a rhythm is something to remember the route by: equal runs, or a phrase
    # of moves (direction and way) that repeats, or a route that reads the
    # same backwards
    beat = [(axis, sign) for (_group, axis), sign in route]
    repeats = max((len(beat) // p for p in range(2, len(beat) // 2 + 1)
                   if len(beat) % p == 0 and beat == beat[:p] * (len(beat) // p)), default=0)
    mirrored = len(beat) >= 4 and [axis for axis, _s in beat] == [axis for axis, _s in beat][::-1]
    # groups: every run at least two moves long (three along z, three along y,
    # three along z, five back along y); best when the runs come in one or two lengths
    grouped = len(runs) >= 2 and all(length >= 2 for _axis, length in runs)
    lengths = len({length for _axis, length in runs})
    rhythm = (2 if (even and len(runs) >= 3) or repeats >= 3 or (grouped and len(runs) >= 3 and lengths <= 2) else
              1 if grouped or repeats == 2 or mirrored else 0)
    return {
        "door_carry": carry,
        "hand_door": len(route),
        "hand_stops": stops,          # the position each push ends at; a push may stop short of the end of its run
        "hand_route": [["+".join(labels[i] for i in sorted(group)), "xyz"[axis], sign] for (group, axis), sign in route],
        "solo_reach": round(len(seen) / max(world_a, 1), 3),
        "route_rhythm": rhythm,
        "route_axes": len({axis for axis, _length in runs}),
        "route_sideways": sum(1 for (group, axis), _s in route if any(axes[i] != axis for i in group)),
    }


def world_measures(full, rich: int = 5) -> dict:
    """The worlds of a toy with a key: sets of positions joined by sliding
    alone, with turns of the key leading from one to another. `world_new`
    lists, for each world in the order a walk from home first enters it, how
    many arrangements of the sticks it holds that no earlier world does.
    `worlds` counts home and every later world that adds at least `rich`."""
    from .twist import is_twist
    n = len(full.positions)
    world, doors = [-1] * n, []

    def flood(start: int, w: int) -> None:
        world[start] = w
        todo = [start]
        while todo:
            a = todo.pop()
            for (label, _sign), b in full.transitions[a].items():
                if is_twist(label):
                    doors.append(b)
                elif world[b] < 0:
                    world[b] = w
                    todo.append(b)

    flood(0, 0)
    count, k = 1, 0
    while k < len(doors):
        if world[doors[k]] < 0:
            flood(doors[k], count)
            count += 1
        k += 1
    held = [set() for _ in range(count)]
    for a in range(n):
        if world[a] >= 0:
            held[world[a]].add(tuple(o[:3] for o in full.positions[a]))
    seen, new = set(), []
    for arrangements in held:
        new.append(len(arrangements - seen))
        seen |= arrangements
    return {"worlds": 1 + sum(1 for v in new[1:] if v >= rich), "world_new": new}


def route_refrain(hand_route) -> dict:
    """Repeats in a hand route. `route_refrain`: the length of the longest
    block of pushes (same sticks, same directions, two or more pushes) that
    comes twice without overlapping. `route_answer`: the same, but the second
    time the sticks may go another way."""
    def longest(seq) -> int:
        n = len(seq)
        for size in range(n // 2, 1, -1):
            for a in range(n - 2 * size + 1):
                if any(seq[a:a + size] == seq[b:b + size] for b in range(a + size, n - size + 1)):
                    return size
        return 0
    return {"route_refrain": longest([(label, axis, sign) for label, axis, sign in hand_route]),
            "route_answer": longest([label for label, _axis, _sign in hand_route])}


def route_marks(pieces: Sequence[frozenset], full, key: int, labels: Sequence[str], hand_route, stops) -> dict:
    """Could magnets mark the way? `route_marks`: stops on the route by hand
    (where each push ends) at which some pair of faces on two sticks meets
    that meets nowhere off the route and not at home; an attracting pair
    there pulls the toy into that stop and nowhere wrong. `route_stops`: the
    stops there are. Faces meeting flush only; the key carries no magnets.
    Recorded, not scored."""
    from .geometry import FACE_DIRS
    from .twist import is_twist
    T, labels = full.transitions, list(labels)
    cur, on_route = 0, {0}
    for (sticks, axis, sign), stop in zip(hand_route, stops):
        group = frozenset(labels.index(name) for name in sticks.split("+"))
        step = next(k for k in T[cur] if not is_twist(k[0]) and frozenset(k[0][0]) == group
                    and k[0][1] == "xyz".index(axis) and k[1] == sign)
        while cur != stop:
            cur = T[cur][step]
            on_route.add(cur)
    marked: set = set()
    others = [i for i in range(len(pieces)) if i != key]
    for x, i in enumerate(others):
        for j in others[x + 1:]:
            where: dict = {}                 # how the two sticks sit -> positions where they sit so
            for a, state in enumerate(full.positions):
                rel = (state[j][0] - state[i][0], state[j][1] - state[i][1], state[j][2] - state[i][2])
                where.setdefault(rel, set()).add(a)
            meets: dict = {}                 # a face of one and a face of the other -> positions where they meet
            for rel, at in where.items():
                for a in pieces[i]:
                    for d in FACE_DIRS:
                        b = (a[0] + d[0] - rel[0], a[1] + d[1] - rel[1], a[2] + d[2] - rel[2])
                        if b in pieces[j]:
                            meets.setdefault((a, b), set()).update(at)
            for at in meets.values():
                if 0 not in at and at <= on_route:
                    marked.update(stop for stop in stops if stop in at)
    return {"route_marks": len(marked), "route_stops": len(stops)}


def magnet_measures(pieces: Sequence[frozenset], result) -> dict:
    """Where magnets could go. Two magnets in neighbouring sticks face each
    other whenever those sticks sit the same way relative to each other.

    `click_pairs`: pairs of sticks that touch at home and sit that way only at
    home: an attracting pair there clicks when the toy closes and nowhere else.
    `far_pairs`: pairs of sticks with a way of touching that happens only in
    the half of the map farthest from home: a repelling pair there makes the
    far end springy and pushes the toy back.
    """
    from .geometry import FACE_DIRS
    n = len(pieces)
    distance = result.distances(0, moves=True)
    half = (max(distance) + 1) // 2
    click = far = 0
    for i in range(n):
        for j in range(i + 1, n):
            touch = {(a[0] + d[0] - b[0], a[1] + d[1] - b[1], a[2] + d[2] - b[2])
                     for a in pieces[i] for b in pieces[j] for d in FACE_DIRS}
            nearest: dict = {}
            for a, state in enumerate(result.positions):
                rel = (state[j][0] - state[i][0], state[j][1] - state[i][1], state[j][2] - state[i][2])
                if rel in touch and distance[a] < nearest.get(rel, 1 << 30):
                    nearest[rel] = distance[a]
            if (0, 0, 0) in touch and sum(1 for state in result.positions if state[i] == state[j]) == 1:
                click += 1
            if half >= 2 and any(d >= half for d in nearest.values()):
                far += 1
    return {"click_pairs": click, "far_pairs": far}


def door_measures(layout: Layout, pieces: Sequence[frozenset], result, budget: int, fit: bool = False) -> dict:
    """Try each stick as a round key and report the best.

    The key may spin about its own centre line wherever the other pieces
    leave room; the rest stay square. `result` is the design explored by
    sliding alone (world A).

    Without `fit` the key is rounded along its whole length. With `fit` it is
    rounded only on the slices its deepest door needs; doors that would need
    more are gone. A key whose two end slices stay square scores higher (it
    does not look like a peg), but one with a rounded end is still measured.
    """
    from . import portal
    from .twist import TwistEvaluator, is_twist, round_profile

    world = [tuple(o + (0,) for o in s) for s in result.positions]
    in_a = set(world)
    arrangements = set(result.positions)
    distance = result.distances(0, moves=True)
    best: Optional[dict] = None
    possible = 0
    for p, axis in enumerate(layout.axes):
        if axis is None:
            continue
        profile = round_profile(pieces[p], axis)
        ev = TwistEvaluator(pieces, axes=layout.axes,
                            profiles=[profile if i == p else None for i in range(len(pieces))])
        if not ev.pivots(p):
            continue
        length = max(c[axis] for c in pieces[p]) - min(c[axis] for c in pieces[p]) + 1
        variants = [list(range(length))]
        if fit:
            # The deepest place the fully round key could turn, and of those
            # the turn that asks for the fewest slices. Looked for twice: with
            # the key's end slices left square, and with no such limit. Both
            # are tried; square ends score higher, but a much better door
            # that needs a rounded end is kept.
            square = anywhere = None
            for a, s in enumerate(world):
                for turn in (1, -1):
                    if ev.can_turn(s, p, 0, turn):
                        need = ev.turn_needs(s, p, 0, turn)
                        rank = (distance[a], -len(need))
                        if anywhere is None or rank > anywhere[0]:
                            anywhere = (rank, sorted(need))
                        if 0 not in need and length - 1 not in need and (square is None or rank > square[0]):
                            square = (rank, sorted(need))
            variants = []
            for found in (square, anywhere):
                if found is not None and found[1] not in variants:
                    variants.append(found[1])
        counted = False
        for rounded in variants:
            if fit:
                profile = round_profile(pieces[p], axis, slices=rounded)
                ev = TwistEvaluator(pieces, axes=layout.axes,
                                    profiles=[profile if i == p else None for i in range(len(pieces))])
            doors = [a for a, s in enumerate(world) if ev.can_turn(s, p, 0, 1) or ev.can_turn(s, p, 0, -1)]
            if not doors:
                continue
            full = ev.explore(budget * 2)
            if full.status not in (CAPTIVE, ESCAPES):
                continue
            counted = True
            m = {"door_key": layout.labels[p], "door_count": len(doors),
                 "door_depth": min(distance[a] for a in doors), "door_at_home": 0 in doors,
                 "world_b": 0, "new_arrangements": 0, "locks": 0, "opens_in": None}
            if fit:
                m.update(key_slices=rounded, rounded_slices=len(rounded), key_length=length,
                         square_ends=not rounded or (rounded[0] > 0 and rounded[-1] < length - 1))
            if full.status == ESCAPES:
                found = portal.search_moves(ev, budget=budget * 2)
                m.update(door_outcome=OPENS, opens_in=found.escape[0] if found.escape else None)
                bonus = 8.0
            else:
                turned = [a for a, s in enumerate(full.positions) if s not in in_a]
                m["world_b"] = len(turned)
                m["new_arrangements"] = len({tuple(o[:3] for o in full.positions[a]) for a in turned} - arrangements)
                m["locks"] = sum(1 for a in turned if all(is_twist(label) for (label, _s) in full.transitions[a]))
                if m["new_arrangements"]:
                    m["door_outcome"], bonus = SECOND, 2.0 + 2.0 * math.log2(1 + m["new_arrangements"])
                elif m["locks"]:
                    m["door_outcome"], bonus = LOCK, 3.0
                else:
                    m["door_outcome"], bonus = TURNS, 0.0
            if fit:
                m.update(hand_measures(full, layout.labels, layout.axes, len(world)))
                m.update(route_marks(pieces, full, p, layout.labels, m["hand_route"], m.pop("hand_stops")))
                m.update(route_refrain(m["hand_route"]))
                if full.status == CAPTIVE:
                    m.update(world_measures(full))
            # a hidden door is worth more than one at home, a deep one more than a
            # shallow one, and one door more than many
            m["door_score"] = round(bonus + (0.0 if m["door_at_home"] else 6.0) + 2.0 * min(m["door_depth"], 12)
                                    - 1.5 * min(m["door_count"] - 1, 8), 2)
            if fit:
                # the less of the key is round the better, and square ends are worth a lot
                m["door_score"] = round(m["door_score"] + (5.0 if m["square_ends"] else 0.0)
                                        - 4.0 * len(rounded) / length, 2)
                # what the hands do: a door reached one stick at a time is worth a lot,
                # needing several sticks carried at once costs, and a route with a
                # rhythm that uses all three directions is liked
                carry = m["door_carry"]
                m["door_score"] = round(m["door_score"] + (6.0 if carry == 1 else 2.0 if carry == 2 else -2.0 * (carry - 2))
                                        + 3.0 * m["solo_reach"] + 2.0 * m["route_rhythm"]
                                        + 1.0 * min(m["hand_door"], 12)      # a longer way in is more to do
                                        + (1.0 if m["route_axes"] == 3 else 0.0), 2)
                # a third and a fourth world that hold something new, and a refrain in the route
                m["door_score"] = round(m["door_score"] + 5.0 * min(max(m.get("worlds", 1) - 2, 0), 2)
                                        + 1.0 * min(m["route_refrain"], 4), 2)
            # between keys, one whose round part is hidden when closed is preferred, by
            # the same amount the design's score gives it (the score itself adds it later)
            rank = m["door_score"]
            if fit:
                m["round_showing"] = round_showing(pieces, p, axis, rounded)
                rank += 4.0 - 0.3 * min(m["round_showing"], 20)
            if best is None or rank > best_rank:
                best, best_rank = m, rank
        possible += counted
    if best is None:
        return {"door_outcome": NO_KEY, "door_count": 0, "door_depth": 0, "door_at_home": False,
                "door_score": 0.0, "keys_possible": 0}
    best["keys_possible"] = possible
    # how many things a person must try to find the door without the map:
    # every position, every stick, both ways
    best["blind_find"] = result.n_positions * 2 * sum(1 for a in layout.axes if a is not None)
    return best


def more_keys(layout: Layout, pieces: Sequence[frozenset], key: int, slices, budget: int, most: int = 4) -> dict:
    """Further hidden keys for a toy whose first key does not open it. One
    stick at a time, up to `most` keys in all, another stick is rounded only
    where a turn of it needs, with square ends and nothing round showing at
    home. A key is kept only if it does something no smaller set does: the toy
    opens and stays shut with any one key left square, or it stays shut and
    gains a world that holds something new.

    `keys` counts the keys, `extra_keys` lists the added ones as [label,
    slices], `keys_outcome` is "opens" or "worlds", and `keys_in_turn` says
    every added key first turns only after an earlier key has turned. With
    more than one key `worlds` and `world_new` describe the toy with all of
    them."""
    from .twist import TwistEvaluator, round_profile
    sticks = [i for i, a in enumerate(layout.axes) if a is not None]

    def build(keys, extra=None):
        profiles = {k: round_profile(pieces[k], layout.axes[k], slices=list(sl)) for k, sl in keys}
        if extra is not None:
            profiles[extra] = round_profile(pieces[extra], layout.axes[extra])
        return TwistEvaluator(pieces, axes=layout.axes, profiles=[profiles.get(i) for i in range(len(pieces))])

    keys = ((key, tuple(slices)),)
    full = build(keys).explore(budget * 8)
    out = {"keys": 1, "extra_keys": [], "keys_outcome": None, "keys_in_turn": False}
    if full.status != CAPTIVE:
        return out
    worlds, in_turn = world_measures(full), True
    while len(keys) < most:
        best = None
        for q in sticks:
            if any(q == k for k, _ in keys):
                continue
            axis = layout.axes[q]
            length = max(c[axis] for c in pieces[q]) - min(c[axis] for c in pieces[q]) + 1
            ev = build(keys, extra=q)
            if not ev.pivots(q):
                continue
            needs: dict[tuple, list] = {}        # slices needed -> [places it turns, turns with every key at rest]
            for s in full.positions:
                rest = all(s[k][3] % 4 == 0 for k, _ in keys)
                for turn in (1, -1):
                    if ev.can_turn(s, q, 0, turn):
                        need = tuple(sorted(ev.turn_needs(s, q, 0, turn)))
                        if need and need[0] > 0 and need[-1] < length - 1:
                            entry = needs.setdefault(need, [0, False])
                            entry[0] += 1
                            entry[1] = entry[1] or rest
            for need, (_places, at_rest) in sorted(needs.items(), key=lambda t: (len(t[0]), -t[1][0]))[:2]:
                if round_showing(pieces, q, axis, list(need)):
                    continue
                tried = keys + ((q, need),)
                got = build(tried).explore(budget * 8)
                if got.status == ESCAPES:
                    if not all(build(tuple(k for k in tried if k != d)).explore(budget * 8).status == CAPTIVE
                               for d in tried):
                        continue
                    rank, w = (2, not at_rest, 0, 0), None
                elif got.status == CAPTIVE:
                    w = world_measures(got)
                    if w["worlds"] <= worlds["worlds"]:
                        continue
                    rank = (1, not at_rest, w["worlds"], len(got.positions))
                else:
                    continue
                if best is None or rank > best[0]:
                    best = (rank, tried, got, w, at_rest)
        if best is None:
            break
        _rank, keys, full, w, at_rest = best
        in_turn = in_turn and not at_rest
        out.update(keys=len(keys), extra_keys=[[layout.labels[k], list(sl)] for k, sl in keys[1:]],
                   keys_outcome=OPENS if w is None else "worlds", keys_in_turn=in_turn)
        if w is None:
            break
        worlds = w
        out.update(w)
    return out


def kit_measures(layout: Layout, pieces: Sequence[frozenset], key: Optional[int], slices, kit: dict) -> dict:
    """How much of a design can be built from sticks already owned. `kit` is
    {"sticks": {spelling: how many owned}, "keys": {spelling: how many owned}},
    with spellings as identity.stick_spelling writes them. A key is a part of
    its own: a rounded stick does not stand in for a square one, nor the
    other way round."""
    from collections import Counter
    from . import identity
    need_sticks, need_keys = Counter(), Counter()
    for i, axis in enumerate(layout.axes):
        if axis is None:
            continue
        if i == key:
            need_keys[identity.stick_spelling(pieces[i], identity.round_cells(pieces[i], axis, slices))] += 1
        else:
            need_sticks[identity.stick_spelling(pieces[i])] += 1
    owned = (sum(min(n, kit.get("sticks", {}).get(s, 0)) for s, n in need_sticks.items())
             + sum(min(n, kit.get("keys", {}).get(s, 0)) for s, n in need_keys.items()))
    return {"kit_sticks": owned, "kit_missing": sum(need_sticks.values()) + sum(need_keys.values()) - owned}


def route_shape(hand_route) -> str:
    """A hand route with the names taken off: each push as the how-manyth
    stick and the how-manyth direction to appear, so a route and its turned
    or mirrored copy read the same. "0a 1a 2b 3b 3c 4c" is four sticks pushed
    in pairs, then the last of them and a fifth pushed a third way."""
    sticks, ways, out = {}, {}, []
    for label, axis, sign in hand_route:
        out.append("%d%s" % (sticks.setdefault(label, len(sticks)),
                             chr(ord("a") + ways.setdefault((axis, sign), len(ways)))))
    return " ".join(out)


def evaluate(layout: Layout, genome: Genome, budget: int, doors=False, kit: Optional[dict] = None) -> Optional[dict]:
    """Measure one design. Returns None unless it is captive within the budget.
    With a `kit` of sticks already owned, also counts how many of the design's
    sticks it supplies, and scores a design higher the fewer new ones it needs."""
    pieces = layout.build(genome)
    result = Evaluator(pieces).explore(budget)
    if result.status != CAPTIVE:
        return None
    s = result.summary()
    kind = mechanism.movement_type(result)
    loops = mechanism.circuits(result) if result.n_positions <= 1500 else 0
    # a loop of whole moves implies a loop of cell steps, so only look when there is one
    true_loops = mechanism.move_circuits(result) if 0 < loops and result.n_positions <= 400 else 0
    record = dict(s)
    record.update(
        kind=kind,
        circuits=loops,
        move_circuits=true_loops,
        cycle_rank=mechanism.cycle_rank(result),
        independence=round(mechanism.independence(result), 3),
        empties=layout.empties(genome),
    )
    if doors:
        record.update(door_measures(layout, pieces, result, budget, fit=doors in (FIT, FIT_KEYS)))
        record["grade"] = strength.design_strength(pieces, layout.axes)["grade"]
        if doors in (FIT, FIT_KEYS):
            key = layout.labels.index(record["door_key"]) if record.get("key_slices") else None
            record.update(shape_measures(layout, pieces, key))
            record.update(magnet_measures(pieces, result))
            if key is not None:
                record["round_showing"] = round_showing(pieces, key, layout.axes[key], record["key_slices"])
                # more keys are looked for only where the first is square-ended and hidden
                if (doors == FIT_KEYS and record["door_outcome"] != OPENS and record["square_ends"]
                        and record["round_showing"] == 0):
                    extra = more_keys(layout, pieces, key, record["key_slices"], budget)
                    if extra["keys"] > 1:
                        # the bonus for worlds was given for the first key alone; top it up
                        record["door_score"] = round(record["door_score"] + 5.0 * (
                            min(max(extra["worlds"] - 2, 0), 2) - min(max(record.get("worlds", 1) - 2, 0), 2))
                            if "worlds" in extra else record["door_score"], 2)
                    record.update(extra)
            if kit:
                record.update(kit_measures(layout, pieces, key, record.get("key_slices") or (), kit))
                if kit.get("toys") and record.get("hand_route"):
                    # does it play differently from every toy the kit already builds
                    mine = (route_shape(record["hand_route"]), record["door_outcome"])
                    record["kit_new_play"] = all(mine != (t["route"], t["outcome"]) for t in kit["toys"])
    record["score"] = round(score(record), 2)
    return record


def score(m: dict) -> float:
    """Placeholder quality: long routes, long strokes and many sticks taking
    part are good; rattle is bad; a true circuit (a loop of whole moves) is
    worth a lot."""
    return (m["longest_route_moves"] + 2 * m["longest_slide"] + m["pieces_moving"]
            - 2 * m["freedom"] + 10 * min(m["move_circuits"], 2) + m.get("door_score", 0.0)
            - 0.25 * min(m.get("same_shape_touching", 0), 12)
            + 2.0 * math.log2(m.get("symmetries", 1)) + 0.75 * m.get("sticks_matched", 0)
            # two thirds of the sticks matching is where a design starts to look symmetric
            + (3.0 if 3 * m.get("sticks_matched", 0) >= 2 * m.get("sticks", 1) and m.get("sticks_matched", 0) else 0.0)
            # more colours are liked, up to the six that can be printed
            + 0.5 * min(m.get("shapes", 0), 6) - 1.0 * max(m.get("shapes", 0) - 6, 0)
            # a closed toy that shows no round part is worth a lot
            + (4.0 - 0.3 * min(m["round_showing"], 20) if "round_showing" in m else 0.0)
            # somewhere for a magnet to click at home and nowhere else
            + (1.5 if m.get("click_pairs") else 0.0)
            # every stick that is already owned is one fewer to print
            + 1.5 * m.get("kit_sticks", 0)
            # and it is worth more if it is not a toy already owned over again
            + (4.0 if m.get("kit_new_play") else 0.0)
            # each further hidden key that is needed, more so if they must be turned in order
            + 6.0 * (m.get("keys", 1) - 1) + (3.0 if m.get("keys_in_turn") else 0.0))


def door_band(count: int) -> int:
    """No door, one, a few (2 to 4), many."""
    return 0 if count == 0 else 1 if count == 1 else 2 if count <= 4 else 3


def niche(m: dict) -> tuple:
    base = (m["kind"], size_band(m["positions"]), m["pieces_moving"], min(m["move_circuits"], 2))
    if "door_outcome" not in m:
        return base
    # with doors: what the key does, how many doors, how deep, and how strong the
    # sticks are, so the best strong design is kept beside the best weak one
    key = (m["kind"], size_band(m["positions"]), m["door_outcome"], door_band(m["door_count"]),
           min(m["door_depth"], 14) // 3, m["door_at_home"], m.get("grade", ""))
    if "shapes" in m:
        # with a fitted key: square ends or not, and how many colours it would take
        key += (m.get("square_ends", False), min(m["shapes"], 7))
        if "sticks_matched" in m:
            # how near to symmetric: thirds of the sticks landing on a stick
            key += (3 * m["sticks_matched"] // max(m["sticks"], 1),)
        if "round_showing" in m:
            key += (m["round_showing"] == 0,)          # nothing round shows when closed
        if "door_carry" in m:
            key += (min(m["door_carry"], 3),)          # one stick at a time, pairs, or more
        if "route_refrain" in m:
            # how many worlds hold something new, and whether the route has a refrain
            key += (min(m.get("worlds", 1), 4), m["route_refrain"] > 0)
        if "keys" in m:
            key += (m["keys"], m["keys_outcome"], m["keys_in_turn"])    # how many keys and what they do
        if "kit_missing" in m:
            key += (min(m["kit_missing"], 4),)         # how many new sticks it would take
            if "kit_new_play" in m:
                key += (m["kit_new_play"],)            # a new route or outcome, or an owned toy again
    return key


def run_island(layout: Layout, seed: int, seconds: float, budget: int, empty_share: float,
               elites: Sequence[tuple[Genome, dict]], doors=False, kit: Optional[dict] = None) -> dict:
    """Search for a fixed time from the given elites. Returns the archive and counts."""
    rng = random.Random(seed)
    archive: dict[tuple, tuple[Genome, dict]] = {niche(m): (tuple(g), m) for g, m in elites}
    tried = captive = improved = 0
    deadline = time.time() + seconds
    while time.time() < deadline:
        if archive and rng.random() < 0.97:
            parent, _m = rng.choice(list(archive.values()))
            if doors in (FIT, FIT_KEYS) and rng.random() < 0.3:
                # sometimes make two sticks alike (anywhere, or where a symmetry of
                # the toy puts the copy), then usually change a cell as well
                genome = (mirror_stick if rng.random() < 0.5 else copy_shape)(layout, parent, rng)
                if genome is not None and rng.random() < 0.5:
                    genome = mutate(layout, genome, rng) or genome
            else:
                genome = mutate(layout, parent, rng)
        else:
            genome = random_genome(layout, rng, empty_share)
        if genome is None:
            continue
        tried += 1
        m = evaluate(layout, genome, budget, doors, kit)
        if m is None:
            continue
        captive += 1
        key = niche(m)
        held = archive.get(key)
        # ties are replaced so that niches with flat scores keep drifting
        if held is None or m["score"] >= held[1]["score"]:
            improved += held is None or m["score"] > held[1]["score"]
            archive[key] = (genome, m)
    return {"archive": list(archive.values()), "tried": tried, "captive": captive, "improved": improved}


def merge(into: dict, elites: Sequence[tuple[Genome, dict]]) -> int:
    """Fold island results into the main archive. Returns how many niches improved."""
    better = 0
    for genome, m in elites:
        key = niche(m)
        held = into.get(key)
        if held is None or m["score"] > held[1]["score"]:
            into[key] = (tuple(genome), m)
            better += 1
    return better

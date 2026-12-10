"""How strongly a stick holds together, measured on the grid.

Nothing here is calibrated: no stick has been printed and broken yet. The
measures are recorded so that real thresholds can be fitted to them later; the
grades are placeholders.

A stick is cut into *slices* across its length. A *joint* is where two
neighbouring slices meet, and its size is the area they share, in cube faces.
The *link profile* is the list of joints from one end to the other; the *neck*
(`layouts.neck`) is the smallest of them.

For a key, rounding cuts into the joints, so each joint is measured twice:
before, on the square stick, and after, on what the rounding leaves. The *turn
joint* is the thinnest joint between an end of the key (where a hand grips it)
and the rounded slices (where the turn is resisted): the twist passes through
it.

Assumed print direction: layers running along the stick. A neck printed that
way is far stronger than one with layers across it.
"""
from __future__ import annotations

from typing import Iterable, Optional, Sequence

from .geometry import FACE_DIRS, Cell

STRONG = "strong"
WEAK = "weak"
FRAGILE = "fragile"
GRADES = (STRONG, WEAK, FRAGILE)            # weakest last

PRINT_DIRECTION = "layers along the stick"

#: The key rule, placeholders until sticks have been printed and twisted.
KEY_MIN_BEFORE = 2.0          # faces, before rounding, of every joint that touches a rounded slice
KEY_MIN_TURN_JOINT = 1.5      # faces, after rounding, of the turn joint
KEY_SINGLE_FACE = 0.75        # a one-face joint rounded to a quarter circle keeps about 0.78


def slices(cells: Iterable[Cell], axis: int) -> list[set]:
    """The stick's cross-sections, low end first, each as a set of (first, second) cross coordinates."""
    cells = list(cells)
    lo = min(c[axis] for c in cells)
    out = [set() for _ in range(max(c[axis] for c in cells) - lo + 1)]
    for c in cells:
        out[c[axis] - lo].add(c[:axis] + c[axis + 1:])
    return out


def link_profile(cells: Iterable[Cell], axis: int) -> list[int]:
    """Cube faces joining each pair of neighbouring slices, low end first."""
    s = slices(cells, axis)
    return [len(s[k] & s[k + 1]) for k in range(len(s) - 1)]


def thin_run(cells: Iterable[Cell], axis: int) -> int:
    """The longest stretch of slices in a row that are a single cube."""
    best = run = 0
    for s in slices(cells, axis):
        run = run + 1 if len(s) == 1 else 0
        best = max(best, run)
    return best


def tabs(cells: Iterable[Cell]) -> int:
    """Cubes held to the rest of the stick by a single face: they can shear off."""
    cells = set(cells)
    if len(cells) < 2:
        return 0
    return sum(1 for (x, y, z) in cells
               if sum((x + dx, y + dy, z + dz) in cells for dx, dy, dz in FACE_DIRS) == 1)


def neck_offset(cells: Iterable[Cell], axis: int) -> float:
    """How far the thinnest joint sits from the stick's centre line, in cells.
    A thin section at the corner of the cross-section twists and bends more
    easily than the same area through the middle."""
    cells = list(cells)
    s = slices(cells, axis)
    if len(s) < 2:
        return 0.0
    others = [k for k in range(3) if k != axis]
    mid = [(min(c[k] for c in cells) + max(c[k] for c in cells) + 1) / 2 for k in others]
    joints = [s[k] & s[k + 1] for k in range(len(s) - 1)]
    thinnest = min(joints, key=len)
    if not thinnest:
        return 0.0
    cx = sum(u + 0.5 for u, _v in thinnest) / len(thinnest) - mid[0]
    cy = sum(v + 0.5 for _u, v in thinnest) / len(thinnest) - mid[1]
    return round((cx * cx + cy * cy) ** 0.5, 3)


def grade(cells: Iterable[Cell], axis: int) -> str:
    """strong: every joint two faces or more and no tab. weak: a single-face
    joint or a tab. fragile: a one-cube section two or more slices long."""
    cells = list(cells)
    if thin_run(cells, axis) >= 2:
        return FRAGILE
    profile = link_profile(cells, axis)
    if (profile and min(profile) <= 1) or tabs(cells):
        return WEAK
    return STRONG


def stick_strength(cells: Iterable[Cell], axis: int) -> dict:
    """Every measure for one stick."""
    cells = list(cells)
    profile = link_profile(cells, axis)
    return {
        "links": profile,
        "neck": min(profile, default=len(cells)),
        "single_face_joints": sum(1 for v in profile if v == 1),
        "thin_run": thin_run(cells, axis),
        "tabs": tabs(cells),
        "neck_offset": neck_offset(cells, axis),
        "grade": grade(cells, axis),
    }


def design_strength(pieces: Sequence[Iterable[Cell]], axes: Sequence[Optional[int]],
                    labels: Optional[Sequence[str]] = None) -> dict:
    """Strength of every stick of a design (pieces with no axis, such as a
    frame, are left out), and the design's grade: that of its weakest stick."""
    sticks = {}
    for i, (piece, axis) in enumerate(zip(pieces, axes)):
        if axis is not None:
            sticks[labels[i] if labels else str(i)] = stick_strength(piece, axis)
    grades = [s["grade"] for s in sticks.values()]
    return {
        "sticks": sticks,
        "grade": max(grades, key=GRADES.index) if grades else STRONG,
        "strong_sticks": grades.count(STRONG),
        "neck": min((s["neck"] for s in sticks.values()), default=0),
        "print_direction": PRINT_DIRECTION,
    }


# --- the key --------------------------------------------------------------------

def key_joints(cells: Iterable[Cell], axis: int, cut: Iterable[tuple], n: int) -> list[tuple[int, float]]:
    """(before, after) for each joint of a rounded key, in cube faces.

    `cut` is what the rounding removes: samples (slice, a, b) on a grid of
    n x n per cell, counted from the low corner of the stick's slot. After
    rounding, a joint is the area its two slices still share.
    """
    cells = list(cells)
    others = [k for k in range(3) if k != axis]
    low = [min(c[k] for c in cells) for k in others]
    gone: dict[int, set] = {}
    for sl, a, b in cut:
        gone.setdefault(sl, set()).add((a, b))
    left = []
    for k, s in enumerate(slices(cells, axis)):
        kept = set()
        for u, v in s:
            i, j = u - low[0], v - low[1]
            kept.update((a, b) for a in range(i * n, (i + 1) * n) for b in range(j * n, (j + 1) * n))
        left.append(kept - gone.get(k, set()))
    before = link_profile(cells, axis)
    return [(before[k], round(len(left[k] & left[k + 1]) / (n * n), 2)) for k in range(len(left) - 1)]


def exposed_ends(pieces: Sequence[frozenset], key: int, axis: int) -> tuple[bool, bool]:
    """Can a hand get hold of the key's (low, high) end, with every piece
    where it is given? An end counts as exposed when nothing lies beyond it
    and two opposite sides of its end slice are bare, so it can be pinched."""
    stick = pieces[key]
    occupied = set().union(*(p for i, p in enumerate(pieces) if i != key))
    others = [k for k in range(3) if k != axis]
    lo, hi = min(c[axis] for c in stick), max(c[axis] for c in stick)
    span = [(min(c[k] for c in stick), max(c[k] for c in stick)) for k in others]

    def cell(along: int, u: int, v: int) -> Cell:
        out = [0, 0, 0]
        out[axis], out[others[0]], out[others[1]] = along, u, v
        return tuple(out)

    def bare(along: int, step: int) -> bool:
        beyond = all(cell(along + step, u, v) not in occupied
                     for u in range(span[0][0], span[0][1] + 1) for v in range(span[1][0], span[1][1] + 1))
        first = all(cell(along, u, v) not in occupied
                    for u in (span[0][0] - 1, span[0][1] + 1) for v in range(span[1][0], span[1][1] + 1))
        second = all(cell(along, u, v) not in occupied
                     for v in (span[1][0] - 1, span[1][1] + 1) for u in range(span[0][0], span[0][1] + 1))
        return beyond and (first or second)

    return bare(lo, -1), bare(hi, 1)


def key_report(cells: Iterable[Cell], axis: int, cut: Iterable[tuple], n: int,
               ends: tuple[bool, bool] = (True, True),
               min_before: float = KEY_MIN_BEFORE, min_turn_joint: float = KEY_MIN_TURN_JOINT) -> dict:
    """The strength of a key: its joints before and after rounding, the turn
    joint, and whether it meets the key rule.

    `ends` says which ends (low, high) a hand can grip in the door position.
    From a gripped end the twist travels along the stick to the farthest
    rounded slice; the thinnest joint on the way is that end's turn joint.
    A hand may take either end, so the key's turn joint is the weaker of the
    two. With no end exposed both are still worked out, and `grip` says so.
    """
    cells, cut = list(cells), list(cut)
    section = 1
    for k in range(3):
        if k != axis:
            section *= max(c[k] for c in cells) - min(c[k] for c in cells) + 1
    joints = key_joints(cells, axis, cut, n)
    rounded = sorted({t[0] for t in cut})
    after = [a for _b, a in joints]
    by_end = {}
    if rounded and joints:
        low_path = list(range(0, rounded[-1]))                    # joints from the low end to the last rounded slice
        high_path = list(range(rounded[0], len(joints)))          # and from the high end to the first
        for name, path, usable in (("low", low_path, ends[0]), ("high", high_path, ends[1])):
            if path and (usable or not any(ends)):
                j = min(path, key=lambda k: after[k])
                by_end[name] = {"joint": j, "before": joints[j][0], "after": after[j]}
    worst = min(by_end.values(), key=lambda e: e["after"]) if by_end else None
    touching = [k for k in range(len(joints)) if k in rounded or k + 1 in rounded]
    thin_before = [k for k in touching if joints[k][0] < min_before]
    turn_after = worst["after"] if worst else (min(after) if after else 0.0)
    passes = not thin_before and turn_after >= min_turn_joint
    if turn_after >= min_turn_joint:
        tier = "ideal"
    elif turn_after >= KEY_SINGLE_FACE:
        tier = "single face"
    else:
        tier = "thin"
    return {
        "joints_before": [b for b, _a in joints],
        "joints_after": after,
        "rounded_slices": rounded,
        "grip": [name for name, ok in zip(("low", "high"), ends) if ok] or "none",
        "turn_joint": worst["joint"] if worst else None,
        "turn_joint_before": worst["before"] if worst else None,
        "turn_joint_after": turn_after,
        "turn_joint_best_end": max((e["after"] for e in by_end.values()), default=turn_after),
        "turn_joint_by_end": by_end,
        "turn_joint_is_thinnest": bool(after) and turn_after <= min(after),
        "joints_below_rule": thin_before,
        "passes_key_rule": passes,
        "tier": tier,
        "weakest_after": min(after, default=0.0),
        "weakest_share_of_section": round(min(after, default=0.0) / section, 3),
        "print_direction": PRINT_DIRECTION,
    }

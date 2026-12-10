"""The flat geometry of a quarter turn: swept cells per sample, pivots and shifts."""
import math

import pytest

from thicket.turns import (AXLE, CENTRE, SAMPLES, beyond_circle, cell_sweeps, centre_beyond_circle,
                           home_sample, pivots, quarter, sample_sweep, turn_shift, turning_radius)
from thicket.twist import swept_squares

N = SAMPLES


def brute_sweep(a, b, pivot, turn, n=N, angles=3000):
    """Cells a sample passes through, by turning points just inside its corners in small steps."""
    px, py = pivot
    inset = 1e-3
    points = [(a + u, b + v) for u in (inset, 1 - inset) for v in (inset, 1 - inset)] + [(a + 0.5, b + 0.5)]
    cells = set()
    for k in range(angles + 1):
        t = turn * (math.pi / 2) * k / angles
        c, s = math.cos(t), math.sin(t)
        for x, y in points:
            dx, dy = x - px, y - py
            cells.add((math.floor((px + dx * c - dy * s) / n), math.floor((py + dx * s + dy * c) / n)))
    return cells


def test_pivots_of_a_2x2_slot_are_the_centre_and_four_axles():
    found = pivots(2)
    assert found[0] == (CENTRE, (N, N))
    assert [kind for kind, _p in found[1:]] == [AXLE] * 4
    assert {p for _k, p in found[1:]} == {(N // 2, N // 2), (3 * N // 2, N // 2),
                                         (N // 2, 3 * N // 2), (3 * N // 2, 3 * N // 2)}


@pytest.mark.parametrize("pivot_index", range(5))
@pytest.mark.parametrize("turn", (1, -1))
def test_swept_cells_agree_with_turning_the_sample_in_small_steps(pivot_index, turn):
    _kind, pivot = pivots(2)[pivot_index]
    for a in range(0, 2 * N, 5):
        for b in range(1, 2 * N, 5):
            assert sample_sweep(a, b, pivot, turn) == brute_sweep(a, b, pivot, turn), (a, b)


def test_brute_force_agrees_at_a_finer_sampling_too():
    n = 20
    _kind, pivot = pivots(2, n)[2]
    for a in range(0, 2 * n, 7):
        for b in range(0, 2 * n, 7):
            assert sample_sweep(a, b, pivot, 1, n) == brute_sweep(a, b, pivot, 1, n), (a, b)


@pytest.mark.parametrize("width", (2, 4))
def test_a_whole_cell_about_the_centre_sweeps_what_the_cell_table_says(width):
    # the samples of a cell together sweep exactly what twist.py's cell-level table gives
    _kind, centre = pivots(width)[0]
    half = width // 2
    for i in range(width):
        for j in range(width):
            for turn in (1, -1):
                swept = {(k - half, l - half) for k, l in cell_sweeps(i, j, centre, turn)}
                assert swept == swept_squares(i - half, j - half, turn)


def test_a_cell_about_its_own_centre_pokes_into_the_four_cells_beside_it():
    axle = (N // 2, N // 2)
    table = cell_sweeps(0, 0, axle, 1)
    assert set(table) == {(0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)}
    assert len(table[(0, 0)]) == N * N
    radius = turning_radius(AXLE, 2)
    leaving = set().union(*(table[c] for c in table if c != (0, 0)))
    # only the corners leave the cell: nothing inside the turning circle does
    assert leaving and all(beyond_circle(a, b, axle, radius) for a, b in leaving)
    inside = [(a, b) for a in range(N) for b in range(N) if not beyond_circle(a, b, axle, radius)]
    assert inside and all(sample_sweep(a, b, axle, 1) == {(0, 0)} for a, b in inside)


def test_inside_the_turning_circle_a_centre_turn_stays_in_the_slot():
    _kind, centre = pivots(2)[0]
    radius = turning_radius(CENTRE, 2)
    slot = {(0, 0), (1, 0), (0, 1), (1, 1)}
    for a in range(2 * N):
        for b in range(2 * N):
            if not beyond_circle(a, b, centre, radius):
                assert sample_sweep(a, b, centre, 1) <= slot


def test_rounding_to_the_circle_keeps_about_pi_over_four():
    _kind, centre = pivots(2)[0]
    radius = turning_radius(CENTRE, 2)
    kept = sum(1 for a in range(2 * N) for b in range(2 * N)
               if not centre_beyond_circle(a, b, centre, radius))
    assert abs(kept / (2 * N) ** 2 - math.pi / 4) < 0.01


def test_an_axle_turn_lands_the_stick_one_cell_over():
    lower_left = (N // 2, N // 2)
    assert turn_shift((N, N), 2, 1) == (0, 0) == turn_shift((N, N), 2, -1)
    assert turn_shift(lower_left, 2, 1) == (-1, 0)
    assert turn_shift(lower_left, 2, -1) == (0, -1)
    # and the axle cell itself ends where it began
    for kind, pivot in pivots(2)[1:]:
        i, j = pivot[0] // N, pivot[1] // N
        for turn in (1, -1):
            k, l = quarter(i, j, 2, turn)
            sx, sy = turn_shift(pivot, 2, turn)
            assert (k + sx, l + sy) == (i, j)


def test_a_turn_back_sweeps_the_same_cells():
    for _kind, pivot in pivots(2):
        sx, sy = turn_shift(pivot, 2, 1)
        for a in range(0, 2 * N, 3):
            for b in range(0, 2 * N, 3):
                k, l = quarter(a, b, 2 * N, 1)
                landed = (k + sx * N, l + sy * N)
                assert sample_sweep(a, b, pivot, 1) == sample_sweep(*landed, pivot, -1)


def test_a_sample_keeps_its_name_as_the_stick_turns():
    a, b = 3, 17
    k, l = a, b
    for turned in range(1, 5):
        k, l = quarter(k, l, 2 * N, 1)
        assert home_sample(k, l, 2, turned) == (a, b)

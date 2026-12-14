"""Independent variational construction, analytic and manufactured checks. Tiny dense matrices only here."""

import math
import numpy as np
import pytest
import mac
from morph import Invalid


def step():
    a = np.zeros((5, 4, 4), bool)
    a[:2, 1:3, 1:3] = True
    a[2:, :, 1:] = True
    return a


def dense(a):
    # Accumulate outward incidences cell by cell, then energy from undirected edges.
    cells = list(map(tuple, np.argwhere(a)))
    shape = a.shape
    dirs = np.eye(3, dtype=int)
    keys = {}
    for i, c in enumerate(cells):
        for k, e in enumerate(dirs):
            for s in [-1, 1]:
                ix = tuple(c + e) if s == 1 else c
                keys.setdefault((k, ix), []).append((i, s))
    faces = sorted(
        t
        for t, v in keys.items()
        if len(v) == 2 or (t[0] == 0 and t[1][0] in [0, shape[0]])
    )
    m = len(faces)
    A = np.zeros((m, m))
    B = np.zeros((len(cells), m))
    f = np.zeros(m + len(cells))
    for i, (k, c) in enumerate(faces):
        for row, s in keys[k, c]:
            B[row, i] = s
        end = k == 0 and c[0] in [0, shape[0]]
        if end:
            f[i] = 0.5
        for j, e in enumerate(dirs):
            for side in (-1, 1):
                t = tuple(c + side * e)
                area = 0.5 if end and j != k else 1
                if (k, t) in faces:
                    if side > 0:
                        b = faces.index((k, t))
                        A[i, i] += area
                        A[b, b] += area
                        A[i, b] -= area
                        A[b, i] -= area
                elif j != 0 or 0 <= t[0] < shape[0] + int(k == 0):
                    A[i, i] += area / (1 if k == j else 0.5)
    H = np.block([[A, -B.T], [-B, np.zeros((len(cells), len(cells)))]])
    assert np.linalg.eigvalsh(A)[0] > 0 and np.linalg.matrix_rank(B) == len(cells)
    print(
        "dense",
        shape,
        "min A eigenvalue",
        np.linalg.eigvalsh(A)[0],
        "B rank",
        len(cells),
        "condition",
        np.linalg.cond(H),
    )
    return H, np.linalg.solve(H, f)


@pytest.mark.parametrize(
    "a",
    [
        np.ones((1, 1, 1), bool),
        np.ones((4, 4, 4), bool),
        step(),
        np.ones((3, 1, 5), bool),
    ],
)
def test_dense_and_adjoint(a):
    H, ref = dense(a)
    op = mac.MAC(a)
    rng = np.random.default_rng(11)
    u = rng.normal(size=op.size) * op.live
    v = rng.normal(size=op.size) * op.live
    assert np.max(abs(op.apply(u)[op.live] - H @ u[op.live])) < 1e-12
    assert abs(op.apply(u) @ v - u @ op.apply(v)) < 1e-11 and min(op.scale) > 0
    u[op.bounds[3] :] = 0
    v[: op.bounds[3]] = 0
    assert abs(op.apply(u) @ v - u @ op.apply(v)) < 1e-12
    values, r = op.solve(op.drive(1))
    assert not values[~op.live].any()
    assert np.max(abs(values[op.live] - ref)) < 1e-9
    assert r["energyError"] <= 1e-7
    if a.shape == (5, 4, 4):
        assert abs(r["ratesStar"][0] - 0.31789631529620194) < 1e-9
    rev, _ = op.solve(op.drive(-1))
    assert mac.norm(values + rev) / mac.norm(values) < 1e-9
    print("error", max(abs(values[op.live] - ref)), r)


def rectangular(a, b):
    odd = np.arange(1, 2000, 2, dtype=float)
    return (
        a
        * a
        / 12
        * (
            1
            - 192
            * a
            / (np.pi**5 * b)
            * sum(np.tanh(odd * np.pi * b / (2 * a)) / odd**5)
        )
    )


@pytest.mark.parametrize("ratio", [1, 2])
def test_fourier(ratio):
    errors = []
    exact = rectangular(1, ratio)
    for n in [8, 16, 32] if ratio == 1 else [4, 8, 16]:
        fields, r = mac.compute(np.ones((n, n, n * ratio), bool), 1)
        k = r["ratesStar"][0] / (ratio * n**3)
        err = abs(k / exact - 1)
        print(
            "3D duct",
            ratio,
            n,
            k,
            exact,
            err,
            r["iterations"],
            r["momentum"],
            r["continuity"],
            r["energyError"],
            r["planeError"],
        )
        errors.append(err)
        assert np.max(abs(fields[1])) < 1e-9 and np.max(abs(fields[2])) < 1e-9
    orders = np.log2(np.array(errors[:-1]) / errors[1:])
    print("orders", orders)
    assert all(1.8 < t < 2.2 for t in orders)
    if ratio == 1:
        assert errors[-1] < 0.005


def test_circle():
    exact = np.pi * 3.5**4 / (8 * 16**2)
    errors = []
    for n in [16, 32, 64]:
        h = 16 / n
        y, x = (np.indices((n, n)) + 0.5) * h - 8
        a = np.broadcast_to(x * x + y * y <= 3.5**2, (8, n, n))
        _, r = mac.compute(a, 1)
        k = h * h * 8 * r["ratesStar"][0] / (n * n)
        errors.append(k / exact - 1)
        print(
            "circle",
            n,
            "K µm²",
            k,
            "signed error",
            errors[-1],
            "area error",
            a[0].sum() * h * h / (np.pi * 3.5**2) - 1,
        )
    assert abs(errors[-1]) < abs(errors[0])


def manufactured(n):
    # Smooth divergence-free curl. Physical speed unit 1, physical pressure unit 1/h.
    pi = np.pi
    sin, cos = np.sin, np.cos
    op = mac.MAC(np.ones((n, n, n), bool))
    ref = np.zeros(op.size)
    rhs = ref.copy()
    for k, (v, b) in enumerate(zip(op.parts(ref), op.parts(rhs))):
        coords = np.indices(v.shape, dtype=float) + 0.5
        if k < 3:
            coords[k] -= 0.5
        z, y, x = coords * pi / n
        if k == 0:
            b[:] = pi * cos(z) * cos(x) * cos(y)
            b[[0, -1]] *= 0.5
        elif k in (1, 2):
            t, other, sign = (x, y, -1) if k == 1 else (y, x, 1)
            v[:] = sign * pi * sin(2 * t) * sin(other) ** 2 * cos(z)
            b[:] = sign * pi**3 * sin(2 * t) * cos(z) * (
                5 * sin(other) ** 2 - 2 * cos(2 * other)
            ) - pi * sin(z) * cos(t) * sin(other)
        else:
            v[:] = sin(z) * cos(x) * cos(y) / n
    rhs *= op.live / n**2
    computed, stats = op.solve(rhs)
    split = op.bounds[3]
    errors = [
        mac.norm(sol - target) / mac.norm(target)
        for sol, target in zip(np.split(computed, [split]), np.split(ref, [split]))
    ]
    print("manufactured", n, "relative u,p", errors, "iterations", stats["iterations"])
    return errors


def test_manufactured():
    e = np.array([manufactured(n) for n in (6, 12, 24)])
    print("manufactured orders", np.log2(e[:-1] / e[1:]))
    assert (e[1:] < e[:-1]).all()


def test_rejections():
    with pytest.raises(Invalid):
        mac.guard((65, 1, 1))
    op = mac.MAC(step())
    with pytest.raises(Invalid):
        op.solve(op.drive(0))
    with pytest.raises(Invalid, match="residual"):
        op.solve(op.drive(1), limit=2)

    def stop():
        raise InterruptedError

    with pytest.raises(InterruptedError):
        op.solve(op.drive(1), stop)


def physical(solid, h=1.0e-6, **kw):
    from hydraulic import experiment

    return experiment(
        solid,
        h,
        dict(axis="Z", dropPa=5.0, viscosityPaS=0.001, offsetPa=0.0, densityKgM3=998.0)
        | kw,
    )


def test_dimensions():
    a = ~step()
    r, f = physical(a)
    assert r["state"] == "converged" and r["diagnostics"]["workW"] > 0
    assert math.isclose(r["flowM3S"], 0.31789631529620194 * 5e-15, rel_tol=1e-10)
    for kw, g, k in [
        (dict(dropPa=-5.0), -1, 1),
        (dict(viscosityPaS=0.002), 0.5, 1),
        (dict(offsetPa=200.0), 1, 1),
        (dict(dropPa=15.0), 3, 1),
        (dict(h=2e-6), 8, 4),
    ]:
        t, d = physical(a, **kw)
        assert (
            abs(t["flowM3S"] / r["flowM3S"] - g) < 1e-9
            and abs(t["kM2"] / r["kM2"] - k) < 1e-10
        )
        if "offsetPa" in kw:
            assert np.nanmax(abs(d["pressure"] - f["pressure"] - 200)) < 1e-10
    for axis in range(3):
        t, d = physical(np.moveaxis(a, 0, axis), axis="ZYX"[axis])
        assert abs(t["kM2"] / r["kM2"] - 1) < 1e-10
        assert np.max(abs(d["ZYX"[axis]] - np.moveaxis(f["Z"], 0, axis))) < 1e-12
    r, f = physical(a, dropPa=0.0)
    assert (
        r["kM2"] is r["conductance"] is None
        and r["flowM3S"] == 0
        and r["diagnostics"]["iterations"] == 0
    )


def test_topology():
    a = np.ones((5, 6, 6), bool)
    r, f = physical(a)
    assert (
        r["state"] == "blocked geometry"
        and r["kM2"] == 0
        and np.isnan(f["pressure"]).all()
    )
    for i in (0, 2, 4):
        a[i, i, i] = False
    r, f = physical(a)
    assert (
        f["pressure"][0, 0, 0] == 2.5
        and f["pressure"][4, 4, 4] == -2.5
        and np.isnan(f["pressure"][2, 2, 2])
    )
    assert r["kM2"] == r["flowM3S"] == 0
    a[:, 0, 4] = False
    a[:, 5, 0] = False
    a[1:3, 4, 0:2] = False
    r, f = physical(a)
    assert r["components"] == dict(spanning=2, isolated=1, minOnly=1, maxOnly=1)
    assert r["spanningCells"] == 14 and r["kM2"] > 0
    assert np.any(f["Y"][1:3, 5, 0] != 0)
    for i, k in enumerate("ZYX"):
        walls = np.diff(
            np.pad(
                a,
                [(1, 1) if j == i else (0, 0) for j in range(3)],
                constant_values=i != 0,
            ),
            axis=i,
        )
        if i == 0:
            walls[[0, -1]] = False
        assert np.all(f[k][walls] == 0)

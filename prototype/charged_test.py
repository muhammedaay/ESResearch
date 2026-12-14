import pytest
import numpy as np
import charged as c
from dataclasses import replace

A = c.Groups(0.004451, 0.001099, 1 / 0.008755, 0.0001835, 0.7311, 45.5, 75, 5.914, 36)
SI = dict(
    schema=c.VERSION,
    accepted=True,
    flow=1e-6 / 60,
    current=170e-9,
    radius=0.0008,
    span=0.06,
    density=1260,
    viscosity=1.8774,
    tension=0.0634,
    conductivity=1e-6,
    liquid=411.711e-12,
    ambient=8.854e-12,
    gravity=9.81,
    external=500000,
    charge=26.95e-6,
)


@pytest.mark.parametrize(
    "p,ref",
    [
        (A, [0.08156650, 0.03075661, 0.02268766, 0.01922102, 6.065766, 0.99781509]),
        (
            replace(A, Re=0.005608),
            [0.06823464, 0.03027302, 0.02256878, 0.01916668, 6.06127402, 0.99782742],
        ),
    ],
)
def test_independent_checkpoints(p, ref):
    for alternate in (False, True):
        sol, h = c.branch(p, alt=alternate)
        diag = c.inspect(p, sol)
        y, t, w, k = sol.sol([1, 10, 37.5, 75])
        values = [*np.exp(y), (1 - w[2]) * np.exp(-2 * y[2]), w[-1]]
        print(p, h[-1], np.array(values), diag)
        np.testing.assert_allclose(values, ref, rtol=2e-5)
        assert abs(t[-1] * 75 + 0.25) < 1e-8 and diag["maxSlope"] > 1
        assert h[-1]["rms"] <= 1e-7 and max(diag["defects"].values()) <= 1e-5
        assert max(diag["mass"], diag["current"]) <= 1e-10
        assert max(map(abs, diag["bc"])) <= 1e-8


def test_manufactured():
    from scipy.integrate import solve_bvp

    p = c.Groups(0.5, 1, 0.2, 0.6, 1, 2, 2, 1, 0.5)

    def exact(x):
        return np.array(
            [
                0.08 * np.sin(3 * x),
                0.24 * np.cos(3 * x),
                0.3 + 0.1 * np.sin(2 * x),
                0.2 * np.cos(2 * x),
            ]
        )

    def forced(x, u):
        # Independent dimensional-balance source, analytically differentiated.
        y, t, w, k = exact(x)
        dt = -0.72 * np.sin(3 * x)
        dk = -0.4 * np.sin(2 * x)
        r = np.exp(y)
        v = r**-2
        e = (1 - w) / r**2
        normal = w * r**2 * (k + w * t) / p.Pe**2
        pol = -2 * e * (k + 2 * (1 - w) * t) / r**2
        residual = (
            -2 * t * v**2 - 0.2 + 12 * v * dt - t / r - normal - pol - 2 * w * e / p.Pe
        )
        field = e - 1 + np.log(2) * (r**2 * (k + 2 * w * t) / p.Pe + dk)
        out = c.rates(p, u)
        out[1] += residual / (12 * v)
        out[3] += field / np.log(2)
        return out

    z = np.linspace(0, 2, 1001)
    errors = []
    for n, tol in [(11, 1e-4), (23, 1e-8)]:
        x = np.linspace(0, 2, n)
        sol = solve_bvp(
            forced,
            lambda a, b: np.r_[
                a[[0, 2]] - exact(0)[[0, 2]], b[[1, 3]] - exact(2)[[1, 3]]
            ],
            x,
            exact(x) + 0.001,
            tol=tol,
        )
        assert sol.success
        errors.append(c.peak(sol.sol(z) - exact(z)))
        print("manufactured", len(sol.x), tol, errors[-1])
    assert errors[1] < errors[0] and errors[1] < 1e-7


def test_uncharged_reduced():
    from scipy.integrate import solve_bvp

    z = np.linspace(0, 3, 15)
    sol = solve_bvp(
        lambda x, u: np.array([u[1], np.zeros_like(x)]),
        lambda a, b: np.array([a[0], b[0] - np.log(0.25)]),
        z,
        np.zeros((2, len(z))),
    )
    y, t = sol.sol(z)
    assert sol.success
    np.testing.assert_allclose(y, -np.log(4) * z / 3, atol=1e-9)
    np.testing.assert_allclose(
        3 * np.exp(2 * y) * (-2 * t * np.exp(-2 * y)), 2 * np.log(4)
    )


def test_scaling():
    p, s = c.scale(SI)
    print("Printed SI", p, s)
    for name in vars(A):
        assert getattr(p, name) == pytest.approx(
            getattr(A, name), rel=0.006 if name == "We" else 0.0005
        )
    assert c.scale(dict(SI, gravity=-9.81))[0].G == -p.G
    assert c.scale(dict(SI, gravity=0))[0].G == 0


def test_signed_chain_and_neighbors():
    result = c.study(SI)
    reverse = c.study(
        dict(SI, **{k: -SI[k] for k in ("current", "external", "charge")})
    )
    a = result["profile"]
    for key, b in reverse["profile"].items():
        np.testing.assert_allclose(
            a[key],
            np.array(b)
            * (
                -1
                if key in ("charge", "external", "total", "convective", "conductive")
                else 1
            ),
        )
    z = np.array(a["z"])
    for i in (510, 625):
        f = np.gradient(a["speed"], z)[i]
        assert f == pytest.approx(a["strain"][i], rel=0.01)
    np.testing.assert_allclose(
        np.pi * np.square(a["radius"]) * a["speed"], SI["flow"], rtol=1e-10
    )
    np.testing.assert_allclose(
        np.array(a["convective"]) + a["conductive"], SI["current"], rtol=1e-10
    )
    assert len(z) <= 2001 and len(result["sensitivity"]) == 2
    assert all(q["outletRatio"] > 0 for q in result["sensitivity"])
    print(result["diagnostics"], result["refinement"], result["sensitivity"])


@pytest.mark.parametrize(
    "update",
    [
        dict(accepted=1),
        dict(current=0),
        dict(external=-4),
        dict(charge=-0.01),
        dict(liquid=SI["ambient"]),
        dict(gravity=True),
        dict(span=1e308),
        dict(density=float("nan")),
        dict(radius=None),
        dict(conductivity=10),
        dict(flow=1e-310),
        dict(current=1e-300),
        dict(extra=2),
    ],
)
def test_invalid(update):
    with pytest.raises(c.Invalid):
        c.study(dict(SI, **update))


def test_missing():
    for k in SI:
        with pytest.raises(c.Invalid):
            c.scale({i: j for i, j in SI.items() if i != k})


def test_node_budget_and_cancel():
    with pytest.raises(c.Invalid, match="mesh"):
        c.branch(A, cap=20)
    with pytest.raises(c.Invalid, match="nodes"):
        c.branch(A, cap=219)

    def stop():
        raise c.Invalid("cancel")

    with pytest.raises(c.Invalid, match="cancel"):
        c.study(SI, stop)


def test_independent_rejection():
    sol, _ = c.branch(A)
    sol.sol.c[1, 20, 1] += 1e8
    with pytest.raises(c.Invalid):
        c.inspect(A, sol)

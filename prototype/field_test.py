import math
import numpy as np
import pytest
import field_fv as f


@pytest.mark.parametrize(
    "base,level,R,H",
    [(0, 12000, 0.08, 0.15), (0, 0, 1, 1), (0, -6, 1, 2), (7, 19, 2, 1), (0, 12, 2, 1)],
)
def test_plate(base, level, R, H):
    mask = np.zeros((32, 24), bool)
    x, stats = f.pcg(f.system(24, 32, R, H, base, level, None, mask, 0))
    ez0 = (base - level) / H
    assert (
        np.max(abs(x - (base - ez0 * H * (np.arange(32) + 0.5)[:, None] / 32)))
        < max(1, abs(level)) * 1e-9
    )
    er, ez = f.gradient(x, R, H, base, level, None, mask)
    assert abs(er).max() < max(1, abs(ez0)) * 1e-7
    assert abs(ez - ez0).max() < max(1, abs(ez0)) * 1e-7
    assert stats["residual"] <= f.TOL and stats["flux"] < 1e-7
    print(
        "plate",
        base,
        level,
        R,
        H,
        ez0,
        "max field errors",
        abs(er).max(),
        abs(ez - ez0).max(),
        stats,
    )


def test_harmonic():
    def exact(r, z):
        return z**4 - 3 * r * r * z * z + 0.375 * r**4

    prior = None
    for n, oracle in zip((16, 32, 64), (0.00163810978, 0.000414172092, 0.00010389198)):
        v = (np.arange(n) + 0.5) / n
        r, z = np.meshgrid(v, v)
        mask = np.zeros_like(r, bool)
        bc = (exact(v, 0), exact(v, 1), exact(1, v), mask)
        x, stats = f.pcg(f.system(n, n, 1, 1, *bc, 0))
        er, ez = f.gradient(x, 1, 1, *bc)
        region = (r > 0.2) & (r < 0.8) & (z > 0.2) & (z < 0.8)
        e = (er - (6 * r * z * z - 1.5 * r**3)) ** 2 + (
            ez - (6 * r * r * z - 4 * z**3)
        ) ** 2
        errors = np.array(
            [
                math.sqrt(np.average((x - exact(r, z)) ** 2, weights=r)),
                math.sqrt(np.average(e[region], weights=r[region])),
            ]
        )
        print(
            n,
            stats,
            "L2 phi and interior E",
            errors,
            "orders",
            np.log2(prior / errors) if prior is not None else "-",
        )
        assert abs(errors[0] - oracle) < 1.0e-10 and stats["residual"] <= f.TOL
        if prior is not None:
            a, b = np.log2(prior / errors)
            assert 1.7 < a < 2.3 and b > 1.6
        prior = errors


def test_dense():
    fixed = np.zeros((6, 5), bool)
    fixed[2:4, :2] = True
    op = f.system(5, 6, 5, 6, 0.0, 0.0, 0.0, fixed, 1.0)
    cells = [tuple(c) for c in np.argwhere(~fixed)]
    dense = np.zeros((len(cells), len(cells)))
    b = np.zeros(len(cells))
    for k, (j, i) in enumerate(cells):
        for y, x, w in [
            (j - 1, i, i + 0.5),
            (j + 1, i, i + 0.5),
            (j, i - 1, i),
            (j, i + 1, i + 1),
        ]:
            if (y, x) in cells:
                dense[k, k] += w
                dense[k, cells.index((y, x))] -= w
            else:
                dense[k, k] += 2 * w
                if 0 <= y < 6 and 0 <= x < 5 and fixed[y, x]:
                    b[k] += 2 * w
    ref = np.linalg.solve(dense, b)
    sol = f.pcg(op)[0][~fixed]
    print("Independent dense max error", max(abs(sol - ref)))
    assert max(abs(sol - ref)) < 1e-9 and np.linalg.eigvalsh(dense).min() > 0
    with pytest.raises(f.Invalid, match="Convergence"):
        f.pcg(op, limit=1)
    with pytest.raises(InterruptedError):
        f.pcg(op, lambda: (_ for _ in ()).throw(InterruptedError))


@pytest.mark.parametrize(
    "edits",
    [
        dict(nr=161),
        dict(gap=0),
        dict(radius=0.5),
        dict(gap=2),
        dict(length=40),
        dict(voltage=float("nan")),
        dict(nr=True),
        dict(unit="in"),
        dict(outer=1e90),
        dict(extra=1),
    ],
)
def test_limits(edits):
    with pytest.raises(f.Invalid):
        f.solve(f.preset(True) | edits)


def test_rod():
    q = f.preset(True)
    result = f.solve(q, True)
    assert result["nominal"] == pytest.approx(75000)
    for factor in (1, 2, 3):
        s = f.plane(q | dict(nr=32 * factor, nz=48 * factor))
        print("rod", s["stats"])
        mask = np.array(s["mask"], bool)
        phi = np.array(s["phi"])
        assert phi.max() == 1200 and phi.min() >= -1e-8
        assert (phi[mask] == 1200).all()
        assert np.isnan(np.array(s["Ez"], float)[mask]).all()
        assert s["stats"]["probe"]["0.5"] < 0
    print(
        "larger enclosure",
        f.plane(q | dict(outer=48, height=64, nr=96, nz=128))["stats"],
    )
    b = f.solve(
        q
        | dict(
            voltage=-2400,
            vUnit="V",
            unit="cm",
            outer=3.2,
            height=4.8,
            radius=0.4,
            length=2,
            gap=1.6,
        )
    )
    np.testing.assert_allclose(np.array(result["phi"]) * -2, b["phi"], atol=1e-7)
    assert result["mask"] == b["mask"]
    with pytest.raises(f.Invalid):
        f.solve(q | dict(nr=96, nz=144), True)


def test_zero_and_negative():
    for v in (12, 0, -12):
        s = f.solve(f.preset() | dict(voltage=v))
        assert s["nominal"] == abs(v) * 1000 / 0.15
        np.testing.assert_allclose(s["Ez"], -v * 1000 / 0.15, atol=1.0e-5)

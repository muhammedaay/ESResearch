"""Public synthetic edge and metamorphic oracles. No private replay directory."""

import math
import numpy as np
import pytest
import cal_math as m
from cal_routes import ROUTES, beta, forward
from cal_test import choice, client, rows, plan, simulation
import mac, janus as j, field_fv as field, morph, hydraulic
from mac_test import dense
from janus_test import example, path
from diffusion_test import run
from hydraulic_test import sample, go

CASES = {
    "envelope": "dry_mass[kg],area[m^2],thickness[m],target[fraction]\n0.000029,0.001,0.00013,0",
    "porosity": "dry_mass[kg],area[m^2],solid_density[kg/m^3],target[m]\n1e-18,1,1,1",
}


@pytest.mark.parametrize("k", CASES)
def test_actual_session(k):
    s, act = client(k)
    try:
        assert not act("preview", text=CASES[k])["errors"]
        act("freeze", **choice(method="OLS"))
        f = act("fit")
        if k == "porosity":
            assert f["status"] == "no finite estimate" and "estimate" not in f
            with pytest.raises(ValueError):
                act("export")
        else:
            assert f["status"] == "boundary" and f["predictions"] == [
                1 - 29e-6 / (1e-3 * 130e-6 * f["estimate"])
            ]
            assert f["estimate"] == math.nextafter(f["domain"][0], math.inf)
    finally:
        s.clear(end=True)


def slab():
    return dict(dry_mass=29e-6, area=1e-3, thickness=130e-6)


@pytest.mark.parametrize("method", ["OLS", "WLS", "GLS"])
def test_joint_boundary(method):
    r = ROUTES["envelope"]
    d = slab()
    lo = m.coordinate(r, d)
    t = [
        dict(d=d, y=0, u=0.1),
        dict(d=d | dict(dry_mass=28e-6), y=0, u=0.12, ux={"dry_mass": 1e-9}),
    ]
    if method == "GLS":
        for a in t:
            a["common"] = 0.02
    p = math.nextafter(lo, math.inf)
    f = m.fit(r, t, plan(method, bounds=dict(low=lo, high=p)))
    assert f["status"] == "boundary" and f["estimate"] == p and f["beta"] == 1 / p
    assert f["uncertainty"] is None and min(f["predictions"]) >= 0
    assert f["predictions"] == [forward(r, x["d"] | dict(solid_density=p)) for x in t]
    assert f["objective"] > 0
    with pytest.raises(ValueError):
        m.fit(r, t, plan(method, bounds=dict(low=None, high=lo - 1)))
    with pytest.raises(ValueError):
        forward(r, d | dict(solid_density=lo))
    assert (
        m.fit(r, t, plan(method, bounds=dict(low=p + 1, high=p + 2)))["estimate"]
        == p + 1
    )


def test_reciprocal_roundtrip():
    r = ROUTES["porosity"]
    t = [dict(y=1, d=dict(dry_mass=1e-18, area=1.0, solid_density=1.0))]
    f = m.fit(r, t, plan(bounds=dict(low=None, high=0.99)))
    assert f["estimate"] == 0.99 and f["status"] == "boundary"
    assert m.inverse("porosity", 1e18) is None
    for b in [2**40, 2**53]:
        p = m.inverse("porosity", b)
        assert p < 1 and beta(r, p) == b
    for k in ["envelope", "density", "radius", "diameter"]:
        assert m.inverse(k, 5e-324) is None and m.inverse(k, 0) is None
    t[0]["d"]["dry_mass"] = 1e-15
    assert m.fit(r, t, plan())["status"] == "no finite estimate"


@pytest.mark.parametrize("method", ["WLS", "GLS"])
def test_scale(method):
    r = ROUTES["capture"]

    def fit(c):
        t = rows(r)
        t[1]["y"] *= 1.01
        for a in t:
            a["u"] *= c
            if method == "GLS":
                a["common"] = 0.2 * a["u"]
        return m.fit(r, t, plan(method))

    a, b = fit(1), fit(5)
    assert math.isclose(a["estimate"], b["estimate"], rel_tol=1e-12)
    assert math.isclose(a["objective"], 25 * b["objective"], rel_tol=1e-12)


def test_invalid_draw_accounting():
    r = ROUTES["porosity"]
    q = simulation("porosity")
    q["values"]["void_fraction"]["value"] = 0.999999
    q["uncertainty"] = dict(
        law="independent uniform",
        sd={k: 0.01 if k == "void_fraction" else 0 for k in r["fields"]},
        seed=971,
        draws=64,
        covariance=None,
    )
    o = m.explore(r, q)["uncertainty"]
    n = sum(o["reasons"].values())
    assert 0 < n < 64 and n + len(o["values"]) == 64 and o["invalid"] == n / 64
    assert "no coverage" in o["conditional"]


@pytest.mark.parametrize("n,cut", [(1, False), (1, True), (2, True), (3, True)])
def test_transverse(n, cut):
    a = np.ones((n, 5, 5), bool)
    if cut:
        a[:, 1, 3] = False
    H, ref = dense(a)
    op = mac.MAC(a)
    rng = np.random.default_rng(11)
    u, v = rng.normal(size=(2, op.size)) * op.live
    err = np.max(abs(op.apply(u)[op.live] - H @ u[op.live]))
    print("operator error", err)
    assert err < 1e-12 and abs(op.apply(u) @ v - u @ op.apply(v)) < 1e-11
    assert (
        np.array_equal(H, H.T) and np.linalg.eigvalsh(H[: -a.sum(), : -a.sum()])[0] > 0
    )
    force = op.drive(1)
    force[op.bounds[1] : op.bounds[3]] = u[op.bounds[1] : op.bounds[3]]
    x, _ = op.solve(force)
    assert np.max(abs(x[op.live] - np.linalg.solve(H, force[op.live]))) < 1e-9
    fwd, _ = op.solve(op.drive(1))
    rev, _ = op.solve(op.drive(-1))
    assert np.max(abs(fwd[op.live] - ref)) < 1e-9 and np.max(abs(fwd + rev)) < 1e-9


@pytest.mark.parametrize("face", ["A", "B"])
def test_initial_piece(face):
    d = example(False)
    p = j.pressure(d["a"], d["height"], d["gamma"])
    r = 10e-6
    theta = math.degrees(math.acos(-p * r / (2 * d["gamma"])))
    for _ in range(20):
        pc = j.entry(r, theta, d["gamma"])
        if p > pc and math.isclose(p, pc, rel_tol=2e-15):
            break
        theta = math.nextafter(theta, -math.inf if pc >= p else math.inf)
    assert p > pc and math.isclose(p, pc, rel_tol=2e-15)
    seg = [(20, theta), (80, 55)]
    d["paths"] = [
        path("A", "through", 1, 10, seg if face == "A" else seg[::-1]),
        path("B", face, 1, 10, [(500, 40)]),
    ]
    j.validate(d)
    res, get = j.advance(d, face)
    assert res["events"][0]["kind"] == "pinned"
    for t in [
        0,
        1e-15,
        1e-12,
        *np.linspace(0, res["duration"], 61),
        *[e["time"] for e in res["events"]],
    ]:
        s = get(t)
        assert s["q"][0] == s["x"][0] == s["through"] == 0
        assert s["work"] == pytest.approx(
            s["side"] * res["paths"][1]["pc"][0] * 1e-6, abs=1e-12
        )
    print(face, res["events"], get(1e-15)["q"])


def test_pin_at_later_transition():
    d = example(False)
    d["paths"] = [path(segs=[(1, 50), (20, 165)]), path("S", "A", 1, 10, [(500, 40)])]
    r, get = j.advance(d, "A")
    t = next(e["time"] for e in r["events"] if e["kind"] == "pinned")
    assert 0 < t < r["duration"]
    for v in np.linspace(t, r["duration"], 15):
        assert get(v)["q"][1] == 0 and get(v)["x"][1] == 1


@pytest.mark.parametrize("axis", list("ZYX"))
def test_one_plane(axis):
    a = np.zeros((1, 4, 4), bool)
    a[0, :2, :2] = True
    a = np.moveaxis(a, 0, "ZYX".index(axis))
    x, y = [run(a, axis=axis, reverse=v) for v in (False, True)]
    assert x["factor"] == y["factor"] == 0.75 and x["tau"] == y["tau"] == 1
    for f, g in zip(x["faces"], y["faces"], strict=True):
        assert f["rateMolS"] > 0 and math.isclose(
            f["rateMolS"], -g["rateMolS"], rel_tol=1e-12
        )


@pytest.mark.parametrize("dr", [0.2, 1, 5])
def test_minimum_rod(dr):
    r = 4 * max(1, dr)
    q = field.preset(True) | dict(
        nr=32, nz=48, outer=32 * dr, height=48, gap=8, radius=r, length=r
    )
    data = field.plane(q)["stats"]["probe"]
    assert len(data) == 3 and all(math.isfinite(x) for x in data.values())


def test_porous_resolution():
    data = []
    for h in [0.5, 0.25]:
        source = hydraulic.freeze(morph.generate(sample() | dict(h=h)))
        r, _ = go(source, refine=True)
        for k in ["base", "refined"]:
            a = r[k]
            print(h, k, a["kM2"], a["maskSHA256"], a["diagnostics"])
            assert (
                a["diagnostics"]["momentum"] <= 1e-9
                and a["diagnostics"]["continuity"] <= 1e-9
                and a["diagnostics"]["energyError"] <= 1e-7
            )
        data.append(r)
    assert data[0]["refined"]["maskSHA256"] == data[1]["base"]["maskSHA256"]
    assert data[0]["refined"]["kM2"] == data[1]["base"]["kM2"]

import math
import pytest
import janus as j


def path(name="T", face="through", count=1, r=10, segs=((20, 95), (80, 55))):
    return dict(
        id=name,
        face=face,
        count=count,
        radius=r / 1e6,
        access=0.00001,
        segments=[dict(length=L / 1e6, angle=t) for L, t in segs],
    )


def example(side=True):
    return dict(
        schema=j.PATHS,
        accepted=True,
        faces=["Layer A", "Layer B"],
        a=0.0001,
        height=0.00008,
        mu=0.001,
        gamma=0.072,
        rho=1000,
        window=0.2,
        cutoff=1e-6,
        paths=[path()] + ([path("S", "B", 4, 15, [(500, 40)])] if side else []),
    )


AP = dict(
    schema=j.APERTURE,
    accepted=True,
    radius=15e-6,
    gap=3e-6,
    available=2e-15,
    limit=5e-6,
    gamma=0.072,
    pressure=1404.878,
)


def runs(**updates):
    return j.study(example() | updates)["runs"]


def test_cap_limits():
    prev = -1
    for i in range(101):
        a = 1e-4
        h = a * i / 100
        v = j.volume(a, h)
        assert j.height(a, v) == pytest.approx(h, abs=1e-18)
        p = j.pressure(a, h, 0.072)
        assert p > prev
        prev = p
        if i in range(1, 100):
            delta = h * 1e-5
            slope = (
                0.072
                * math.pi
                * 4
                * h
                * delta
                / (j.volume(a, h + delta) - j.volume(a, h - delta))
            )
            assert slope == pytest.approx(p, rel=1e-8)
    assert prev == pytest.approx(1440)
    assert j.entry(1e-5, 90, 0.072) == 0 < j.entry(1e-5, 110, 0.072)


def test_constant_drive():
    from scipy.integrate import solve_ivp

    for ell in [10.0, 1e-9]:
        u = solve_ivp(
            lambda t, x: [j.rate(10, 0.001, 1000)],
            (0.0, 480.0),
            [0.0],
            rtol=1e-10,
            atol=1e-12,
        )
        x = math.sqrt(ell**2 + 2 * u.y[0, -1]) - ell
        assert x == pytest.approx(100 if ell == 10 else math.sqrt(12000), rel=1e-10)
    assert j.rate(10, 0.001, -50) == 0
    assert 8 * 0.001 * (10 * 100 + 100**2 / 2) / (10**2 * 1000) == pytest.approx(
        0.00048
    )


def test_si_quadrature():
    from scipy.integrate import quad
    from scipy.optimize import brentq

    a = 1e-4
    r = 1e-5

    def v(h):
        return math.pi * h * (3 * a * a + h * h) / 6

    def time_per_meter(x):
        h = brentq(lambda h: v(h) + math.pi * r * r * x - v(0.00008), 0, a, xtol=1e-17)
        drive = (
            4 * 0.072 * h / (a * a + h * h) + 2 * 0.072 * math.cos(math.radians(55)) / r
        )
        return 0.008 * (r + x) / r**2 / drive

    expected = quad(time_per_meter, 0, 1e-4, epsabs=1e-15)[0]
    result = runs(paths=[path(segs=[(100, 55)])])[0]
    print(
        "Independent SI quadrature vs production s", expected, result["arrival"] * 1e-6
    )
    assert expected == pytest.approx(4.968288970932211e-5, rel=1e-10)
    assert result["arrival"] * 1e-6 == pytest.approx(expected, rel=1e-6)


@pytest.mark.parametrize("side", [False, True])
@pytest.mark.parametrize("rtol,divisions", [(1e-8, 50), (1e-10, 100), (1e-12, 5000)])
def test_reference(side, rtol, divisions):
    pair = j.pair(example(side), rtol=rtol, divisions=divisions)
    a, b = pair["runs"]
    assert a["arrival"] == pytest.approx(260.72967342, rel=1e-5)
    for result in (a, b):
        last = result["states"][-1]
        print(
            "case",
            side,
            result["face"],
            rtol,
            divisions,
            result["status"],
            result["duration"],
            result["steps"],
            result["calls"],
            result["events"],
            last["x"],
            last["side"] / result["initial"],
            result["defects"],
        )
        assert len(result["states"]) <= 501
        for s in result["states"]:
            assert s["drop"] > 0 and min(s["q"]) >= 0 and s["dissipation"] >= 0
            assert s["energy"] <= 1e-6 and s["mass"] <= 1e-10 and s["mismatch"] <= 1e-7
            assert s["drop"] + s["through"] + s["side"] == pytest.approx(
                result["initial"], rel=1e-10
            )
        assert result["states"][0]["t"] == 0 and last["t"] == result["duration"]
    if side:
        assert b["status"] == "pinned" and b["arrival"] is None
        assert last["x"] == pytest.approx([500, 80.13435], abs=0.01)
        assert last["side"] / b["initial"] == pytest.approx(0.9271978022, abs=1e-6)
        assert b["events"][-1]["kind"] == "full" and last["q"] == [0.0, 0.0]
    else:
        assert b["arrival"] == pytest.approx(1133.4421254, rel=1e-5)


def test_symmetry_split_and_order():
    t = path(segs=[(100, 55)])
    a = path("StoreA", "A", 2, 12, [(100, 30)])
    b = a | dict(id="StoreB", face="B")
    results = runs(paths=[t, a, b])
    assert results == runs(paths=[b, a, t])
    assert results[0]["states"] == results[1]["states"]
    for r in runs(paths=[path(segs=[(40, 55), (60, 55)]), a, b]):
        assert r["arrival"] == pytest.approx(results[0]["arrival"], rel=1e-8)


def test_matching_reversal_and_conductance():
    d = example()
    out = j.study(d)
    a, b = d["paths"]
    q = d | dict(
        faces=d["faces"][::-1],
        paths=[a | dict(segments=a["segments"][::-1]), b | dict(face="A")],
    )
    swapped = j.study(q)
    assert (
        swapped["conductance"]
        == out["conductance"]
        == pytest.approx(math.pi * 1e-20 / (8 * 0.001 * 0.00011), rel=1e-12)
    )
    assert out["runs"][0]["states"] == swapped["runs"][1]["states"]
    assert out["runs"][1]["states"] == swapped["runs"][0]["states"]


def test_grouping():
    a, b = example()["paths"]
    one = runs()[1]
    four = runs(paths=[a] + [b | dict(id=f"S{i}", count=1) for i in range(4)])[1]
    assert four["states"][-1]["x"][-1] == pytest.approx(
        one["states"][-1]["x"][-1], abs=1e-5
    )
    assert len([e for e in four["events"] if e["kind"] == "full"]) == 4


def test_ties():
    a = path(segs=[(100, 55)])
    paths = [a, a | dict(id="T2"), a | dict(id="Side", face="A")]
    cutoff = 1 - 3 * math.pi * 100 * 100 / j.volume(100, 80)
    first = runs(paths=paths, cutoff=cutoff)[0]
    assert first["status"] == "arrival"
    assert sorted(e["kind"] for e in first["events"]) == [
        "arrival",
        "arrival",
        "cutoff",
        "full",
    ]


def test_windows_and_threshold():
    for r in runs(window=1e-6):
        assert r["duration"] == 1 and r["status"] == "window" and r["arrival"] is None
    assert runs(cutoff=0.7)[1]["status"] == "cutoff"
    for r in runs(height=0.0001, paths=[path(r=50, segs=[(100, 120)])]):
        assert r["duration"] == 0 and r["status"] == "blocked" and r["arrival"] is None
        assert r["states"][0]["q"] == [0]
    assert runs(paths=[path(segs=[(1, 50), (10, 160)])])[0]["status"] == "pinned"


def test_scaling():
    a, b = runs()
    for original, slower in zip((a, b), runs(mu=0.002, rho=None)):
        assert slower["duration"] == pytest.approx(2 * original["duration"], rel=2e-7)
        assert slower["Re"] is None and slower["Bo"] is None
        assert (
            original["Re"] > 1
            and original["Ca"] > 0.01
            and len(original["warnings"]) >= 2
        )
    assert runs(paths=[path(segs=[(20, 120), (10, 1)])])[0]["status"] == "blocked"


def test_aperture():
    q = j.study(AP)
    print(q)
    assert q["status"] == "unavailable" and q["sag"] < AP["gap"]
    assert q["required"] == pytest.approx(3692.307692)
    assert q["volume"] * 1e18 == pytest.approx(1074.424688)
    assert "runs" not in q
    for p in [0, 1e-8, 4000, q["ceiling"]]:
        s = j.study(AP | dict(pressure=p))["sag"]
        assert j.pressure(15e-6, s, 0.072) == pytest.approx(p, rel=1e-12)
    assert j.study(AP | dict(pressure=q["ceiling"] + 1))["sag"] is None
    assert j.study(AP | dict(gap=16e-6))["required"] is None
    for extra, state in [
        ({}, "geometrically reachable"),
        (dict(limit=None), "conditional"),
        (dict(limit=2e-6), "unavailable"),
        (dict(available=0), "unavailable"),
    ]:
        assert j.study(AP | dict(pressure=4000) | extra)["status"] == state


@pytest.mark.parametrize(
    "bad",
    [
        dict(paths=[]),
        dict(rho=False),
        dict(mu=math.inf),
        dict(a=1e-9),
        dict(height=0.00011),
        dict(faces=["A", "a"]),
        dict(cutoff=0),
        dict(accepted=1),
        dict(field=1),
        dict(paths=[path(), path()]),
        dict(paths=[path(face="B")]),
        dict(paths=[path(count=33)]),
        dict(paths=[path(count=1.2)]),
        dict(paths=[path(r=101)]),
        dict(paths=[path("../")]),
        dict(paths=[path(segs=[])]),
        dict(paths=[path(segs=[(3, 181)])]),
        dict(paths=[path(segs=[(3, 20)] * 9)]),
        dict(paths=[path() | {"access": 0}]),
    ],
)
def test_guard(bad):
    with pytest.raises(j.Invalid):
        j.study(example() | bad)


def test_budgets(monkeypatch):
    monkeypatch.setattr(j, "MAX_STEPS", 1)
    with pytest.raises(j.Invalid, match="step budget"):
        j.study(example())
    monkeypatch.setattr(j, "MAX_CALLS", 1)
    with pytest.raises(j.Invalid, match="evaluation"):
        j.study(example())


def test_near_coincident_clocks_retain_both_events():
    # Same wetting, different artificial split locations under reversal.
    d = example(False)
    d.update(mu=0.01, paths=[path(r=2, segs=[(20, 90), (80, 90)])])
    r = j.study(d)
    a, b = r["runs"]
    assert a["arrival"] == pytest.approx(b["arrival"], rel=1e-10)
    assert 101 <= len(r["clock"]) <= 104
    for run in (a, b):
        assert not run["warnings"] and run["status"] == "arrival"
        states = run["states"]
        assert {e["time"] for e in run["events"]} <= {s["t"] for s in states}
        assert states[-1]["t"] == run["duration"]
        assert states[-1]["x"] == [100.0]
        assert all(
            s["x"][0] <= t["x"][0] and s["drop"] >= t["drop"]
            for s, t in zip(states, states[1:])
        )

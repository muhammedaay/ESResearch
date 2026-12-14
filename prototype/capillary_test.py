import math
import pytest
import capillary as c
from morph import Invalid, encode


def run(**changes):
    return c.calculate(c.preset() | dict(accept=True) | changes)


def close(x, y):
    assert math.isclose(x, y, rel_tol=1.0e-12, abs_tol=1.0e-18), (x, y)


def seg(length, angle):
    return dict(lengthUM=length, angleDeg=angle)


def test_pair():
    r = run()
    print(r["forward"], r["reverse"], r["segments"], r["hypotheticalConductance"])
    for a, b in zip(r["segments"], [9850.180127779257, -9850.18012777926]):
        close(a["entryPa"], b)
    close(r["forward"]["arrivalUS"], 74.23803628973955)
    close(r["reverse"]["arrivalUS"], 153.05551700778227)
    close(r["hypotheticalConductance"], 2.4543692606170263e-15)
    close(
        1 / r["hypotheticalConductance"],
        sum(v["resistancePaSM3"] for v in r["segments"]),
    )
    rev = run(segments=c.preset()["segments"][::-1])
    assert (
        r["thresholdPa"] == rev["thresholdPa"]
        and r["hypotheticalConductance"] == rev["hypotheticalConductance"]
    )
    assert r["forward"]["arrivalS"] == rev["reverse"]["arrivalS"]
    assert encode(r) == encode(run())
    p = run(windowUS=100)
    assert (
        p["forward"]["windowState"] == "filled"
        and p["reverse"]["windowState"] == "partial"
    )
    assert p["reverse"]["arrivalS"] == r["reverse"]["arrivalS"]


def test_blocked():
    r = run(pressureKPa=0)
    print("0 Pa", r["forward"], r["reverse"])
    assert r["forward"]["blockedId"] == r["reverse"]["blockedId"] == 1
    close(r["forward"]["stopM"], 0)
    close(r["reverse"]["stopM"], 8.0e-5)
    assert r["forward"]["arrivalS"] is None and r["reverse"]["arrivalS"] is None
    assert r["hypotheticalConductance"] == run()["hypotheticalConductance"]
    assert b"Infinity" not in encode(r)


@pytest.mark.parametrize("dp", [0, -1, 2])
def test_neutral(dp):
    r = run(pressureKPa=dp, segments=[seg(50, 90)])
    assert r["thresholdPa"] == 0
    if dp <= 0:
        assert all(r[k]["arrivalS"] is None for k in ("forward", "reverse"))
    else:
        close(r["forward"]["arrivalS"], 4 * 0.001 * (50e-6) ** 2 / ((5e-6) ** 2 * 2000))


@pytest.mark.parametrize("r,mu", [(5, 1), (10, 1), (5, 2), (0.01, 80)])
def test_uniform(r, mu):
    times = []
    for v in [[seg(100, 70)], [seg(20, 70), seg(80, 70)]]:
        d = run(pressureKPa=0, segments=v, radiusUM=r, viscosityMPas=mu)
        times.extend(d[k]["arrivalS"] for k in ("forward", "reverse"))
    for t in times:
        close(
            t, 2 * mu * 0.001 * 1e-8 / (r * 1e-6 * 0.072 * math.cos(math.radians(70)))
        )


def test_positions():
    r = run()
    for key in ["forward", "reverse"]:
        for a in r[key]["steps"]:
            for f in [0, 0.00001, 0.5, 0.99999, 1]:
                x = a["lengthM"] * f
                t = a["startS"] + x * (a["startM"] + x / 2) / a["slopeM2S"]
                close(c.position(r[key], t), x + a["startM"])
        vals = [s[key + "M"] for s in r["states"]]
        assert sorted(vals) == vals
        for v in r["states"]:
            close(v[key + "VolumeM3"] / (math.pi * r["radiusM"] ** 2), v[key + "M"])


@pytest.mark.parametrize(
    "bad",
    [
        dict(segments=[]),
        dict(segments=[seg(1, 0)] * 9),
        dict(segments=[seg(1, 181)]),
        dict(radiusUM=0),
        dict(pressureKPa=math.inf),
        dict(viscosityMPas=0),
        dict(tensionMNm=-2),
        dict(accept=1),
        dict(windowUS=-1),
    ],
)
def test_invalid(bad):
    with pytest.raises(Invalid):
        run(**bad)


def test_limits():
    r = run(pressureKPa=1e6, segments=[seg(0.001, 0), seg(1e6, 180)], radiusUM=1e4)
    assert len(encode(r)) < 262144
    with pytest.raises(InterruptedError):
        c.calculate(run()["request"], lambda: (_ for _ in ()).throw(InterruptedError))

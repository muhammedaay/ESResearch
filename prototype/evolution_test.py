import math
import numpy as np
import pytest
from morph import Invalid, encode
import evolution as e


def run(**kw):
    return e.calculate(e.preset() | dict(accept=True) | kw)


def test_reference():
    r = run()
    p = r["states"][-1]
    print(p)
    for key, v in dict(
        wetNM=983.6987808590293,
        dryEqNM=903.5826357366062,
        polymer=0.8437455329837475,
        speedMS=5.511588190320801,
        distanceM=0.04176323491934,
        remaining=0.01831563888873418,
    ).items():
        assert math.isclose(p[key], v, rel_tol=1e-12, abs_tol=1e-18)
    assert p["timeS"] == 0.02
    assert encode(r) == encode(run())
    assert e.handoff(r, 200)["values"]["d"] == pytest.approx(0.9035826357366062)
    assert e.handoff(r, 100)["id"] != e.handoff(r, 200)["id"]


@pytest.mark.parametrize(
    "kw",
    [
        {},
        dict(strainPerS=0),
        dict(lossPerS=0),
        dict(strainPerS=0, lossPerS=0),
        dict(fraction=1),
        dict(strainPerS=1e-14),
        dict(durationMS=0),
        dict(lossPerS=2000, strainPerS=2000),
    ],
)
def test_balance(kw):
    r = run(**kw)
    q = r["request"]
    initial = r["states"][0]
    assert initial["timeS"] == initial["distanceM"] == 0 and initial[
        "wetNM"
    ] == pytest.approx(10000)
    if q["durationMS"] == 0:
        assert len(r["states"]) == 1
    prior = initial
    for p in r["states"]:
        assert p["wetM"] <= prior["wetM"] and p["dryEqM"] <= prior["dryEqM"]
        assert math.isclose(
            p["wetM"] ** 2 * p["polymer"], p["dryEqM"] ** 2, rel_tol=1e-12
        )
        assert math.isclose(
            p["polymer"] * p["volumeRatio"], q["fraction"], rel_tol=1e-12
        )
        assert math.isclose(
            p["polymerFluxM3S"], r["feedM3S"] * q["fraction"], rel_tol=1e-12
        )
        assert math.isclose(
            p["speedMS"], 0.5 + q["strainPerS"] * p["distanceM"], rel_tol=1e-12
        )
        if q["fraction"] == 1:
            assert p["remaining"] is None and p["solvent"] == 0
        else:
            assert p["remaining"] > 0 and p["solvent"] > 0
        if not q["strainPerS"]:
            assert p["distanceM"] == 0.5 * p["timeS"]
        if not q["lossPerS"]:
            assert p["polymer"] == q["fraction"]
        prior = p


def test_midpoint():
    target = run()["states"][-1]
    errors = []

    def rate(w):
        return np.array([120 * w[0], -200 * w[1], 0.5 * w[0]])

    for n in (128, 256, 512):
        w = np.array([1.0, 0.91, 0.0])
        h = 0.02 / n
        for _ in range(n):
            w += h * rate(w + 0.5 * h * rate(w))
        y = [10_000 * math.sqrt((0.09 + w[1]) / w[0]), 3000 / math.sqrt(w[0]), w[2]]
        errors.append(
            np.abs(
                1 - np.array(y) / [target[k] for k in ("wetNM", "dryEqNM", "distanceM")]
            )
        )
    orders = np.log2(np.array(errors[:-1]) / errors[1:])
    print("Midpoint errors, orders", errors, orders)
    assert np.all((orders > 1.8) & (orders < 2.2))


@pytest.mark.parametrize(
    "bad",
    [
        dict(accept=False),
        dict(durationMS=-1),
        dict(fraction=0),
        dict(fraction=1.1),
        dict(diameterUM=float("nan")),
        dict(speedMS=0),
        dict(strainPerS=True),
        dict(lossPerS=2001),
        dict(samples=502),
        dict(samples=2),
        dict(rpm=5),
    ],
)
def test_refuse(bad):
    with pytest.raises(Invalid):
        run(**bad)


def test_cancel():
    with pytest.raises(InterruptedError):
        e.calculate(run()["request"], lambda: (_ for _ in ()).throw(InterruptedError))

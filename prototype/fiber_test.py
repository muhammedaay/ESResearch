from copy import deepcopy
import math
import pytest
import fiber as f
from morph import Invalid, sha, encode


def applied(route="mass", **changes):
    q = f.preset(route) | dict(accept=True)
    for k, v in changes.items():
        q["inputs"][k]["value"] = v
    return q


def test_oracles():
    a = f.calculate(applied())
    b = f.calculate(applied("wet"))
    print(a["dryNM"], a["fluxKgS"], b["dryUM"])
    assert math.isclose(a["dryNM"], 1716.774231214, rel_tol=1e-12)
    assert math.isclose(
        math.pi * 0.25 * (a["dryNM"] * 1e-9) ** 2 * 1200 * 10,
        1e-6 * 100 / 3600,
        rel_tol=1e-12,
    )
    assert math.isclose(b["dryUM"], 0.6, rel_tol=1e-12)
    assert f.calculate(applied("wet", fraction=1))["dryUM"] == 2
    for data in (a, b):
        h = f.handoff(data)
        assert h["id"] == sha(encode(data)) + ":0" and h["values"] == {
            "d": data["dryUM"]
        }


@pytest.mark.parametrize(
    "key,factor,ratio",
    [
        ("flow", 2, 2**0.5),
        ("solids", 2, 2**0.5),
        ("density", 4, 0.5),
        ("speed", 4, 0.5),
        ("fraction", 4, 2),
        ("wet", 3, 3),
    ],
)
def test_scaling(key, factor, ratio):
    q = applied("wet" if key in ("wet", "fraction") else "mass") | dict(axis=key)
    a = f.calculate(q)
    q = deepcopy(q)
    q["inputs"][key]["value"] *= factor
    assert math.isclose(f.calculate(q)["dryNM"] / a["dryNM"], ratio, rel_tol=1e-12)
    for x, y in a["sweep"]:
        assert math.isclose(
            y / a["dryNM"],
            (x / a["request"]["inputs"][key]["value"]) ** a["elasticities"][key],
            rel_tol=1e-12,
        )


@pytest.mark.parametrize(
    "route,units",
    [
        ("wet", [(2000, "nm"), (9, "vol%")]),
        (
            "mass",
            [(1000 / 60, "µL/min"), (0.1, "g/mL"), (1.2, "g/cm³"), (1000, "cm/s")],
        ),
    ],
)
def test_conversion(route, units):
    q = applied(route)
    d = f.calculate(q)["dryNM"]
    for key, (v, u) in zip(q["inputs"], units):
        q["inputs"][key] = dict(unit=u, value=v)
    assert math.isclose(f.calculate(q)["dryNM"], d, rel_tol=1e-12)


@pytest.mark.parametrize(
    "q",
    [
        applied(flow=0),
        applied(speed=-1),
        applied(solids=0),
        applied(density=1e299),
        applied("wet", fraction=1.01),
        applied("wet", fraction=0),
        applied("wet", wet=None),
        f.preset("mass"),
        applied() | dict(route="terminal"),
        applied() | dict(rpm=100),
    ],
)
def test_domain(q):
    with pytest.raises(Invalid):
        f.calculate(q)


def test_no_shortcuts():
    q = applied("wet")
    q["inputs"]["fraction"]["unit"] = "wt%"
    with pytest.raises(Invalid):
        f.calculate(q)
    q = applied()
    del q["inputs"]["speed"]
    with pytest.raises(Invalid):
        f.calculate(q)
    with pytest.raises(Invalid):
        f.handoff(dict(schema="wet"))

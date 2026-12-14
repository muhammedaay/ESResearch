import numpy as np
import pytest
import hydraulic as h
import morph


def sample():
    q = morph.preset() | dict(width=6, depth=5, h=0.5)
    q["layers"][0].update(thickness=4)
    return q


@pytest.fixture
def source():
    return h.freeze(morph.generate(sample()))


def go(source, **p):
    return h.solve(
        source, h.preset() | dict(source=source[0]["manifestSHA256"], accept=True) | p
    )


@pytest.mark.parametrize("axis", list("XYZ"))
def test_fields(source, axis):
    info, s = source
    r, data = go(source, axis=axis, reverse=True, refine=True)
    a = r["base"]
    print(
        axis,
        info["maskSHA256"],
        a["kM2"],
        "refined",
        r["refined"]["kM2"],
        r["reciprocity"],
        a["diagnostics"],
    )
    assert a["kM2"] > 0 and r["reciprocity"]["velocityRelative"] < 1e-8
    assert abs(r["reverse"]["flowM3S"] / a["flowM3S"] + 1) < 1e-8
    assert (
        r["refined"]["maskSHA256"]
        == morph.generate(sample() | dict(h=0.25))[0]["metrics"]["maskSHA256"]
    )
    assert h.diffusion.validate(s) == info and all(
        not v.flags.writeable for v in data.values()
    )
    assert a["reBound"] is None
    for j, k in enumerate("ZYX"):
        shape = info["shapeZYX"].copy()
        shape[j] += 1
        assert list(data[k].shape) == shape
    assert np.array_equal(data["labels"] == 0, s[1])
    for i, plane in enumerate(["XY", "XZ", "YZ"]):
        d = h.section(r, data, plane, 1)
        assert d["labels"] == np.take(data["labels"], 1, axis=i).ravel().tolist()
        for j, k in enumerate("ZYX"):
            b, c = h.mac.PAIRS[j]
            assert (
                d["values"][k]
                == np.take((data[k][b] + data[k][c]) / 2, 1, axis=i).ravel().tolist()
            )
        assert max(map(abs, d["values"]["divergence"])) < 1e-5
        assert len(morph.encode(d)) < 4 * 1024**2
    assert r["fields"] == h.fingerprint(data)


@pytest.mark.parametrize(
    "p",
    [
        dict(axis="XY"),
        dict(accept=1),
        dict(densityKgM3=0),
        dict(viscosityPaS=-1),
        dict(dropPa=True),
        dict(offsetPa=1e8),
        dict(dropPa=float("inf")),
        dict(viscosityPaS=float("nan")),
        dict(reverse=1),
        dict(refine="1"),
        dict(path="/"),
        dict(schema="x"),
    ],
)
def test_invalid(source, p):
    with pytest.raises(morph.Invalid):
        go(source, **p)


def test_refusals(source, monkeypatch):
    for shape in [(64, 64, 64), (65, 2, 2)]:
        with pytest.raises(morph.Invalid):
            h.budget(shape)
    original = morph.generate(morph.preset())
    with pytest.raises(morph.Invalid):
        go(h.freeze(original), refine=True)
    with pytest.raises(morph.Invalid):
        h.freeze(({}, np.empty((64, 64, 64), bool), []))
    monkeypatch.setattr(h.time, "monotonic", iter([0, 26]).__next__)
    with pytest.raises(morph.Invalid, match="25 seconds"):
        go(source)


def test_zero(source):
    r, data = go(source, dropPa=0, densityKgM3=998.0, reverse=True)
    assert r["base"]["kM2"] is None and r["base"]["flowM3S"] == 0
    assert r["base"]["reBound"] == 0 and r["base"]["diagnostics"]["iterations"] == 0
    assert all(not data[k].any() for k in "XYZ")
    for p, i in [("XY", True), ("YX", 0), ("XY", -1), ("XZ", 200)]:
        with pytest.raises(morph.Invalid):
            h.section(r, data, p, i)


def test_source_and_regime(source):
    r, _ = go(source, densityKgM3=1000, dropPa=1e6)
    assert r["base"]["reBound"] > 0.1
    source[1][0]["rng"] = "changed"
    with pytest.raises(morph.Invalid):
        go(source)

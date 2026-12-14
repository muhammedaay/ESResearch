import base64
import numpy as np
import pytest
import diffusion as d
import morph

q = d.preset() | dict(accept=True)


def run(a, h=1, **kw):
    return d.lattice(a, h, q | kw)


def array(r, key="concentrationF64LE"):
    return np.frombuffer(
        base64.b64decode(r[key]), "<f8" if key.startswith("con") else "u1"
    ).reshape(r["shapeZYX"])


@pytest.mark.parametrize("axis", list("XYZ"))
@pytest.mark.parametrize("shape", [(1, 1, 1), (7, 3, 5), (1, 4, 5)])
def test_linear(axis, shape):
    a = np.zeros(shape, bool)
    r = run(a, axis=axis, high=7, low=3)
    n = shape["ZYX".index(axis)]
    c = np.moveaxis(array(r), "ZYX".index(axis), 0)
    assert np.max(abs(c - (7 - 4 * (np.arange(n) + 0.5) / n)[:, None, None])) < 1e-12
    assert r["factor"] == pytest.approx(1, rel=1e-12)
    assert r["trueResidual"] <= 1e-10 and r["relativeMismatch"] <= 1e-7


def test_open_area():
    a = np.ones((6, 4, 4), bool)
    a[:, 1:3, 1:3] = 0
    r = run(a)
    assert abs(r["factor"] - 0.25) < 1e-12 and abs(r["tau"] - 1) < 1e-12
    b = run(a, 2, d0=3e-9, low=10, high=12)
    assert b["factor"] == r["factor"]
    assert b["minFaceMolS"] == pytest.approx(
        12 * r["minFaceMolS"], abs=1e-28, rel=1e-12
    )
    assert b["effectiveM2S"] == pytest.approx(3 * r["effectiveM2S"], abs=1e-22)
    a[3] = True
    assert run(a)["factor"] == 0


def test_isolated_and_diagonal():
    a = np.ones((3, 3, 3), bool)
    for i in range(3):
        a[i, i, i] = False
    for b in [a, np.ones_like(a)]:
        r = run(b)
        assert r["factor"] == r["maxFaceMolS"] == 0 and r["tau"] is None
        assert np.isnan(array(r)[b]).all()
    r = run(a)
    assert r["components"] == dict(isolated=1, minOnly=1, maxOnly=1, spanning=0)
    assert (
        array(r)[0, 0, 0] == 1
        and array(r)[2, 2, 2] == 0
        and np.isnan(array(r)[1, 1, 1])
    )
    assert array(run(a, reverse=True))[0, 0, 0] == 0
    a[:, 0, 2] = False
    r = run(a)
    assert r["spanningPerTotal"] == 1 / 9 and r["tau"] == pytest.approx(2)


def test_obstacle():
    a = np.zeros((6, 4, 4), bool)
    a[2:4, 1:3, 1:3] = True
    r = run(a)
    print("obstacle", r["factor"], r["trueResidual"], r["relativeMismatch"])
    assert abs(r["factor"] - 0.8330840722145) < 1e-9
    with pytest.raises(morph.Invalid):
        d.pcg(~a, morph.noop, 0)
    a[4, 2, 1] = True
    r = run(a)
    s = run(a, reverse=True)
    assert r["factor"] == s["factor"] and r["minFaceMolS"] == -s["minFaceMolS"]
    assert np.nanmax(abs(array(r) + array(s) - 1)) < 1e-12
    for t in (run(a[::-1]), run(a.transpose(1, 2, 0), axis="X")):
        assert abs(t["factor"] - r["factor"]) < 1e-10
    assert (
        r["factor"] <= r["porosity"]
        and max(abs(f["rateMolS"] / r["maxFaceMolS"] - 1) for f in r["faces"]) < 1e-7
    )


@pytest.fixture
def source():
    return d.freeze(morph.generate(morph.preset() | dict(h=0.5)))


def test_compare(source):
    r = d.solve(source, q | dict(source=source[0]["manifestSHA256"], compare=True))
    full = morph.generate(morph.preset())
    assert r["refined"]["maskSHA256"] == full[0]["metrics"]["maskSHA256"]
    assert not source[1][1].flags.writeable
    for m in [r["base"], r["refined"]]:
        print(
            m["pitchUM"],
            m["maskSHA256"],
            m["factor"],
            m["iterations"],
            m["trueResidual"],
            m["relativeMismatch"],
        )
        assert m["trueResidual"] <= 1e-10 and m["relativeMismatch"] <= 1e-7
    assert r["base"]["factor"] != r["refined"]["factor"]
    with pytest.raises(morph.Invalid):
        d.solve(
            d.freeze(full),
            q | dict(source=d.validate(full)["manifestSHA256"], compare=True),
        )


@pytest.mark.parametrize(
    "key", ["shape", "digest", "units", "pitch", "mask", "request", "marks"]
)
def test_binding(source, key):
    info, (m, a, g) = source
    if key == "shape":
        m["metrics"]["shape"].reverse()
    if key == "digest":
        info["manifestSHA256"] = "0" * 64
    if key == "units":
        m["units"] = "mm"
    if key == "pitch":
        m["metrics"]["h"] *= 2
    if key == "mask":
        a.flags.writeable = True
        a[0, 0, 0] = ~a[0, 0, 0]
    if key == "request":
        m["request"]["seed"] += 1
    if key == "marks":
        g[0].r.flags.writeable = True
        g[0].r[0] *= 2
    with pytest.raises(morph.Invalid):
        d.solve(source, q | dict(source=info["manifestSHA256"]))


@pytest.mark.parametrize(
    "change",
    [
        dict(d0=True),
        dict(low=2),
        dict(axis="A"),
        dict(reverse=1),
        dict(high=float("nan")),
        dict(path="/"),
        dict(accept=False),
    ],
)
def test_inputs(source, change):
    with pytest.raises(morph.Invalid):
        d.solve(source, q | dict(source=source[0]["manifestSHA256"]) | change)


def test_limits(source, monkeypatch):
    for shape in [(128, 128, 17), (129, 1, 1)]:
        with pytest.raises(morph.Invalid):
            d.budget(shape)

    def cancel():
        raise InterruptedError

    with pytest.raises(InterruptedError):
        d.components(source[1][1], cancel)
    with pytest.raises(InterruptedError):
        d.pcg(np.ones((2, 2, 2), bool), cancel)
    monkeypatch.setattr(d.time, "monotonic", iter([0, 26]).__next__)
    with pytest.raises(morph.Invalid, match="25 s"):
        d.solve(source, q)

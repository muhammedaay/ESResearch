"""Phase 05A. Synthetic geometry fixtures only."""

import itertools, math
from copy import deepcopy
import numpy as np
import pytest
import morph as m


def grains(rows):
    a, b, r = zip(*rows)
    return m.Grains(np.array(a, float), np.array(b, float), np.array(r, float), {})


def test_analytic():
    assert m.volume(1, 10) == pytest.approx(8 * math.pi / 3)
    q = m.preset()
    t = m.grid(q)[1][0]
    assert t["rate"] == pytest.approx(0.026635799408052357, rel=1e-13)
    assert t["pad"] == 5.5 and t["expected"] == pytest.approx(27 * 27 * 19 * t["rate"])
    q["layers"][0].update(mode="intensity", value=t["rate"])
    assert m.grid(q)[1][0]["target"] == pytest.approx(0.8)


def test_joint():
    q = m.preset()
    q["layers"][0]["marks"] = [
        dict(d=1, length=4, weight=0.75),
        dict(d=2, length=8, weight=0.25),
    ]
    t = m.generate(q)[0]["metrics"]["layers"][0]
    assert t["meanGrainVolume"] == pytest.approx(
        0.75 * (math.pi + math.pi / 6) + 0.25 * (8 * math.pi + 4 * math.pi / 3)
    )
    assert sum(x["intersecting"] for x in t["realizedMarks"]) == t["intersecting"]


def test_caps_and_overlap():
    row = ((1.5, 1.5, 1.5), (3.5, 1.5, 1.5), 1.0)
    a, n = m.raster([5, 3, 3], 1, grains([row]))
    assert a.sum() == 17 and a[1, 1].all() and n == 1
    b, n = m.raster([5, 3, 3], 1, grains([row, row]))
    assert np.array_equal(a, b) and n == 2
    with pytest.raises(m.Invalid):
        m.raster([1, 1, 1], 1, grains([((0, 0, 0), (0, 0, 0), 1)]))


def test_clip():
    g = grains(
        [
            ((-1, 1, 2), (4, 1, 2), 0.2),
            ((-2, -0.9, 2), (2, -0.9, 2), 1),
            ((-1, -1, 0), (-1, -1, 3), 1),
            ((-2, 2, 1), (-1, 2, 1), 1),
            ((0, 0, 0), (4, 4, 4), 0.1),
        ]
    )
    hit, length = m.intersections(g.a, g.b, g.r, np.array([3.0, 3.0, 3.0]))
    assert hit.tolist() == [True, True, False, True, True]
    np.testing.assert_allclose(length, [3, 0, 0, 0, math.sqrt(27)])
    assert not m.intersections(
        np.zeros((0, 3)), np.zeros((0, 3)), np.zeros(0), np.ones(3)
    )[0].size


def test_brute():
    # All-cell independent oracle uses perpendicular cross product and endpoint halfspaces.
    rng = np.random.default_rng(1)
    shape = (10, 7, 6)
    for i in range(12):
        a, b = rng.uniform(-1, 4, (2, 3))
        r = rng.uniform(0.2, 1.4)
        axis = (b - a) / np.linalg.norm(b - a)
        expected = np.zeros(shape[::-1], bool)
        for idx in np.ndindex(expected.shape):
            p = (np.array(idx[::-1]) + 0.5) * 0.4
            dist = (
                np.linalg.norm(p - a)
                if (p - a) @ axis < 0
                else np.linalg.norm(p - b)
                if (p - b) @ axis > 0
                else np.linalg.norm(np.cross(p - a, axis))
            )
            expected[idx] = dist <= r
        result, hits = m.raster(shape, 0.4, grains([(a, b, r)]))
        assert np.array_equal(result, expected) and hits == int(expected.any())
        hit, _ = m.intersections(
            np.array([a]), np.array([b]), np.array([r]), np.array(shape) * 0.4
        )
        assert hit[0] or not expected.any()


def test_slab_units_and_replay():
    q = m.preset("bilayer")
    q["layers"][0]["density"] = 1200
    original = deepcopy(q)
    a, mask, g = m.generate(q)
    assert original == q and mask.shape == (32, 64, 64) and not mask.flags.writeable
    assert a == m.generate(q)[0]
    t = a["metrics"]["layers"][0]
    assert t["mass"]["kg"] == pytest.approx(1200 * t["solidVolume"] * 1e-18, rel=1e-12)
    assert t["mass"]["scenarioM07ThicknessM"] == pytest.approx(4e-6, rel=1e-12)
    assert a["metrics"]["layers"][1]["mass"] is None
    assert np.array_equal(mask[:16], m.generate(q | dict(layers=q["layers"][:1]))[1])
    q.update(unit="nm", h=250, depth=16000, width=16000)
    for layer in q["layers"]:
        layer["thickness"] *= 1000
        for mark in layer["marks"]:
            mark["length"] *= 1000
            mark["d"] *= 1000
    assert np.array_equal(mask, m.generate(q)[1])
    assert np.array_equal(
        mask.ravel(),
        np.unpackbits(np.frombuffer(m.bits(mask), np.uint8), bitorder="little"),
    )
    assert np.allclose(a["metrics"]["depthVoid"], 1 - mask.mean(axis=(1, 2)))


def test_no_hits_and_solid():
    q = m.preset()
    q["layers"][0]["value"] = 1 - 1e-9
    assert m.generate(q)[0]["metrics"]["layers"][0]["state"] == "empty"
    h, t = m.grid(q)
    g = grains([((1, 1, 1), (2, 2, 2), 100)])
    assert m.measure(q, h, t, [g])[1]["layers"][0]["state"] == "all solid"


@pytest.mark.parametrize(
    "kind,expected",
    [("planar", [0.5, 0.5, 0]), ("isotropic", [1 / 3] * 3), ("aligned", [1, 0, 0])],
)
def test_directions(kind, expected):
    d = m.directions(
        dict(orientation=kind, angle=0, spread=0), 100000, np.random.default_rng(491)
    )
    o = m.orient(d)
    a = np.array(o["tensor"])
    np.testing.assert_allclose(np.linalg.norm(d, axis=1), 1, atol=1e-13)
    assert sum(o["histogram"]) == 100000 and np.trace(a) == pytest.approx(1)
    assert np.linalg.eigvalsh(a).min() >= -1e-14
    np.testing.assert_allclose(a, a.T, atol=1e-14)
    np.testing.assert_allclose(a, m.orient(-d)["tensor"], atol=1e-14)
    np.testing.assert_allclose(a, np.diag(expected), atol=0.01, rtol=0)
    assert m.orient(d[:0])["tensor"] is None


def test_finite_ensemble():
    v = np.array(
        [
            m.generate(m.preset() | dict(seed=i, h=0.5))[0]["metrics"]["void"]
            for i in range(1000, 1128)
        ]
    )
    se = v.std(ddof=1) / math.sqrt(128)
    assert se > 0 and abs(v.mean() - 0.8) <= 5 * se + 1e-12


def test_comparison():
    snapshot = m.generate(m.preset())
    a = m.compare(snapshot, "resolution")["rows"]
    assert a[0]["grains"] == a[1]["grains"] and a[0]["mask"] != a[1]["mask"]
    assert (
        a[1]["mask"]
        == m.generate(m.preset() | dict(h=0.125))[0]["metrics"]["maskSHA256"]
    )
    s = m.compare(snapshot, "seeds")
    assert len(set(v["mask"] for v in s["rows"])) == 5 and s["sd"] > 0


def test_six_faces():
    a = np.ones((3, 4, 5), bool)
    assert m.topology(a)["fractionXYZ"] is None
    assert m.topology(~a)["fractionXYZ"] == [1, 1, 1]
    a[0, 0, 0] = a[1, 1, 1] = a[2, 2, 2] = False
    assert m.topology(a)["components"] == 3 and m.topology(a)["fractionXYZ"] == [
        0,
        0,
        0,
    ]
    a[:, 1, 1] = False
    assert m.topology(a)["fractionXYZ"] == [0, 0, 0.6]
    a[1, 1, 1] = True
    assert m.topology(a)["fractionXYZ"] == [0, 0, 0]


@pytest.mark.parametrize(
    "update",
    [
        dict(h=0.125, width=30, depth=30),
        dict(seed=True),
        dict(seed=-1),
        dict(unit="m"),
        dict(width=16.1),
        dict(h=1),
        dict(h=0),
        dict(seed=1.2),
        dict(width=float("inf")),
        dict(h=float("nan")),
        dict(layers=[]),
        dict(path="/tmp"),
    ],
)
def test_guards(update):
    with pytest.raises(m.Invalid):
        m.generate(m.preset() | update)


@pytest.mark.parametrize(
    "bad",
    [
        dict(value=0),
        dict(value=1),
        dict(mode="intensity", value=9),
        dict(density=-1),
        dict(orientation="rpm"),
        dict(voltage=50),
        dict(mark="wet"),
        dict(marks=[dict(d=0.1, length=10, weight=1)]),
        dict(marks=[dict(d=1, length=10, weight=0.5)]),
        dict(label="../drop"),
    ],
)
def test_bad_layer(bad):
    q = m.preset()
    q["layers"][0].update(bad)
    with pytest.raises(m.Invalid):
        m.generate(q)


def test_cancel_and_actual_count(monkeypatch):
    def stop():
        raise TimeoutError

    with pytest.raises(TimeoutError):
        m.generate(m.preset(), stop)
    with pytest.raises(TimeoutError):
        m.topology(np.zeros((3, 4, 5), bool), stop)
    monkeypatch.setitem(m.LIMITS, "grains", 1)
    with pytest.raises(m.Invalid, match="Poisson count"):
        m.generate(m.preset())
    monkeypatch.setitem(m.LIMITS, "grains", 20000)
    monkeypatch.setitem(m.LIMITS, "localCells", 1)
    with pytest.raises(m.Invalid, match="work limit"):
        m.generate(m.preset())


def test_copy():
    import g2

    w = g2.example("PET", "teaching")
    raw = m.encode(w)
    a = m.source_profile(w, "G1")[0]
    assert a["id"] == w["digest"] + ":0" and set(a["values"]) == {
        "thickness",
        "value",
        "density",
    }
    assert a["values"]["thickness"] == pytest.approx(27) and a["values"][
        "value"
    ] == pytest.approx(0.84)
    s = dict(
        scenario=dict(layers=[g2.layer_for(w)]),
        digest="a" * 64,
        sources={w["digest"]: w},
    )
    b = m.source_profile(s, "G2")[0]
    assert a["values"] == b["values"] and m.encode(w) == raw
    assert "marks" not in b and "orientation" not in b


import io, json, zipfile, base64, threading, time
from xml.etree import ElementTree
from cal_test import post
import morph_api as ma
import morph_export as exporter


def test_faces_and_slices(monkeypatch):
    s = m.generate(m.preset("bilayer"))
    result = exporter.viewer(s)
    volume = s[1]
    labels = exporter.labels(s)
    assert np.array_equal(volume, labels > 0)
    for i, name in enumerate(("XY", "XZ", "YZ")):
        assert np.array_equal(np.take(labels, 3, axis=i), exporter.section(s, name, 3))
        assert ElementTree.fromstring(exporter.svg(s, name, 3)).tag.endswith("svg")
    with pytest.raises(m.Invalid):
        exporter.section(s, "XY", -1)
    assert base64.b64decode(result["mask"]) == m.bits(volume)
    for i, buf in enumerate(result["faces"]):
        coords = (
            np.frombuffer(base64.b64decode(buf), dtype="u1").reshape(-1, 4).astype(int)
        )
        assert len(coords) == result["faceCounts"][i] > 0
        z, y, x = volume.shape
        steps = np.array(
            [[-1, 0, 0], [1, 0, 0], [0, -1, 0], [0, 1, 0], [0, 0, -1], [0, 0, 1]]
        )
        xp, yp, zp = (coords[:, :3] + steps[coords[:, 3]] + 1).T
        assert (labels[coords[:, 2], coords[:, 1], coords[:, 0]] == i + 1).all()
        assert (np.pad(labels, 1)[zp, yp, xp] != i + 1).all()
    monkeypatch.setitem(m.LIMITS, "faces", 1000)
    limited = exporter.viewer(s)
    assert (
        limited["stride"] > 1
        and sum(len(base64.b64decode(v)) for v in limited["faces"]) <= 4000
    )
    assert limited["mask"] == result["mask"]


def test_volatile(post):
    def op(action, key="", status=200, **payload):
        args = dict(action=action)
        if key:
            args.update(key=key, payload=payload)
        return post(args, "morphology", status)

    post({}, "morphology", 401, Authorization="Bearer forged")
    post({}, "morphology", 403, Origin="null")
    post({}, "morphology", 403, method="GET")
    post(dict(text="x" * 66000), "morphology", 413)
    op("catalog")
    key = op("start")["key"]
    export = dict(format="zip", plane="XY", index=0)
    op("export", key, 422, **export)
    result = op("generate", key, **m.preset())
    op("generate", key, 422, **m.preset())
    op("export", key, 422, path="PRIVATE_HINT")
    op("compare", key, 422, kind="unbounded")
    for name in ["resolution", "seeds"]:
        assert op("compare", key, kind=name)["kind"] == name
    raw = op("export", key, **export)
    assert raw == op("export", key, **export)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assert z.testzip() is None
        for line in z.read("SHA256SUMS").decode().splitlines():
            h, name = line.split("  ")
            assert m.sha(z.read(name)) == h
        obj = json.loads(z.read("manifest.json"))
        assert m.sha(m.encode(obj["payload"])) == obj["sha256"]
        assert obj["payload"]["result"] == result["manifest"]
        assert len(obj["payload"]["comparisons"]) == 2
        assert (
            m.sha(z.read("solid.bits")) == result["manifest"]["metrics"]["maskSHA256"]
        )
    op("cancel", key)
    op("export", key, 422, **export)
    assert not post({}, "history")["rows"]
    for extra in [dict(source="0" * 64 + ":0"), dict(source="PRIVATE_HINT")]:
        q = m.preset()
        q["layers"][0].update(extra)
        op("generate", op("start")["key"], 422, **q)


def test_expiry():
    s = ma.Session(ttl=0.12)
    key = s.run(dict(action="start"))["key"]
    s.run(dict(action="generate", key=key, payload=m.preset()))
    time.sleep(0.19)
    assert s.snapshot is None and s.key is None and not s.comparisons
    with pytest.raises(m.Invalid):
        s.run(dict(action="compare", payload=dict(kind="seeds"), key=key))


def test_superseded(monkeypatch):
    s = ma.Session()
    key = s.run(dict(action="start"))["key"]
    ready = threading.Event()
    release = threading.Event()
    done = []
    real = m.generate

    def slow(q, tick):
        result = real(q, tick)
        ready.set()
        release.wait(3)
        return result

    monkeypatch.setattr(m, "generate", slow)

    def worker():
        with pytest.raises(m.Invalid):
            s.run(dict(action="generate", key=key, payload=m.preset()))
        done.append(True)

    job = threading.Thread(target=worker)
    job.start()
    assert ready.wait(2)
    replacement = s.run(dict(action="start"))["key"]
    release.set()
    job.join(3)
    assert s.key == replacement and s.snapshot is None and done
    s.clear(shutdown=True)
    with pytest.raises(m.Invalid):
        s.run(dict(action="start"))


def test_source_origin_and_timeout(monkeypatch):
    import g2

    s = ma.Session()
    w = g2.example("PS", "teaching")
    s.remember("G1", w)
    src = s.run(dict(action="catalog"))["sources"][0]
    q = m.preset()
    q["layers"][0].update(**src["values"], source=src["id"])
    data = s.run(
        dict(action="generate", key=s.run(dict(action="start"))["key"], payload=q)
    )
    assert data["manifest"]["copiedAssumptions"] == [src]
    monkeypatch.setitem(m.LIMITS, "seconds", 0)
    with pytest.raises(m.Invalid, match="deadline"):
        s.run(
            dict(action="generate", key=s.run(dict(action="start"))["key"], payload=q)
        )
    s.clear(shutdown=True)
    assert not s.sources


def test_reordering_keeps_local_geometry():
    q = m.preset("bilayer")
    first = m.generate(q)
    q = deepcopy(q)
    q["layers"].reverse()
    second = m.generate(q)
    assert np.array_equal(second[1], np.concatenate((first[1][16:], first[1][:16])))
    q["layers"][0]["stream"] = 0
    with pytest.raises(m.Invalid):
        m.generate(q)


def test_ensemble_total_budget(monkeypatch):
    snap = m.generate(m.preset())
    monkeypatch.setitem(m.LIMITS, "expected", 1000)
    with pytest.raises(m.Invalid, match="aggregate expected"):
        m.compare(snap, "seeds")
    monkeypatch.setitem(m.LIMITS, "expected", 16000)
    monkeypatch.setitem(m.LIMITS, "grains", 1000)
    with pytest.raises(m.Invalid, match="aggregate grain"):
        m.compare(snap, "seeds")

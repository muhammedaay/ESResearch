"""Fictional Phase 04 verification only."""

import math
import pytest
import cal_routes as c


def point(r):
    return {k: c.convert(k, f["value"], f["unit"]) for k, f in r["fields"].items()}


@pytest.mark.parametrize("r", c.ROUTES.values(), ids=c.ROUTES)
def test_coordinate(r):
    d = point(r)
    rec = c.record(r, d)
    out = rec["calculation"]["outputs"][r["model"]]
    assert out["model"]["version"] == ("1.1.0" if r["index"] in (1, 2) else "1.0.0")
    assert out["input_origins"] == ["assumed"] and out["input_verification"] == [
        "provisional"
    ]
    z = c.coordinate(r, d) * c.beta(r, d[r["parameter"]])
    assert (1 - z if r["index"] == 2 else z) == pytest.approx(out["value"], rel=1e-13)
    assert len(c.demo(r).splitlines()) == 4


def test_contract():
    assert len(c.ROUTES) == 7 and len({r["model"] for r in c.ROUTES.values()}) == 4
    assert c.cosine(math.pi / 2) == 0
    with pytest.raises(ValueError):
        c.convert("throat_radius", 1, "kg")
    with pytest.raises(ValueError):
        c.record(c.ROUTES["angle"], dict(point(c.ROUTES["angle"]), throat_diameter=1))


import cal_math as m
import csv
import numpy as np


def rows(r, hold=False):
    data = []
    for row in csv.DictReader(c.demo(r, hold).splitlines()):
        d = {}
        for key, v in list(row.items())[:-2]:
            k, u = key[:-1].split("[")
            d[k] = c.convert(r["target"] if "target" in k else k, v, u)
        data.append(dict(y=d.pop("target"), u=d.pop("u_target"), d=d))
    return data


def plan(method="OLS", **kw):
    return (
        dict(
            method=method, bounds=dict(low=None, high=None), covariance=None, infer=True
        )
        | kw
    )


@pytest.mark.parametrize("r", c.ROUTES.values(), ids=c.ROUTES)
@pytest.mark.parametrize("method", ["OLS", "WLS", "GLS"])
def test_recovery(r, method):
    t = rows(r)
    if method == "GLS":
        for a in t:
            a["common"] = a["u"] / 3
    f = m.fit(r, t, plan(method))
    assert f["estimate"] == pytest.approx(point(r)[r["parameter"]], rel=1e-12)
    assert all(
        v == pytest.approx(a["y"], rel=1e-12) for a, v in zip(t, f["predictions"])
    )
    assert len(f["records"]) == len(t) and f["uncertainty"] is not None
    if method != "OLS":
        b = f["beta"]
        delta = abs(b) * 1e-5
        derivative = abs(
            m.inverse(r["id"], b + delta) - m.inverse(r["id"], b - delta)
        ) / (2 * delta)
        assert f["uncertainty"] == pytest.approx(derivative * f["slopeSD"], rel=1e-7)


@pytest.mark.parametrize("r", c.ROUTES.values(), ids=c.ROUTES)
def test_derivative(r):
    d = point(r)
    y = c.forward(r, d)
    for k, j in m.jac(r, d, y).items():
        h = d[k] * 1.0e-5
        assert j == pytest.approx(
            (c.forward(r, d | {k: d[k] + h}) - c.forward(r, d | {k: d[k] - h}))
            / (2 * h),
            rel=1e-7,
        )


def test_oracles():
    r = c.ROUTES["capture"]
    t = rows(r)
    for row, a in zip(t, [82, 156, 249]):
        row["y"] = a * 1.0e-6
    assert m.fit(r, t, plan())["estimate"] == pytest.approx(0.815)
    w = m.fit(r, t, plan("WLS"))
    assert w["estimate"] == pytest.approx(0.81) and w["uncertainty"] == pytest.approx(
        0.01154700538
    )
    for j, row in enumerate(t):
        row["common"] = 3.0e-6 * (j + 1)
    g = m.fit(r, t, plan("GLS"))
    assert g["estimate"] == pytest.approx(0.81) and g["uncertainty"] == pytest.approx(
        0.03214550253
    )
    assert g["residualCovariance"][0][1] == pytest.approx(18e-12, abs=1e-20)
    for row in t:
        del row["u"], row["common"]
    full = m.fit(r, t, plan("GLS", covariance=g["residualCovariance"]))
    assert full["estimate"] == pytest.approx(0.81)
    for C in [
        [[1, 2], [2, 1]],
        [[1, 1], [1, 1]],
        [[1e-25, 0], [1e-26, 1e-25]],
        [[0, 0], [0, 1]],
        [[1, float("inf")], [0, 1]],
    ]:
        with pytest.raises(ValueError):
            m.factor(C, 2)


def test_constraints():
    r = c.ROUTES["capture"]
    t = rows(r)
    f = m.fit(r, t, plan(bounds=dict(low=0, high=0.5)))
    assert (
        f["status"] == "boundary" and f["estimate"] == 0.5 and f["uncertainty"] is None
    )
    with pytest.raises(ValueError):
        m.fit(r, t, plan(bounds=dict(low=0, high=1.1)))
    assert m.fit(r, t[:1], plan())["status"] == "algebraic inverse"
    for a in t:
        a["d"]["feed_time"] = 0
    assert m.fit(r, t, plan())["status"] == "unidentifiable"
    r = c.ROUTES["radius"]
    t = rows(r)
    for a in t:
        a["y"] *= -1
    assert m.fit(r, t, plan())["status"] == "no finite estimate"
    for a in t:
        a["d"]["wall_angle"] = math.pi / 2
    assert m.fit(r, t, plan())["status"] == "unidentifiable"
    r = c.ROUTES["envelope"]
    t = rows(r)
    for a in t:
        a["y"] = 0
    f = m.fit(r, t, plan())
    assert min(f["predictions"]) >= 0 and f["status"] == "boundary"


def test_sign_ridges_and_endpoints():
    for k in ["porosity", "capture", "radius"]:
        r = c.ROUTES[k]
        d = point(r)
        for a, b in m.ridge(r, d)["xy"][::10]:
            if k == "porosity":
                assert (1 - a) * b == pytest.approx(300)
            elif k == "capture":
                assert a * b == pytest.approx(0.8)
            else:
                assert math.cos(b) / a == pytest.approx(
                    math.cos(d["wall_angle"]) / d["throat_radius"]
                )
    for v in (0, math.pi / 2, math.pi):
        d["wall_angle"] = v
        y = c.forward(r, d)
        assert (y < 0, y == 0, y > 0) == (v == 0, v == math.pi / 2, v == math.pi)
        if v != math.pi / 2:
            h = 1.0e-6 if not v else -1.0e-6
            assert (
                abs(
                    (c.forward(r, d | dict(wall_angle=v + h)) - y) / h
                    - m.jac(r, d, y)["wall_angle"]
                )
                < 0.01
            )


def simulation(key):
    r = c.ROUTES[key]
    return dict(
        values={
            k: dict(value=f["value"], unit=f["unit"]) for k, f in r["fields"].items()
        },
        axes=[dict(key=r["parameter"], low=-1, high=2)],
        uncertainty=None,
    )


@pytest.mark.parametrize("key", ["porosity", "angle"])
def test_singular_mc(key):
    r = c.ROUTES[key]
    q = simulation(key)
    p = r["parameter"]
    q["values"][p]["value"] = 0.999999 if key == "porosity" else 180
    q["uncertainty"] = dict(
        law="independent uniform",
        sd={k: 0 if k != p else 0.01 for k in r["fields"]},
        seed=971,
        draws=64,
        covariance=None,
    )
    o = m.explore(r, q)
    assert o["holes"] and 0.25 < o["uncertainty"]["invalid"] < 0.75
    if key == "porosity":
        assert any("singular" in a for a in o["warnings"])


def test_joint():
    r = c.ROUTES["capture"]
    q = simulation("capture")
    d = point(r)
    C = np.diag([v**2 * 1.0e-6 for v in d.values()])
    C[0, 1] = C[1, 0] = math.sqrt(C[0, 0] * C[1, 1]) * 0.5
    q["uncertainty"] = dict(
        law="joint normal", sd={}, seed=11, draws=512, covariance=C.tolist()
    )
    o = m.explore(r, q)["uncertainty"]
    assert o == m.explore(r, q)["uncertainty"]
    assert o["linear"] == pytest.approx(80e-6 * math.sqrt(5) * 0.001)
    assert o["sd"] == pytest.approx(o["linear"], rel=0.1)


import cal_session as cs
import threading, time, subprocess, sys, http.client, os, json, hashlib
from pathlib import Path
from urllib.parse import urlsplit


def choice(**kw):
    return (
        dict(
            method="WLS",
            bounds=dict(low=None, high=None),
            baseline=None,
            covariance=None,
            basis=True,
            independent=True,
            errors=True,
            scope="synthetic",
        )
        | kw
    )


def client(key="capture", ttl=900):
    s = cs.Session(ttl)
    token = s.run(dict(action="start", route=key))["token"]

    def act(a, **q):
        return s.run(dict(action=a, payload=q, token=token))

    return s, act


@pytest.mark.parametrize("r", c.ROUTES.values(), ids=c.ROUTES)
def test_flow(r):
    s, act = client(r["id"])
    data = act("preview", text="\ufeff" + c.demo(r).replace("\n", "\r\n"))
    assert not data["errors"] and data["groups"] == 3
    with pytest.raises(ValueError):
        act("fit")
    act("freeze", **choice())
    with pytest.raises(ValueError):
        act("preview", text=c.demo(r))
    with pytest.raises(ValueError):
        act("fit", holdout=c.demo(r, True))
    f = act("fit")
    assert (
        f["estimate"] == pytest.approx(point(r)[r["parameter"]]) and "records" not in f
    )
    act("cancel")
    assert not s.state
    with pytest.raises(ValueError):
        act("fit")


def test_parse():
    r = c.ROUTES["capture"]
    text = c.demo(r)
    for v in [
        "a,a\n1,2",
        '[{"x":1,"x":2}]',
        "[NaN]",
        text.replace("mL/h", "Pa"),
        text.replace("target[mg]", "target[unknown]"),
        text + "\n1,3",
        "x" * 40961,
        "/private/file.csv",
        text + "\n" + (text.splitlines()[1] + "\n") * 96,
    ]:
        with pytest.raises(ValueError):
            cs.preview(r, v)
    for v in ["true", "NaN", "1e-500", "1e500", "-1", "3_2", "", "1;0", "３"]:
        assert cs.preview(r, text.replace("100", v))["errors"]
    assert cs.preview(r, text.replace("train0", "=A1"))["errors"]
    a = list(csv.DictReader(text.splitlines()))
    assert cs.preview(r, json.dumps(a))["digest"] == cs.preview(r, text)["digest"]
    a[0]["target[mg]"] = False
    assert cs.preview(r, json.dumps(a))["errors"]


def test_unsupported():
    s, act = client()
    t = c.demo(c.ROUTES["capture"])
    for bad in [
        dict(basis=False),
        dict(independent=False),
        dict(method="EIV"),
        dict(method="robust"),
        dict(method="GLS"),
        dict(method="WLS", covariance=[[1]]),
    ]:
        act("preview", text=t)
        with pytest.raises(ValueError):
            act("freeze", **choice(**bad))
    for text in [
        t.replace("trainsrc1", "trainsrc0"),
        t.replace("train1", ""),
        t + "\n" + t.splitlines()[1],
        t.replace("train2", "trainsrc0"),
    ]:
        assert act("preview", text=text)["reasons"]
    assert act(
        "preview",
        text=t.replace(
            "target[mg],u_target[mg]", "lower[mg],upper[mg],lower_closed,upper_closed"
        )
        .replace(",train", ",true,false,train")
        .replace(",true,false,trainsrc", ",trainsrc"),
    )["errors"]
    act("preview", text=t.replace("u_target[mg]", "u_feed_flow[mL/h]"))
    with pytest.raises(ValueError):
        act("freeze", **choice())
    act(
        "preview",
        text=t.replace("source", "source,u_feed_time[s]")
        .replace("src0", "src0,1")
        .replace("src1", "src1,1")
        .replace("src2", "src2,1"),
    )
    assert not act("freeze", **choice())["plan"]["infer"]
    f = act("fit")
    assert f["uncertainty"] is None and f["residualCovariance"][0][0] > 4e-12
    s.clear()


def test_timeout_and_supersession(monkeypatch):
    s, a = client(ttl=0.05)
    time.sleep(0.12)
    assert not s.state and s.token is None
    with pytest.raises(ValueError):
        a("explore", **simulation("capture"))
    s, a = client()
    started = threading.Event()
    go = threading.Event()
    done = []

    def delayed(r, q, tick):
        started.set()
        go.wait(2)
        return {}

    monkeypatch.setattr(m, "explore", delayed)

    def job():
        with pytest.raises(ValueError):
            a("explore")
        done.append(True)

    thread = threading.Thread(target=job)
    thread.start()
    assert started.wait(2)
    a("cancel")
    go.set()
    thread.join(2)
    assert done and not s.state


@pytest.fixture
def post(tmp_path):
    proc = subprocess.Popen(
        [sys.executable, Path(__file__).with_name("server.py"), "--test-session"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=dict(os.environ, ES_HOME=str(tmp_path)),
    )
    try:
        url = urlsplit(proc.stdout.readline().decode().strip())
        assert url.hostname == "127.0.0.1"
        key = url.fragment

        def call(body, path="calibration", status=200, method="POST", **headers):
            conn = http.client.HTTPConnection(url.hostname, url.port, timeout=10)
            conn.request(
                method,
                "/api/" + path,
                json.dumps(body).encode(),
                {
                    "Origin": "http://" + url.netloc,
                    "Authorization": "Bearer " + key,
                    "Content-Type": "application/json",
                    **headers,
                },
            )
            res = conn.getresponse()
            raw = res.read()
            conn.close()
            assert res.status == status and b"PRIVATE_HINT" not in raw
            if status == 200:
                assert res.getheader("Cache-Control") == "no-store" and res.getheader(
                    "Content-Security-Policy"
                )
            if res.getheader("Content-Disposition"):
                assert (
                    res.getheader("X-Content-SHA256") == hashlib.sha256(raw).hexdigest()
                )
                return raw
            return json.loads(raw)

        key = call({}, "session")["session"]
        yield call
        call({}, "quit")
        assert proc.wait(timeout=8) == 0 and not list(tmp_path.rglob("*"))
        assert b"PRIVATE_HINT" not in proc.stderr.read() + proc.stdout.read()
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=8)


def test_private_http(post):
    post({}, status=401, Authorization="Bearer forged")
    post({}, status=403, method="GET")
    post({}, status=403, Origin="null")
    post(dict(text="X" * 65536), status=413)
    post({}, "session", 401)
    token = post(dict(action="start", route="capture"))["token"]
    post(
        dict(action="preview", token=token, payload=dict(text="PRIVATE_HINT")),
        status=422,
    )
    post(
        dict(action="preview", token=token, payload=dict(path="PRIVATE_HINT")),
        status=422,
    )
    post(dict(action="cancel", token=token, payload={}))
    post(dict(action="fit", token=token, payload={}), status=422)
    assert not post({}, "history")["rows"]


import io, zipfile
from copy import deepcopy


def setup(key="capture", **updates):
    s, a = client(key)
    r = c.ROUTES[key]
    a("preview", text=c.demo(r))
    a("freeze", **choice(**updates))
    a("fit")
    return r, s, a


@pytest.mark.parametrize("key", c.ROUTES)
def test_assess(key):
    r, s, a = setup(
        key, baseline=point(c.ROUTES[key])[c.ROUTES[key]["parameter"]] * 0.95
    )
    before = cs.digest(s.state["fit"])
    h = a("assess", text=a("example")["text"], independent=True)
    assert h["metrics"]["rmse"] < 1e-9 and h["baseline"]["rmse"] > h["metrics"]["rmse"]
    assert before == cs.digest(s.state["fit"])
    with pytest.raises(ValueError):
        a("assess", text=c.demo(r, True), independent=True)
    with pytest.raises(ValueError):
        a("freeze", **choice(method="OLS"))
    raw = a("export", format="json", consent=False).body.decode()
    assert a("reuse", text=raw, consent=True)["value"] == s.state["fit"]["estimate"]
    token = s.run(dict(action="start", route=key))["token"]

    def rerun(op, **q):
        return s.run(dict(action=op, payload=q, token=token))

    rerun("preview", text=c.demo(r))
    rerun("freeze", **choice(method="WLS"))
    rerun("fit")
    with pytest.raises(ValueError):
        rerun("assess", text=c.demo(r, True).replace("test", "alias"), independent=True)
    s.clear()


def test_leakage():
    for label in ["train0", "trainsrc0", ""]:
        r, s, a = setup()
        with pytest.raises(ValueError):
            a("assess", text=c.demo(r, True).replace("test1", label), independent=True)
        assert "holdout" not in s.state
        s.clear()
    r, s, a = setup()
    with pytest.raises(ValueError):
        a("assess", text=c.demo(r).replace("train", "alias"), independent=True)
    s.clear()
    r, s, a = setup()
    with pytest.raises(ValueError):
        a("assess", text=c.demo(r, True), independent=False)
    s.state["plan"]["method"] = "OLS"
    with pytest.raises(ValueError):
        a("assess", text=c.demo(r, True), independent=True)
    s.clear()


def test_intervals():
    r, s, a = setup()
    t = "feed_flow[mL/h],feed_time[h],feed_concentration[g/L],lower[mg],upper[mg],lower_closed,upper_closed,group,source\n4,1,100,310,330,false,true,G1,S1\n5,1,100,410,,true,false,G2,S2"
    data = cs.preview(r, t)
    with pytest.raises(ValueError):
        cs.freeze(r, data, choice())
    z = data["rows"][0]
    assert not cs.compatible(z["lower"], z) and cs.compatible(z["upper"], z)
    h = a("assess", text=t, independent=True)
    assert (
        h["interval"] and h["metrics"] == dict(compatible=1) and h["baseline"] is None
    )
    assert all("residual" not in row and "y" not in row for row in h["details"])
    s.clear()


def test_reimport_forgery():
    r, s, a = setup()
    raw = a("export", format="json", consent=False).body.decode()
    with pytest.raises(ValueError):
        a("reuse", text=raw, consent=False)
    with pytest.raises(ValueError):
        a("reuse", text=raw.replace("WLS", "OLS"), consent=True)
    for key, value in [
        ("unit", "m"),
        ("model", "M13.delta"),
        ("version", "1.9"),
        ("role", "observed"),
        ("path", "/path"),
        ("bounds", dict(low=-1, high=None)),
        ("result.estimate", 2),
        ("result.extra", 1),
        ("result.domain", [0, 3]),
        ("result.estimate", False),
    ]:
        obj = json.loads(raw)
        v = obj["payload"]
        if "." in key:
            key = key.split(".")[1]
            v = v["result"]
        v[key] = value
        obj["sha256"] = cs.digest(obj["payload"])
        with pytest.raises(ValueError):
            a("reuse", text=json.dumps(obj), consent=True)
    s.clear()


def test_downloads_http(post):
    r = c.ROUTES["capture"]
    token = post(dict(action="start", route="capture"))["token"]

    def act(action, status=200, **q):
        return post(dict(action=action, token=token, payload=q), status=status)

    act("assess", 422, text=c.demo(r, True), independent=True)
    act("preview", text=c.demo(r))
    act("freeze", **choice())
    act("fit")
    act("assess", text=c.demo(r, True), independent=True)
    raw = act("export", format="json", consent=False)
    obj = json.loads(raw)
    assert obj["sha256"] == cs.digest(obj["payload"])
    for hint in [
        b"train0",
        b"test0",
        b"feed_flow",
        b"residuals",
        b'"/',
        b"filename",
        b"target[",
        b"records",
        b"trainsrc",
    ]:
        assert hint not in raw
    for fmt, magic in [("zip", b"PK"), ("pdf", b"%PDF"), ("svg", b"<?xml")]:
        act("export", 422, format=fmt, consent=False)
        content = act("export", format=fmt, consent=True)
        assert content.startswith(magic)
        if fmt == "zip":
            with zipfile.ZipFile(io.BytesIO(content)) as z:
                assert z.read("artifact.json") == raw
                assert len(json.loads(z.read("fit.json"))["records"]) == 3
                assert len(json.loads(z.read("holdRecords.json"))) == 3
                assert b"train0" in z.read("training.json")
                assert (
                    cs.digest(json.loads(z.read("plan.json"))) == obj["payload"]["plan"]
                )
                for line in z.read("SHA256SUMS").decode().splitlines():
                    h, name = line.split("  ")
                    assert hashlib.sha256(z.read(name)).hexdigest() == h
    assert not post({}, "history")["rows"]
    act("cancel")
    act("export", 422, format="json", consent=False)


def test_shared_launcher_demo_exposure():
    s = cs.Session()
    for r in c.ROUTES.values():
        s.reserve(cs.preview(r, c.demo(r)))
        s.reserve(cs.preview(r, c.demo(r, True)), True)
        with pytest.raises(ValueError):
            s.reserve(cs.preview(r, c.demo(r, True)), True)


@pytest.mark.parametrize("theta", [0.0, math.pi])
def test_boundary_roundoff(theta):
    r = c.ROUTES["angle"]
    t = rows(r)
    for row in t:
        row["y"] = c.forward(r, dict(row["d"], wall_angle=theta))
    f = m.fit(r, t, plan("WLS"))
    assert "boundary" in f["status"] and f["uncertainty"] is None
    assert f["estimate"] == pytest.approx(theta, abs=3e-8)


def test_unit_alias_exposure():
    r = c.ROUTES["capture"]
    a = cs.preview(r, c.demo(r))["rows"][0]
    b = cs.preview(
        r, c.demo(r).replace("target[mg],", "target[g],").replace(",80,", ",0.08,")
    )["rows"][0]
    assert cs.identity(a) == cs.identity(b)

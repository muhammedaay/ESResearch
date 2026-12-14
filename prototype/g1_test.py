"""Regression gates for the process workspace. Synthetic fixtures only."""

import pytest
import g1
from esresearch.domain.contract import parse
from esresearch.models import MODELS
from registry import ROWS


def scenario(mode="teaching", full=True):
    return dict(
        version=g1.VERSION,
        id="SYN-flow",
        revision=1,
        synthetic=True,
        mode=mode,
        lot="SYN-lot",
        batch="SYN-batch",
        run="SYN-run",
        mat="SYN-mat",
        **(g1.sample() if full else dict(inputs={}, context={})),
    )


def request(d, m):
    return g1.mapped(d, m, *g1.prepare(d))


@pytest.mark.parametrize("m", g1.MODELS)
def test_roles(m):
    d = scenario()
    assert not g1.prepare(d)[1]
    doc, bad = request(d, m)
    assert not bad
    parse(doc, MODELS)
    for name in ROWS[m][2].split():
        key = name.lstrip("?").replace("elapsed.*", "elapsed.t0")
        if name == "elapsed.*":
            seq = "checks" if m == "M03.readiness" else "mixing"
            for row in d["inputs"][seq]["value"]:
                for ref in row.values():
                    if ref.startswith("elapsed."):
                        assert doc["inputs"][ref] == d["inputs"][ref]
            continue
        assert key in g1.profile()["fields"]
        if key in d["inputs"]:
            assert doc["inputs"][key] == d["inputs"][key]
        elif not name.startswith("?"):
            pytest.fail(key)
    assert set(doc["inputs"]).isdisjoint(d["context"])
    assert request(scenario(full=False), m)[0]["inputs"] == {}


@pytest.mark.parametrize(
    "key,value",
    [
        ("synthetic", False),
        ("revision", True),
        ("lot", "../lot"),
        ("version", "1"),
        ("mode", "real"),
        ("id", "SYN-a/b"),
        ("inputs", {"pump_setting": {}}),
        ("context", {"voltage": {}}),
        ("context", {"needle": "x" * 241}),
    ],
)
def test_envelope(key, value):
    d = scenario()
    d[key] = value
    with pytest.raises(ValueError):
        g1.prepare(d)


@pytest.mark.parametrize(
    "fault",
    [
        dict(unit="kg"),
        dict(basis="final_solution"),
        dict(value="1e400"),
        dict(value="1e-400"),
        dict(value=True),
        dict(verification="unknown"),
        dict(ancestors=["A", "A"]),
    ],
)
def test_field_isolation(fault):
    d = scenario()
    d["inputs"]["gap"].update(fault)
    assert "gap" in request(d, "M05.field")[1]
    assert not request(d, "M01.wv")[1]


def test_context_unknown_and_inventory():
    d = scenario()
    d["inputs"]["gap"].update(value=None, reason="not supplied", verification="unknown")
    assert request(d, "M05.field")[0]["inputs"]["gap"]["value"] is None
    d["context"]["component_volume.extra"] = dict(
        value="4",
        unit="mL",
        original="4 mL",
        kind="context",
        basis="component_volume.*",
        origin="design",
        verification="provisional",
        source="SYN-row",
    )
    assert not g1.prepare(d)[1]
    missing = request(d, "M01.wt")[0]["inputs"]["component.extra"]
    assert (
        missing["value"] is None
        and missing["verification"] == "unknown"
        and missing["reason"]
    )
    assert output(g1.evaluate(d), "M01.wt")["availability"] == "blocked"
    d["inputs"]["component.extra"] = {
        **d["inputs"]["component.solvent"],
        "source": "SYN-extra",
    }
    assert "component.extra" in request(d, "M01.wt")[0]["inputs"]
    assert "component_volume.extra" not in request(d, "M01.loading")[0]["inputs"]
    assert len(g1.MODELS) == 13
    for k in g1.CONTEXT:
        assert k not in g1.FIXED


from esresearch.adapters.records import make_record, encode


def output(w, m):
    return w["records"][m]["calculation"]["outputs"][m]


@pytest.mark.parametrize("mode", ["teaching", "research"])
def test_direct(mode):
    d = scenario(mode)
    raw = encode(d)
    w = g1.evaluate(d)
    assert not w["errors"] and not w["failures"] and len(w["records"]) == 13
    assert encode(d) == raw
    for m, r in w["records"].items():
        direct = make_record(encode(r["input"]))
        for key in ("input_sha256", "science_sha256", "raw_sha256", "calculation"):
            assert direct[key] == r[key]
        assert output(w, m)["support"] in (
            "synthetic_only",
            "teaching_only",
            "not_applicable",
        )
    if mode == "teaching":
        assert all(output(w, m)["availability"] == "available" for m in g1.MODELS)
        for name in ("mat", "jet", "checks_window"):
            rec = make_record(
                (g1.service.ROOT / "fixtures/synthetic" / (name + ".json")).read_bytes()
            )
            for m, o in rec["calculation"]["outputs"].items():
                actual = output(w, m)
                for k in (
                    "value",
                    "availability",
                    "support",
                    "evidence_class",
                    "calibration",
                    "unit",
                    "reason",
                    "qualifiers",
                    "dependencies",
                    "warnings",
                    "limitations",
                ):
                    assert actual[k] == o[k], (m, k)
        assert output(w, "M03.active")["value"] == 7200
        assert output(w, "M03.readiness")["value"] == dict(
            lower=7200, upper=10800, lower_inclusive=False, upper_inclusive=True
        )
        assert output(w, "M07.thickness")["value"] == pytest.approx(25e-6)


def test_composition():
    d = scenario()
    inp = d["inputs"]
    for key, v, u in (
        ("polymer_mass", 1.5, "g"),
        ("component.solvent", 8.5, "g"),
        ("charged_volume", 8.5, "mL"),
    ):
        inp[key].update(value=v, original=f"{v} {u}")
    del inp["final_volume"]
    w = g1.evaluate(d)
    assert output(w, "M01.wt")["value"] == pytest.approx(15)
    assert output(w, "M01.loading")["value"] == pytest.approx(176.470588)
    assert output(w, "M01.wv")["availability"] == "blocked"
    d["mode"] = "research"
    assert output(g1.evaluate(d), "M01.wt")["availability"] == "blocked"
    for k in ["component.solvent", "closed_charge", "complete_inventory"]:
        del inp[k]
    d["context"] = {}
    assert output(g1.evaluate(d), "M01.wt")["availability"] == "blocked"


@pytest.mark.parametrize(
    "v,gap,expected",
    [
        (12, 15, 80000),
        (-12, 15, 80000),
        (18, 15, 120000),
        (12, 0, "invalid"),
        (12, None, "blocked"),
    ],
)
def test_field(v, gap, expected):
    d = scenario()
    d["inputs"]["voltage"].update(value=v, original=f"{v} kV")
    if gap is None:
        del d["inputs"]["gap"]
    else:
        d["inputs"]["gap"].update(value=gap, original=f"{gap} cm")
    o = output(g1.evaluate(d), "M05.field")
    assert (
        o["availability"] == expected
        if isinstance(expected, str)
        else o["value"] == expected
    )


@pytest.mark.parametrize(
    "key,m",
    [
        ("capture", "M07.predicted_mass"),
        ("conditioned", "M07.thickness"),
        ("test_current", "M05.ratio"),
        ("comparable_jets", "M05.ratio"),
        ("dry_mass", "M07.basis"),
        ("feed_concentration", "M07.predicted_basis"),
    ],
)
def test_missing(key, m):
    d = scenario()
    del d["inputs"][key]
    assert output(g1.evaluate(d), m)["availability"] == "blocked"


def test_transfer():
    d = scenario()
    del d["inputs"]["dry_mass"], d["inputs"]["feed_concentration"]
    w = g1.evaluate(d)
    assert set(w["offers"]) == set(g1.TRANSFERS)
    assert output(w, "M07.predicted_mass")["value"] is None
    for k in g1.TRANSFERS:
        w = g1.evaluate(d, w, k)
        e = w["transfers"][k]
        assert e["entry"]["origin"] == "derived" and e["entry"]["ancestors"]
        assert w["records"][e["model"]]["record_sha256"] == e["record_sha256"]
        assert k not in d["inputs"]
        with pytest.raises(ValueError):
            g1.evaluate(d, w, k)
    assert w["transfers"]["feed_concentration"]["entry"]["value"] == pytest.approx(120)
    assert output(w, "M07.basis")["value"] == pytest.approx(0.005)
    assert output(w, "M08.void")["dependencies"]["dry_mass"]["origin"] == "derived"
    assert not g1.evaluate({**d, "revision": 2})["transfers"]
    first = g1.evaluate(d)
    with pytest.raises(ValueError):
        g1.evaluate({**d, "revision": 2}, first, "dry_mass")
    d["mode"] = "research"
    for e in d["inputs"].values():
        e.update(origin="observed", verification="verified")
    w = g1.evaluate(d, g1.evaluate(d), "dry_mass")
    assert output(w, "M08.void")["availability"] == "blocked"


def test_structure():
    d = scenario()
    d["inputs"]["voltage"]["unit"] = "mV"
    del d["context"]["test_id"]
    w = g1.evaluate(d)
    assert "voltage" in w["failures"]["M05.field"]
    assert "ref_id" in w["failures"]["M05.ratio"]
    assert output(w, "M01.wv")["availability"] == "available"
    assert len(g1.evaluate(scenario(full=False))["records"]) == 13


import sys, subprocess, http.client, io, zipfile, socket
from urllib.parse import urlsplit
from pathlib import Path
import g1store as store
from esresearch.adapters.records import decode, sha


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("ES_HOME", str(tmp_path / "Ölçü"))
    return tmp_path / "Ölçü"


@pytest.fixture
def saved(workspace):
    d = scenario()
    del d["inputs"]["dry_mass"], d["inputs"]["feed_concentration"]
    w = g1.evaluate(d)
    for k in g1.TRANSFERS:
        w = g1.evaluate(d, w, k)
    return w, store.path_for(store.save(w))


def test_complete(saved, workspace):
    w, path = saved
    restored, content = store.read(path.name)
    assert encode(restored) == encode(w)
    digest = decode(content["manifest.json"])
    assert len(content) == 44 and len(digest["records"]) == 13
    for file, checksum in digest["files"].items():
        assert checksum == sha(content[file]) == sha((path / file).read_bytes())
    assert store.replay(path.name)["exact"]
    assert store.listing()["total"] == 1 and not (workspace / "Runs").exists()
    with pytest.raises(FileExistsError):
        store.save(w)
    assert store.read(path.name)[1] == content
    assert b"10.1103/PhysRevLett.90.144502" in content["report.md"]
    report = content["report.md"].decode()
    assert report.index("## Applied outcomes") < report.index(
        "## Applied scenario and original evidence"
    )
    assert "(7200.0, 10800.0]" in report
    h = decode(content["G1_mat_handoff.json"])
    assert h["evidence"]["dry_mass"]["entry"]["origin"] == "derived"
    assert h["evidence"]["orientation"]["state"] == "unavailable"
    assert h["workflow_digest"] == w["digest"] and len(h["records"]) == 6


def test_partial(workspace):
    w = g1.evaluate(scenario(full=False))
    uid = store.save(w)
    h = store.handoff(w)
    assert all(
        e["state"] == "unavailable" and e["entry"] is None
        for e in h["evidence"].values()
    )
    assert store.replay(uid)["exact"]


def test_failure_cleanup(workspace, monkeypatch):
    w = g1.evaluate(scenario())

    def stop(*a):
        raise OSError("interrupted")

    monkeypatch.setattr(Path, "rename", stop)
    with pytest.raises(OSError):
        store.save(w)
    assert list(store.folder().iterdir()) == []


@pytest.mark.parametrize(
    "action",
    [
        "md",
        "raw",
        "result",
        "manifest",
        "handoff",
        "citation",
        "summary",
        "extra",
        "missing",
        "symlink",
        "hardlink",
        "dirlink",
        "oversize",
        "duplicate",
        "nonfinite",
    ],
)
def test_tamper(saved, action):
    _, path = saved
    p = path / "M05.field" / "input.json"
    dest = path.parent / "other"
    if action in ["symlink", "hardlink"]:
        p.rename(dest)
        if action == "symlink":
            p.symlink_to(dest)
        else:
            p.hardlink_to(dest)
    elif action == "dirlink":
        p.parent.rename(dest)
        p.parent.symlink_to(dest)
    elif action == "extra":
        (path / "arbitrary").write_text("extra")
    elif action == "missing":
        p.unlink()
    elif action == "oversize":
        p.write_bytes(b"x" * 131073)
    elif action == "duplicate":
        (path / "workflow.json").write_bytes(b'{"a":1,"a":2}')
    elif action == "nonfinite":
        (path / "workflow.json").write_bytes(b'{"a":1e500}')
    else:
        name = dict(
            md="M05.field/report.md",
            raw="M05.field/input.json",
            result="M05.field/result.json",
            summary="report.md",
            manifest="manifest.json",
            handoff="G1_mat_handoff.json",
            citation="citations.json",
        )[action]
        f = path / name
        f.write_bytes(f.read_bytes() + b" ")
    with pytest.raises(ValueError):
        store.read(path.name)
    assert store.listing()["rows"][0]["corrupt"]


def test_root_and_paths(workspace):
    for name in ("../../foo", "/", "a" * 128, "../" + "a" * 36):
        with pytest.raises(ValueError):
            store.path_for(name)
    workspace.mkdir()
    (workspace / "Workflows").symlink_to(workspace.parent)
    with pytest.raises(ValueError):
        store.save(g1.evaluate(scenario()))


def test_drift(saved, monkeypatch):
    w, path = saved

    def altered(raw):
        r = make_record(raw)
        r["environment"]["machine"] = "changed"
        if r["input"]["requests"] == ["M01.wt"]:
            r["calculation"]["outputs"]["M01.wt"]["reason"] = "drift"
            r["science_sha256"] = "0" * 64
        return r

    monkeypatch.setattr(store, "make_record", altered)
    result = store.replay(path.name)
    assert result["environment_drift"] and not result["exact"]
    assert result["results"]["M01.wt"]["differences"]
    assert result["results"]["M05.field"]["exact"]


def test_secure_session(workspace):
    proc = subprocess.Popen(
        [sys.executable, Path(__file__).with_name("server.py"), "--test-session"],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        url = urlsplit(proc.stdout.readline().strip())
        assert url.hostname == "127.0.0.1"
        auth = url.fragment

        def post(action, data, expected=200, **kw):
            conn = http.client.HTTPConnection(url.hostname, url.port, timeout=8)
            h = {
                "Origin": "http://" + url.netloc,
                "Authorization": "Bearer " + auth,
                "Content-Type": "application/json",
                **kw,
            }
            conn.request(
                "POST",
                "/api/" + action,
                data if isinstance(data, bytes) else encode(data),
                h,
            )
            res = conn.getresponse()
            raw = res.read()
            conn.close()
            assert res.status == expected and url.fragment.encode() not in raw
            if res.getheader("Content-Disposition"):
                assert res.getheader("X-Content-SHA256") == sha(raw)
                return raw
            return decode(raw)

        auth = post("session", {})["session"]
        for a in [
            "g1-profile",
            "g1-apply",
            "g1-transfer",
            "g1-saved",
            "g1-applied",
            "g1-history",
        ]:
            post(a, {}, 401, Authorization="Bearer bad")
            post(a, {}, 403, Origin="https://invalid.example")
            post(a, {}, 403, Host="invalid.example")
        post("g1-apply", b'{"a":1,"a":2}', 400)
        post("g1-apply", b'{"v":NaN}', 400)
        post("g1-apply", b" " * 65537, 413)
        post("g1-apply", {**scenario(), "synthetic": False}, 422)
        post("g1-saved", dict(workflow="../", action="zip"), 422)
        post("g1-apply", scenario(), 422)  # client evidence is no longer writable
        w = post("g1-apply", {**scenario(full=False), **post("g1-profile", {})["sample"]})
        digest = w["digest"]
        post(
            "g1-transfer", dict(digest=digest, target="dry_mass", confirmed=False), 422
        )
        post("g1-transfer", dict(digest=digest, target="dry_mass", confirmed=True), 409)
        post("g1-applied", dict(digest=digest, action="save", path="/"), 422)
        uid = post("g1-applied", dict(digest=digest, action="save"))["saved"]
        post("g1-applied", dict(digest=digest, action="save"), 409)
        assert post("g1-history", {})["rows"][0]["workflow"] == uid
        assert post("g1-saved", dict(workflow=uid, action="open"))["digest"] == digest
        assert post("g1-saved", dict(workflow=uid, action="replay"))["exact"]
        content = store.read(uid)[1]
        for endpoint, identity in [
            ("g1-applied", dict(digest=digest)),
            ("g1-saved", dict(workflow=uid)),
        ]:
            raw = post(endpoint, dict(**identity, action="zip"))
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                assert len(z.namelist()) == 44
                assert {uid + "/" + k: v for k, v in content.items()} == {
                    k: z.read(k) for k in z.namelist()
                }
            assert post(endpoint, dict(**identity, action="md")) == content["report.md"]
        (store.path_for(uid) / "report.md").write_text("tampered")
        post("g1-saved", dict(workflow=uid, action="zip"), 409)
        post("quit", {})
        assert proc.wait(timeout=8) == 0
        with pytest.raises(OSError):
            socket.create_connection((url.hostname, url.port), timeout=1)
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=8)


def test_partial_charge_and_independent_checks(workspace):
    d = scenario()
    del d["inputs"]["component.solvent"]
    w = g1.evaluate(d)
    assert output(w, "M01.wt")["availability"] == "blocked"
    assert store.replay(store.save(w))["exact"]
    d["inputs"]["elapsed.t4"]["unit"] = "bogus"
    w = g1.evaluate(d)
    assert "M03.readiness" in w["failures"] and output(w, "M03.active")["value"] == 7200


def test_schema_and_inverse_overlap():
    schema = decode(Path(__file__).with_name("G1_mat_handoff.schema.json").read_bytes())
    d = scenario()
    d["inputs"]["void_fraction"].update(
        origin="derived", ancestors=[d["inputs"]["thickness"]["source"]]
    )
    w = g1.evaluate(d)
    assert (
        output(w, "M07.thickness")["qualifiers"]["validation_screen"] == "algebra_only"
    )
    h = store.handoff(w)
    assert set(schema["required"]) == set(h)
    for group in ("evidence", "records"):
        assert set(h[group]) == set(schema["properties"][group]["required"])
    d["inputs"]["validation_target"] = dict(
        source="SYN-comparator",
        origin="assumed",
        verification="verified",
        value=d["inputs"]["thickness"]["source"],
    )
    assert output(g1.evaluate(d), "M07.thickness")["reason"] == "circular_validation"


def test_literature_and_other_families():
    b = store.BIB
    assert b["schema"] == "1.1.0" and len(b["sources"]) == 27 and len(b["links"]) == 42
    assert [
        l["equation_status"] for l in b["links"] if l["role"] == "formula_origin"
    ] == ["card_attribution_only"]
    for n in ["pair", "pressure"]:
        raw = (g1.service.ROOT / "fixtures/synthetic" / (n + ".json")).read_bytes()
        r = g1.service.record(raw)
        assert r["calculation"] == make_record(raw)["calculation"]
        if n == "pair":
            bound = r["calculation"]["outputs"]["M13.delta"]["value"]
            assert bound == dict(
                lower=108.0, upper=None, lower_inclusive=False, upper_inclusive=False
            )
        else:
            assert r["calculation"]["outputs"]["M11.head"]["value"] == 98.0665
            assert r["calculation"]["outputs"]["M11.entry"]["value"] > 0
            doc = decode(raw)
            doc["inputs"]["wall_angle"].update(value=70, original="70 deg")
            neg = g1.service.record(encode(doc))
            assert neg["calculation"]["outputs"]["M11.entry"]["value"] == pytest.approx(
                -4925.090063889629
            )
            assert neg["calculation"] == make_record(encode(doc))["calculation"]

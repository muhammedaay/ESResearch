"""Phase 03B · isolated synthetic regression gates."""

import os
from copy import deepcopy
from pathlib import Path
import pytest
import g2
import g1store
from esresearch.adapters.records import encode, decode, sha, make_record


@pytest.fixture
def home(tmp_path, monkeypatch):
    root = tmp_path.resolve() / "Project"
    monkeypatch.setenv("ES_HOME", str(root))
    monkeypatch.setenv("ES_G1_SOURCE", str(root / "Workflows"))
    return root


@pytest.fixture(scope="module")
def pair():
    return [g2.example(m, "teaching") for m in ("PS", "PET")]


def layout(pair):
    d = g2.blank()
    d["layers"] = [g2.layer_for(w) for w in pair]
    return d, {w["digest"]: w for w in pair}


def test_sources(home, pair):
    d, s = layout(pair)
    assert len(g2.stack(d, s)) == 2 and pair[0]["digest"] != pair[1]["digest"]
    seen = set()
    for w in pair:
        sources = {v["source"] for v in w["scenario"]["inputs"].values()}
        assert not sources & seen
        seen.update(sources)
        uid = g1store.save(w)
        actual = g2.ingest("prior", uid)
        assert g2.mat_info(actual)["sha256"] == sha(
            (g1store.path_for(uid) / "G1_mat_handoff.json").read_bytes()
        )
        assert len(g2.mat_info(actual)["handoff"]["records"]) == 6
        assert actual == w
    assert len(g2.catalog("local", "teaching")) == 2
    assert g2.catalog("prior", "research") == []
    assert [g2.material(l, s) for l in d["layers"]] == ["PS", "PET"]
    assert len({w["scenario"]["inputs"]["thickness"]["value"] for w in pair}) == 2


@pytest.mark.parametrize(
    "fault",
    "handoff missing manifest triple duplicate hardlink symlink extra directory oversize nonfinite version digest".split(),
)
def test_g1_boundary(home, pair, fault):
    uid = g1store.save(pair[0])
    path = g1store.path_for(uid)
    p = path / "workflow.json"
    if fault == "handoff":
        (path / "G1_mat_handoff.json").write_bytes(b"{}")
    if fault == "missing":
        p.unlink()
    if fault == "manifest":
        (path / "manifest.json").write_bytes(b"{}")
    if fault == "triple":
        (path / "M07.basis" / "result.json").write_bytes(b"{}")
    if fault == "duplicate":
        p.write_bytes(b'{"a":1,"a":1}')
    if fault == "hardlink":
        (home / "other").hardlink_to(p)
    if fault == "symlink":
        p.rename(home / "other")
        p.symlink_to(home / "other")
    if fault == "directory":
        path.rename(home / "other")
        path.symlink_to(home / "other", target_is_directory=True)
    if fault == "extra":
        (path / "private").touch()
    if fault == "oversize":
        p.write_bytes(b" " * (g1store.ROOT[p.name] + 1))
    if fault == "nonfinite":
        p.write_bytes(b'{"a":NaN}')
    if fault == "version":
        p.write_bytes(p.read_bytes().replace(b"1.0.0", b"9.9.9"))
    if fault == "digest":
        p.write_bytes(p.read_bytes().replace(pair[0]["digest"].encode(), b"0" * 64))
    with pytest.raises(ValueError):
        g2.ingest("prior", uid)
    assert g2.catalog("prior", "teaching")[0]["corrupt"]


@pytest.mark.parametrize(
    "fault",
    [
        "synthetic",
        "layers",
        "mode",
        "id",
        "version",
        "revision",
        "other",
        "duplicate",
        "case",
        "face",
        "digest",
        "mismatch",
    ],
)
def test_bounds(pair, fault):
    d, s = layout(pair)
    d["cases"] = [g2.case("M11.head")]
    if fault == "duplicate":
        d["layers"] *= 2
    elif fault == "case":
        d["cases"] *= 2
    elif fault == "face":
        d["layers"][0]["up"] = "top"
    elif fault == "digest":
        d["layers"][0]["digest"] = "../"
    elif fault == "mismatch":
        d["layers"][0]["mat"] = "SYN-false"
    else:
        d[fault] = {
            "mode": "research",
            "synthetic": False,
            "layers": [],
            "id": "../",
            "revision": True,
        }.get(fault, "wrong")
    with pytest.raises(ValueError):
        g2.stack(d, s)


def test_paths(home):
    for origin, uid in [("local", ".."), ("prior", "/tmp"), ("remote", "0" * 36)]:
        with pytest.raises(ValueError):
            g2.ingest(origin, uid)


def test_manual(pair):
    d, s = layout(pair)
    e = dict(
        value="PTFE", origin="assumed", verification="verified", source="SYN-sheet"
    )
    d["layers"] = [
        dict(
            kind="manual", mat="SYN-M", label="Sheet", up="B", evidence={"material": e}
        )
    ]
    assert g2.stack(d, s) == {}
    assert g2.material(d["layers"][0], s) == "PTFE"
    del e["origin"]
    with pytest.raises(ValueError):
        g2.stack(d, s)


def demo(pair):
    d, s = layout(pair)
    d["cases"] = g2.example_cases()
    return d, s


def calc(pair, i, changes=None, drop=(), mode="teaching"):
    d, s = demo(pair)
    c = d["cases"][i]
    for k in drop:
        c["inputs"].pop(k, None)
    for k, v in (changes or {}).items():
        if k not in c["inputs"]:
            from registry import descriptor

            spec = descriptor(k)
            e = dict(source="SYN-" + k, origin="assumed", verification="provisional")
            if "units" in spec:
                e.update(
                    kind=spec["kind"],
                    basis=spec["basis"],
                    unit={"pet_time": "s", "throat_diameter": "um"}[k],
                )
            c["inputs"][k] = e
        item = c["inputs"][k]
        item["value"] = v
        if "unit" in item:
            item["original"] = str(v) + " " + item["unit"]
    d["cases"] = [c]
    if mode == "research":
        d["mode"] = mode
        for l in d["layers"]:
            l["evidence"] = {
                "material": s[l.pop("digest")]["scenario"]["context"]["material"]
            }
            l["kind"] = "manual"
    w = g2.evaluate(d, s)
    r = w["records"][c["id"]]
    fresh = make_record(encode(r["input"]))
    assert (
        fresh["science_sha256"] == r["science_sha256"]
        and fresh["calculation"] == r["calculation"]
    )
    return r["calculation"]["outputs"][c["model"]]


@pytest.mark.parametrize("i", range(4))
@pytest.mark.parametrize("mode", ["teaching", "research"])
def test_core(pair, i, mode):
    o = calc(pair, i, mode=mode)
    assert o["availability"] == (
        "blocked" if mode == "research" and i >= 2 else "available"
    )
    assert o["support"] != "verified_observations"


@pytest.mark.parametrize("angle,value", [(110, 4925.090), (70, -4925.090), (90, 0)])
def test_signed(pair, angle, value):
    assert calc(pair, 0, {"wall_angle": angle})["value"] == pytest.approx(
        value, abs=0.001
    )


def test_geometry(pair):
    assert (
        calc(pair, 0, {"throat_diameter": 20}, ["throat_radius"])["value"]
        == calc(pair, 0)["value"]
    )
    assert calc(pair, 0, {"throat_diameter": 20})["availability"] == "invalid"
    assert calc(pair, 0, drop=["throat_radius"])["availability"] == "blocked"
    for k, v in [
        ("wall_angle", 181),
        ("wall_angle", -1),
        ("throat_radius", 0),
        ("surface_tension", -1),
    ]:
        assert calc(pair, 0, {k: v})["availability"] == "invalid"
    d, s = demo(pair)
    c = d["cases"][0]
    c["inputs"]["apparent_angle"] = {
        **c["inputs"].pop("wall_angle"),
        "kind": "apparent_angle",
        "basis": "apparent_mat",
    }
    assert (
        g2.evaluate(d, s)["records"][c["id"]]["calculation"]["outputs"][c["model"]][
            "availability"
        ]
        == "blocked"
    )


def test_ramp(pair):
    assert calc(pair, 1)["value"] == pytest.approx(98.0665)
    assert calc(pair, 1, {"head": -1})["availability"] == "invalid"
    b = calc(pair, 2)["value"]
    assert b["lower"] == pytest.approx(98.0665) and b["upper"] == pytest.approx(196.133)
    assert not b["lower_inclusive"] and b["upper_inclusive"]
    assert calc(pair, 2, drop=["last_no"])["value"]["lower"] is None
    assert calc(pair, 2, drop=["first_yes"])["availability"] == "blocked"
    assert (
        calc(pair, 2, {"ramp_complete": True}, ["first_yes"])["value"]["upper"] is None
    )
    assert calc(pair, 2, {"last_no": 3})["availability"] == "invalid"
    assert calc(pair, 2, {"resolution": 15})["warnings"]


@pytest.mark.parametrize(
    "k,v",
    [
        ("ps_coupon", "SYN-B"),
        ("ps_mat", "SYN-D"),
        ("controls_valid", False),
        ("fresh_siblings", False),
        ("matched_protocol", False),
        ("full_window", False),
        ("ps_time", 121),
        ("pet_status", "missing"),
        ("pet_status", "invalid"),
    ],
)
def test_pair_rejection(pair, k, v):
    assert calc(pair, 3, {k: v})["availability"] in ("invalid", "blocked")


def test_censor(pair):
    a = calc(pair, 3)["value"]
    assert a["lower"] == 108 and a["upper"] is None and not a["lower_inclusive"]
    b = calc(
        pair,
        3,
        dict(ps_status="censored", pet_status="event", pet_time=12),
        ["ps_time"],
    )["value"]
    assert b["upper"] == -108 and b["lower"] is None and not b["upper_inclusive"]
    assert (
        calc(pair, 3, dict(ps_status="censored"), ["ps_time"])["reason"]
        == "both_censored"
    )
    for t in [2, 12, 50]:
        assert calc(pair, 3, dict(pet_status="event", pet_time=t))["value"] == t - 12
    assert calc(pair, 3, drop=["controls_valid"])["availability"] == "blocked"


def test_no_inference(pair):
    d, s = layout(pair)
    d["layers"].reverse()
    assert not g2.evaluate(d, s)["records"]
    d["cases"] = g2.example_cases()
    d["layers"][0] = dict(
        kind="manual",
        mat="SYN-layer",
        label="PET",
        up="B",
        evidence={
            "material": dict(
                value="PTFE", origin="assumed", verification="verified", source="SYN-x"
            )
        },
    )
    w = g2.evaluate(d, s)
    assert len(w["records"]) == 3 and len(w["blocked"]) == 1
    d["cases"][-1]["parent"] = ""
    with pytest.raises(ValueError):
        g2.evaluate(d, s)


def test_unique_cases(pair):
    d, s = demo(pair)
    c = g2.case("M11.entry")
    d["cases"].append(c)
    w = g2.evaluate(d, s)
    assert (
        len(w["records"]) == 5
        and len({r["input"]["id"] for r in w["records"].values()}) == 5
    )
    assert (
        w["records"][c["id"]]["calculation"]["outputs"]["M11.entry"]["availability"]
        == "blocked"
    )


import g2store as store


@pytest.fixture
def saved(home, pair):
    d, s = demo(pair)
    w = g2.evaluate(d, s)
    uid = store.save(w)
    return uid, store.path_for(uid), w


def test_roundtrip(saved, pair):
    uid, path, w = saved
    old = store.read(uid)
    assert old[0] == w and len(old[1]) == 19
    assert store.replay(uid)["exact"] and len(store.replay(uid)["results"]) == 4
    assert store.read(uid) == old
    assert store.listing("research") == []
    assert store.listing("teaching")[0]["uid"] == uid
    with pytest.raises(FileExistsError):
        store.save(w)
    new = g2.evaluate(w["scenario"], w["sources"])
    r = store.comparison(uid, store.save(new))
    assert not r["reasons"] and len(r["results"]) == 4
    assert all(not item["differences"] for item in r["results"])
    d, s = demo(pair)
    d["layers"].reverse()
    assert store.comparison(uid, store.save(g2.evaluate(d, s)))["reasons"]
    assert store.read(uid) == old


def test_partial_snapshot(home, pair):
    d, s = layout(pair)
    d["cases"] = [g2.case(m) for m in g2.MODELS]
    a, b = [store.save(g2.evaluate(d, s)) for _ in range(2)]
    assert store.read(a)[0]["blocked"]
    r = store.replay(a)
    assert r["exact"] and len(r["results"]) == 3
    assert len(store.comparison(a, b)["reasons"]) == 4


@pytest.mark.parametrize(
    "fault",
    [
        "manifest.json",
        "layer-1.json",
        "citations.json",
        "scenario.json",
        "design.json",
        "report.md",
        "triple",
        "extra",
        "link",
        "linked_file",
        "hardlink",
        "root",
        "oversize",
        "duplicated",
    ],
)
def test_damage(saved, fault):
    uid, p, w = saved
    x = p / "report.md"
    if fault == "link":
        p.rename(p.parent / "other")
        p.symlink_to(p.parent / "other", target_is_directory=True)
    elif fault == "linked_file":
        x.rename(p / "elsewhere")
        x.symlink_to(p / "elsewhere")
    elif fault == "hardlink":
        (p.parent / "other").hardlink_to(x)
    elif fault == "triple":
        (p / next(iter(w["records"])) / "report.md").write_bytes(b"x")
    elif fault == "root":
        base = p.parent
        base.rename(base.parent / "other")
        base.symlink_to(base.parent / "other", target_is_directory=True)
    elif fault == "duplicated":
        (p / "design.json").write_bytes(b'{"x":1,"x":2}')
    elif fault == "oversize":
        with (p / "design.json").open("ab") as f:
            f.truncate((40 << 20) + 1)
    else:
        (p / fault).write_bytes(b"x")
    with pytest.raises((ValueError, OSError)):
        store.read(uid)


def test_failed_save(home, pair, monkeypatch):
    d, s = demo(pair)

    def fail(*a):
        raise OSError

    monkeypatch.setattr(store, "read_stage", fail)
    with pytest.raises(OSError):
        store.save(g2.evaluate(d, s))
    assert not list(store.folder().iterdir())


def test_replay_changes(saved, monkeypatch):
    def changed(b):
        r = make_record(b)
        r["environment"]["machine"] = "different"
        if r["input"]["requests"] == ["M11.ramp"]:
            r["science_sha256"] = "0" * 64
        return r

    monkeypatch.setattr(store, "make_record", changed)
    result = store.replay(saved[0])
    assert result["environment_drift"] and not result["exact"]


def test_linked_g1_removed(home, pair):
    uid = g1store.save(pair[0])
    w = g2.ingest("prior", uid)
    d, s = layout([w])
    out = store.save(g2.evaluate(d, s))
    g1store.path_for(uid).rename(home / "removed")
    assert store.read(out)[0]["sources"] == s


def test_g2_security(home):
    import subprocess, sys, http.client, io, zipfile
    from urllib.parse import urlsplit

    proc = subprocess.Popen(
        [sys.executable, Path(__file__).with_name("server.py"), "--test-session"],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        url = urlsplit(proc.stdout.readline().strip())
        auth = url.fragment

        def post(q, status=200, endpoint="g2", **kw):
            h = {
                "Origin": "http://" + url.netloc,
                "Authorization": "Bearer " + auth,
                "Content-Type": "application/json",
                **kw,
            }
            conn = http.client.HTTPConnection(url.hostname, url.port, timeout=10)
            conn.request(
                "POST", "/api/" + endpoint, q if isinstance(q, bytes) else encode(q), h
            )
            res = conn.getresponse()
            b = res.read()
            conn.close()
            assert (
                res.status == status
                and url.fragment.encode() not in b
                and auth.encode() not in b
            )
            if res.getheader("Content-Disposition"):
                assert res.getheader("X-Content-SHA256") == sha(b)
                return b
            return decode(b)

        auth = post({}, endpoint="session")["session"]
        for action in "profile list select apply open replay compare save zip md history download-zip download-md".split():
            post(dict(action=action), 401, Authorization="Bearer invalid")
            post(dict(action=action), 403, Host="invalid.example")
            post(dict(action=action), 403, Origin="https://invalid.example")
        post(b'{"a":1,"a":2}', 400)
        post(b'{"a":NaN}', 400)
        post(b" " * 65537, 413)
        post(dict(action="open", uid="../"), 422)
        post(dict(action="apply", draft={}, path="/"), 422)
        post(dict(action="save", digest="0" * 64), 409)
        profile = post(dict(action="profile", mode="teaching"))
        d = profile["draft"]
        d["cases"] = profile["examples"]
        w = post(dict(action="apply", draft=d))
        digest = w["digest"]
        uid = post(dict(action="save", digest=digest))["saved"]
        post(dict(action="save", digest=digest), 409)
        assert (
            post(dict(action="open", uid=uid)) == w
            and post(dict(action="replay", uid=uid))["exact"]
        )
        files = store.read(uid)[1]
        for prefix, identity in [
            ("", dict(digest=digest)),
            ("download-", dict(uid=uid)),
        ]:
            z = zipfile.ZipFile(
                io.BytesIO(post(dict(action=prefix + "zip", **identity)))
            )
            assert len(z.namelist()) == len(files) == 19 and all(
                z.read(uid + "/" + k) == v for k, v in files.items()
            )
            assert post(dict(action=prefix + "md", **identity)) == files["report.md"]
        (store.path_for(uid) / "layer-1.json").write_bytes(b"{}")
        post(dict(action="download-zip", uid=uid), 422)
        post({}, endpoint="quit")
        assert proc.wait(timeout=8) == 0
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.wait()


def test_evidence_never_supplies_geometry_or_totals(pair):
    d, s = layout(pair)
    for i, l in enumerate(d["layers"]):
        src = s[l.pop("digest")]["scenario"]
        l.update(
            kind="manual",
            evidence={
                k: deepcopy(e)
                for k, e in {**src["inputs"], **src["context"]}.items()
                if k in g2.MANUAL
            },
        )
        e = l["evidence"]
        if i:
            e.pop("area")
            e["dry_mass"].update(origin="derived", ancestors=["SYN-gross"])
        else:
            e["thickness"]["verification"] = "disputed"
            e["area"]["verification"] = "disputed"
        e["sem_diameter"] = dict(
            value=500,
            original="500 nm",
            unit="nm",
            basis="sem_diameter",
            kind="context",
            source="SYN-sem",
            origin="assumed",
            verification="verified",
        )
    c = g2.example_cases()[0]
    del c["inputs"]["throat_radius"]
    d["cases"] = [c]
    w = g2.evaluate(d, {})
    assert (
        w["scenario"] == d
        and not w["sources"]
        and not {"totals", "porosity", "permeability"} & set(w)
    )
    assert (
        w["records"][c["id"]]["calculation"]["outputs"]["M11.entry"]["availability"]
        == "blocked"
    )
    store.files(w)


def test_limits_and_parent(pair):
    d, s = demo(pair)
    c = d["cases"][-1]
    c["parent"] = d["layers"][0]["mat"]
    with pytest.raises(ValueError):
        g2.evaluate(d, s)
    c["parent"] = "SYN-other"
    assert c["id"] in g2.evaluate(d, s)["blocked"]
    d["cases"] = [g2.case("M11.entry") for _ in range(13)]
    with pytest.raises(ValueError):
        g2.evaluate(d, s)
    d["cases"] = []
    d["layers"] *= 5
    with pytest.raises(ValueError):
        g2.evaluate(d, s)


def test_resigned_g1_science_rejected(pair):
    w = deepcopy(pair[0])
    r = w["records"]["M07.weighed_mass"]
    r["calculation"]["outputs"]["M07.weighed_mass"]["value"] = 1
    r["science_sha256"] = sha(
        encode({k: r[k] for k in ("schema_version", "input", "calculation")})
    )
    r["record_sha256"] = sha(
        encode({k: v for k, v in r.items() if k != "record_sha256"})
    )
    w["digest"] = sha(encode({k: v for k, v in w.items() if k != "digest"}))
    with pytest.raises(ValueError, match="Incompatible G1 science"):
        g2.freeze(w)

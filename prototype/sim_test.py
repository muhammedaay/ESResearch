"""Independent checks at the simplified client boundary."""

import http.client, os, socket, subprocess, sys
from pathlib import Path
from urllib.parse import urlsplit
import pytest
from esresearch.adapters.records import encode, decode, sha
import simple, g1, g2
from g1_test import scenario, output
from registry import PAGES


@pytest.mark.parametrize("m", list(PAGES))
def test_scenario_and_absence(m):
    examples = simple.catalog({})["pages"][m]["initial"]
    a = simple.model(m, examples)
    assert a["calculation"]["outputs"][m]["availability"] == "available"
    assert all(
        e["origin"] == "assumed" and e["verification"] == "provisional"
        for e in a["input"]["inputs"].values()
    )
    assert (
        simple.model(m, {})["calculation"]["outputs"][m]["availability"] != "available"
    )


@pytest.mark.parametrize(
    "key",
    "verification origin method source reason original ancestors kind basis limit std_u temperature_ref".split(),
)
def test_no_client_metadata(key):
    with pytest.raises(ValueError):
        simple.fields({"voltage": {"value": 12, "unit": "kV", key: "verified"}})


def test_no_journal(tmp_path, monkeypatch):
    root = tmp_path / "draft"
    monkeypatch.setenv("ES_HOME", str(root))
    monkeypatch.setenv("ES_START_EXPERIMENTS", "1")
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
            assert (
                res.status in (expected if isinstance(expected, tuple) else (expected,))
                and url.fragment.encode() not in raw
            )
            if res.getheader("Content-Disposition"):
                assert res.getheader("X-Content-SHA256") == sha(raw)
                return raw
            return decode(raw)

        auth = post("session", {})["session"]

        for a in [
            "experiments",
            "experiments/import",
            "experiments/review",
            "experiments/dataset",
        ]:
            post(a, {}, 401, Authorization="Bearer bad")
            post(a, {}, (404, 405))
        p = post("catalog", {})
        assert "startExperiments" not in p
        model = dict(
            model="M05.field",
            mode="teaching",
            inputs=p["pages"]["M05.field"]["initial"],
        )
        post("apply", model)
        post("apply", {**model, "mode": "research"}, 422)
        model["inputs"]["gap"]["origin"] = "observed"
        post("apply", model, 422)
        d = {**scenario(full=False), **post("g1-profile", {})["sample"]}
        post("g1-apply", d)
        d["context"]["material"]["verification"] = "verified"
        post("g1-apply", d, 422)
        g = post("g2", dict(action="profile", mode="teaching"))
        draft = dict(g["draft"], cases=g["examples"])
        post("g2", dict(action="apply", draft=draft))
        draft["cases"][0]["inputs"]["wall_angle"]["verification"] = "verified"
        post("g2", dict(action="apply", draft=draft), 422)
        assert post("history", {})["rows"] == []
        assert post("g1-history", {})["rows"] == []
        assert post("g2", dict(action="history", mode="teaching")) == []
        post("quit", {})
        assert proc.wait(timeout=8) == 0
        assert not list(root.rglob("*"))
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=8)


def q(value, unit=None):
    return dict(value=value, **({"unit": unit} if unit else {}))


def flow(i=None, c=None):
    return g1.evaluate(
        simple.process({**scenario(full=False), "inputs": i or {}, "context": c or {}})
    )


def val(w, m):
    return output(w, m)["value"]


def test_component_routes():
    i = {"polymer_mass": q("1.5", "g")}
    c = {"component_role.a": q("Solvent"), "component_volume.a": q(8500, "uL")}
    w = flow(i, c)
    assert val(w, "M01.loading") == pytest.approx(176.470588)
    assert val(w, "M01.wt") is val(w, "M01.wv") is None
    c["component_density.a"] = q(1000, "kg/m^3")
    w = flow(i, c)
    assert val(w, "M01.wt") == pytest.approx(15)
    e = w["scenario"]["inputs"]["component.a"]
    assert e["origin"] == "derived" and len(e["ancestors"]) == 2
    i["component.a"] = q(8500, "mg")
    assert val(flow(i, c), "M01.wt") == pytest.approx(15)
    del c["component_volume.a"]
    assert val(flow(i, c), "M01.loading") == pytest.approx(176.470588)
    del c["component_density.a"]
    assert val(flow(i, c), "M01.wt") == pytest.approx(15)
    i["final_volume"] = q(10, "mL")
    assert val(flow(i, c), "M01.wv") is None
    i["full_retention"] = q(True)
    assert val(flow(i, c), "M01.wv") == pytest.approx(15)


def test_multiple_solvents_and_additive():
    c = {
        "component_role.a": q("Solvent"),
        "component_volume.a": q(5, "mL"),
        "component_role.b": q("Solvent"),
        "component_role.c": q("Additive"),
        "component_volume.c": q(40, "mL"),
    }
    i = {"polymer_mass": q(1.5, "g"), "gap": q(15, "cm"), "voltage": q(18, "kV")}
    w = flow(i, c)
    assert val(w, "M01.loading") is None and val(w, "M05.field") == 120000
    c["component_volume.b"] = q(3.5, "mL")
    w = flow(i, c)
    assert val(w, "M01.loading") == pytest.approx(176.470588)
    assert val(w, "M01.wt") is None
    with pytest.raises(ValueError, match="total"):
        flow({**i, "charged_volume": q(8.5, "mL")}, c)
    with pytest.raises(ValueError, match="Inconsistent"):
        flow(
            {**i, "component.a": q(7, "g")}, {**c, "component_density.a": q(1, "g/mL")}
        )


@pytest.mark.parametrize("value", ["-1", "1e999", "NaN", "0"])
def test_bad_density(value):
    with pytest.raises(ValueError):
        flow(
            {},
            {"component_role.a": q("Solvent"), "component_density.a": q(value, "g/mL")},
        )


def test_schedule_and_setpoints():
    c = dict(
        mix_duration=q(2, "h"),
        pump_setting=q(1, "mL/h"),
        spinning_duration=q(30, "min"),
    )
    w = flow({}, c)
    assert not w["scenario"]["inputs"]
    c.update(
        continuous_mix=q("Yes"), continuous_feed=q("Yes"), feed_from_setting=q("Yes")
    )
    w = flow({}, c)
    assert val(w, "M03.active") == 7200 and val(w, "M03.readiness") is None
    assert all(
        w["scenario"]["inputs"][k]["origin"] == "derived"
        for k in ["feed_flow", "feed_time", "mixing"]
    )
    assert val(w, "M07.predicted_mass") is None


def test_example_and_missing():
    x = simple.example()
    w = flow(*x.values())
    assert all(output(w, k)["availability"] == "available" for k in g1.MODELS)
    assert val(w, "M03.active") == 7200
    assert val(w, "M03.readiness") == dict(
        lower=7200, upper=10800, lower_inclusive=False, upper_inclusive=True
    )
    assert (
        w["records"]["M03.readiness"]["calculation"]["normalized"]["elapsed.t4"][
            "value"
        ]
        == 14400
    )
    assert val(w, "M07.thickness") == pytest.approx(25e-6)
    assert val(w, "M05.ratio") == pytest.approx(1.58740105)
    del x["inputs"]["test_current"]
    w = flow(*x.values())
    assert val(w, "M05.ratio") is None and val(w, "M05.field") == 80000
    w = flow()
    assert all(val(w, m) is None for m in g1.MODELS)
    assert val(flow({"voltage": q(12, "kV"), "gap": q(0, "cm")}), "M05.field") is None


def manual():
    d = g2.blank("teaching")
    d["layers"] = [
        dict(
            mat=simple.uid(),
            label=m,
            up="A",
            kind="manual",
            evidence=dict(material=q(m)),
        )
        for m in ("PS", "PET")
    ]
    d["cases"] = simple.examples()
    return d


def design_outputs(d):
    w = g2.evaluate(simple.design(d), {})
    return [
        w["records"][c["id"]]["calculation"]["outputs"][c["model"]]["value"]
        if c["id"] in w["records"]
        else None
        for c in d["cases"]
    ]


def test_signed_pressure_and_bounds():
    d = manual()
    a, h, r, t = design_outputs(d)
    assert a == pytest.approx(4925.09006389) and h == pytest.approx(98.0665)
    assert r == dict(lower=h, upper=2 * h, lower_inclusive=False, upper_inclusive=True)
    assert t == dict(
        lower=108, upper=None, lower_inclusive=False, upper_inclusive=False
    )
    d["cases"][0]["inputs"]["wall_angle"] = q(70, "deg")
    i = d["cases"][-1]["inputs"]
    i["ps_status"], i["pet_status"] = i["pet_status"], i["ps_status"]
    i["pet_time"] = i.pop("ps_time")
    a, h, r, t = design_outputs(d)
    assert a < 0 and t == dict(
        lower=None, upper=-108, lower_inclusive=False, upper_inclusive=False
    )


@pytest.mark.parametrize(
    "k", "fresh_siblings controls_valid matched_protocol full_window ps_time".split()
)
def test_missing_pair(k):
    d = manual()
    del d["cases"][-1]["inputs"][k]
    a, h, r, t = design_outputs(d)
    assert a and h and r and t is None


def test_all_missing_cases():
    d = manual()
    for case in d["cases"]:
        case.update(parent="", inputs={}, context={})
    assert design_outputs(d) == [None] * 4


def test_no_promotion_or_fake_face():
    d = manual()
    d["layers"][0]["up"] = "reverse"
    with pytest.raises(ValueError):
        design_outputs(d)
    d = manual()
    d["layers"][0]["evidence"]["material"]["origin"] = "observed"
    with pytest.raises(ValueError):
        design_outputs(d)
    d = manual()
    d["cases"][-1]["inputs"]["ps_coupon"] = q("SYN-forged")
    with pytest.raises(ValueError):
        design_outputs(d)


def test_total_does_not_close_additive_only_mass_budget():
    w = flow(
        dict(
            polymer_mass=q(1.5, "g"),
            charged_volume=q(8.5, "mL"),
            **{"component.x": q(0.1, "g")},
        ),
        {"component_role.x": q("Additive")},
    )
    assert val(w, "M01.loading") == pytest.approx(176.470588)
    assert val(w, "M01.wt") is None


def test_40_solvent_rows():
    c = {}
    for n in range(40):
        c[f"component_role.c{n}"] = q("Solvent")
        c[f"component_volume.c{n}"] = q(1, "mL")
        c[f"component_density.c{n}"] = q(1, "g/mL")
        c[f"component_label.c{n}"] = q(f"Liquid {n}")
    w = flow(dict(polymer_mass=q(10, "g")), c)
    assert val(w, "M01.wt") == pytest.approx(20)
    assert val(w, "M01.loading") == pytest.approx(250)
    c["component_role.extra"] = q("Additive")
    with pytest.raises(ValueError):
        flow({}, c)

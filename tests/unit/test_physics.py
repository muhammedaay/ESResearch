import pytest

from esresearch.workflows.evaluate import evaluate


def test_components(load, out):
    d = load("solution")
    i = d["inputs"]
    i["component.additive"] = dict(i["component.solvent"], value=1, source="SYN-add")
    assert out(d, "M01.wt")["value"] == pytest.approx(12)
    i["closed_charge"]["value"] = False
    assert out(d, "M01.wt")["availability"] == "blocked"
    i["full_retention"]["value"] = False
    assert out(d, "M01.wv")["availability"] == "blocked"
    i["retained_polymer"] = dict(
        i["polymer_mass"],
        kind="retained_polymer",
        basis="retained_in_solution",
        value=0.5,
    )
    assert out(d, "M01.wv")["value"] == pytest.approx(10)
    i["retained_polymer"]["value"] = 1
    assert out(d, "M01.wv")["availability"] == "invalid"


def test_active_periods(load, out):
    d = load("checks")
    assert out(d, "M03.active")["value"] == 7200
    d["inputs"]["mixing"]["value"][1]["start"] = "elapsed.t0"
    assert out(d, "M03.active")["availability"] == "invalid"
    assert out(d, "M03.readiness")["value"]["upper"] == 10800


def test_readiness_lower_limit(load, out):
    d = load("checks")
    checks = d["inputs"]["checks"]["value"]
    checks[1]["outcome"] = checks[2]["outcome"] = "missing"
    assert out(d, "M03.readiness")["value"] == {
        "lower": 7200,
        "upper": None,
        "lower_inclusive": False,
        "upper_inclusive": False,
    }
    checks[1]["outcome"] = "pass"
    checks[2]["outcome"] = "fail"
    assert out(d, "M03.readiness")["reason"] == "reversal_after_pass"


def test_research_current_method(load, out):
    d = load("jet")
    d["mode"] = "research"
    for v in d["inputs"].values():
        v["origin"] = "observed"
    assert out(d, "M05.ratio")["reason"].startswith("document_current_method")
    for k in ("test_current", "ref_current"):
        d["inputs"][k]["method"] = "SYN-channel"
    assert out(d, "M05.ratio")["value"] == pytest.approx(1.587401052)
    d["inputs"]["test_current"]["origin"] = "reported"
    assert out(d, "M05.ratio")["availability"] == "blocked"


def test_permittivity(load, out):
    d = load("jet")
    i = d["inputs"]
    del i["same_medium"]
    assert out(d, "M05.ratio")["availability"] == "blocked"
    for side, val in (("ref", 10), ("test", 20)):
        i[side + "_permittivity"] = dict(
            i["test_flow"],
            kind="permittivity",
            value=val,
            unit="pF/m",
            basis="absolute_exterior",
        )
    assert out(d, "M05.ratio")["value"] == pytest.approx(2)
    i["same_medium"] = dict(i["credible_current"])
    assert out(d, "M05.ratio")["availability"] == "invalid"


def test_extremes(load, out):
    d = load("jet")
    i = d["inputs"]
    for component in ("flow", "current"):
        i["test_" + component]["value"] = 1e290
        i["ref_" + component]["value"] = 1e-290
    assert out(d, "M05.ratio")["value"] == pytest.approx(1)
    i["test_current"]["value"] = 1e-290
    assert out(d, "M05.ratio")["availability"] == "outside_domain"
    i["test_current"]["value"] = 0
    assert out(d, "M05.ratio")["availability"] == "invalid"


def test_gross_minus_tare(load):
    d = load("mat")
    i = d["inputs"]
    i["dry_gross"]["value"] = 240
    o = evaluate(d)["outputs"]
    assert o["M07.weighed_mass"]["value"] == pytest.approx(0.00004)
    assert o["M07.predicted_mass"]["value"] == pytest.approx(0.00005)
    i["dry_gross"]["value"] = 100
    assert evaluate(d)["outputs"]["M07.weighed_mass"]["availability"] == "invalid"


def test_void_and_warning(load, out):
    d = load("mat")
    i = d["inputs"]
    i["void_fraction"].update(value=99, unit="%", std_u=2)
    assert any("singularity" in w for w in out(d, "M07.thickness")["warnings"])
    i["thickness"]["value"] = 1
    assert out(d, "M08.void")["availability"] == "invalid"
    i["mat_present"]["value"] = False
    assert out(d, "M08.void")["availability"] == "blocked"


def test_head(load, out):
    d = load("pressure")
    assert out(d, "M11.head")["value"] == pytest.approx(98.0665)
    i = d["inputs"]
    i["last_no"]["value"] = 3
    assert out(d, "M11.ramp")["availability"] == "invalid"
    del i["last_no"]
    assert out(d, "M11.ramp")["value"]["lower"] is None
    d = load("pressure")
    del d["inputs"]["first_yes"]
    assert out(d, "M11.ramp")["availability"] == "blocked"
    d["inputs"]["ramp_complete"] = dict(d["inputs"]["datum"], value=True)
    assert out(d, "M11.ramp")["value"]["upper"] is None


@pytest.mark.parametrize(
    "key,value",
    [
        ("ps_coupon", "SYN-B"),
        ("ps_mat", "different"),
        ("ps_time", 121),
        ("ps_status", "invalid"),
        ("ps_status", "censored"),
    ],
)
def test_pair_invalid(load, out, key, value):
    d = load("pair")
    d["inputs"][key]["value"] = value
    assert out(d, "M13.delta")["availability"] == "invalid"


def test_pair_exact(load, out):
    d = load("pair")
    i = d["inputs"]
    i["pet_status"]["value"] = "event"
    i["pet_time"] = dict(i["ps_time"], value=5)
    assert out(d, "M13.delta")["value"] == -7
    i["ps_status"]["value"] = "missing"
    assert out(d, "M13.delta")["availability"] == "blocked"

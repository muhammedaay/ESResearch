"""Executable numerical and status oracles, Phase 01 cases T01 through T29."""

import pytest

from esresearch.domain.contract import ContractError
from esresearch.workflows.evaluate import evaluate


def test_T01(load):
    o = evaluate(load("partial"))["outputs"]
    assert o["M01.loading"]["value"] == pytest.approx(150)
    assert all(o[k]["availability"] == "blocked" for k in ("M01.wt", "M01.wv"))


def test_T02(load):
    o = evaluate(load("solution"))["outputs"]
    assert o["M01.wt"]["value"] == pytest.approx(15)
    assert o["M01.wv"]["value"] == pytest.approx(12)
    assert o["M01.wv"]["unit"] == "g/dL"


def test_T03(load):
    d = load("partial")
    d["inputs"]["charged_volume"]["value"] = 0
    o = evaluate(d)["outputs"]
    assert o["M01.loading"]["availability"] == "invalid"
    assert o["M05.field"]["value"] == 80000


def test_T04(load, out):
    o = out(load("checks"), "M03.readiness")
    assert o["value"] == {
        "lower": 7200,
        "upper": 10800,
        "lower_inclusive": False,
        "upper_inclusive": True,
    }


def test_T05(load, out):
    d = load("checks")
    d["inputs"]["checks"]["value"].pop()
    assert out(d, "M03.readiness")["reason"] == "unconfirmed_pass"


def test_T06(load, out):
    d = load("checks")
    d["inputs"]["checks"]["value"].pop(0)
    assert out(d, "M03.readiness")["value"] == {
        "lower": None,
        "upper": 10800,
        "lower_inclusive": False,
        "upper_inclusive": True,
    }


def test_T07(load, out):
    d = load("checks")
    d["inputs"]["checks"]["value"] = []
    o = out(d, "M03.readiness")
    assert o["value"] is None and o["reason"] == "no_observations"


def test_T08(load, out):
    d = load("checks")
    d["inputs"]["checks"]["value"][0]["at"] = "elapsed.t4"
    assert out(d, "M03.readiness")["availability"] == "invalid"


def test_T09(load):
    c = evaluate(load("jet"))
    assert c["normalized"]["ref_flow"]["value"] == pytest.approx(
        2.777777777778e-10, rel=1e-10, abs=0
    )
    assert c["normalized"]["ref_current"]["value"] == pytest.approx(1e-6)
    assert c["outputs"]["M05.field"]["value"] == pytest.approx(80000)


def test_T10(load, out):
    assert out(load("jet"), "M05.ratio")["value"] == pytest.approx(
        1.587401052, rel=1e-8
    )


def test_T11(load, out):
    d = load("jet")
    d["inputs"]["test_flow"]["value"] = 1
    d["inputs"]["test_current"]["value"] = 2
    assert out(d, "M05.ratio")["value"] == pytest.approx(0.629960525, rel=1e-8)


def test_T12(load):
    o = evaluate(load("partial"))["outputs"]
    assert o["M05.field"]["value"] == 80000
    assert o["M05.ratio"]["reason"] == "test_current:unknown"
    assert o["M05.ratio"]["value"] is None


def test_T13(load, out):
    d = load("jet")
    d["inputs"]["test_current"]["value"] = 2
    o = out(d, "M05.ratio")
    assert o["value"] == pytest.approx(1) and o["unit"] == "dimensionless"


def test_T14(load):
    o = evaluate(load("mat"))["outputs"]
    assert o["M07.predicted_mass"]["value"] == pytest.approx(0.00005)
    assert o["M07.predicted_basis"]["value"] == pytest.approx(0.005)
    assert o["M07.predicted_mass"]["evidence_class"] == "theoretical_estimate"


@pytest.mark.parametrize("eps,microns", [(0.8, 25), (0.9, 50)])
def test_T15(load, out, eps, microns):
    d = load("mat")
    d["inputs"]["void_fraction"]["value"] = eps
    assert out(d, "M07.thickness")["value"] == pytest.approx(microns * 1e-6)


def test_T16(load, out):
    d = load("mat")
    assert out(d, "M08.void")["value"] == pytest.approx(0.8)
    assert any("algebra" in w for w in out(d, "M07.thickness")["warnings"])
    d["inputs"]["validation_target"] = {
        "value": "SYN-original",
        "source": "SYN-target",
        "origin": "design",
        "verification": "verified",
    }
    d["inputs"]["void_fraction"].update(origin="derived", ancestors=["SYN-original"])
    assert out(d, "M07.thickness")["reason"] == "circular_validation"


@pytest.mark.parametrize(
    "key,value,model",
    [
        ("void_fraction", 1, "M07.thickness"),
        ("capture", 101, "M07.predicted_mass"),
        ("dry_mass", -1, "M07.basis"),
    ],
)
def test_T17(load, out, key, value, model):
    d = load("mat")
    d["inputs"][key]["value"] = value
    o = out(d, model)
    assert o["availability"] == "invalid" and o["value"] is None


def test_T18(load, out):
    assert out(load("pressure"), "M11.entry")["value"] == pytest.approx(
        4925.090064, abs=0.001
    )


def test_T19(load, out):
    d = load("pressure")
    r = d["inputs"].pop("throat_radius")
    d["inputs"]["throat_diameter"] = dict(
        r, value=20, kind="throat_diameter", basis="connected_diameter"
    )
    d["inputs"]["wall_angle"]["value"] = 70
    assert out(d, "M11.entry")["value"] == pytest.approx(-4925.090064, abs=0.001)


def test_T20(load, out):
    d = load("pressure")
    d["inputs"]["wall_angle"]["value"] = 90
    assert abs(out(d, "M11.entry")["value"]) <= 1e-8


def test_T21(load, out):
    d = load("pressure")
    d["inputs"]["throat_radius"]["value"] = 0
    assert out(d, "M11.entry")["availability"] == "invalid"
    d = load("pressure")
    d["inputs"]["apparent_angle"] = dict(
        d["inputs"].pop("wall_angle"), kind="apparent_angle", basis="apparent_mat"
    )
    assert out(d, "M11.entry")["reason"] == "missing:wall_angle"


def test_T22(load, out):
    b = out(load("pressure"), "M11.ramp")["value"]
    assert (b["lower"], b["upper"]) == pytest.approx((98.0665, 196.133))
    assert not b["lower_inclusive"] and b["upper_inclusive"]


def test_T23(load, out):
    v = out(load("pair"), "M13.delta")["value"]
    assert v == {
        "lower": 108,
        "upper": None,
        "lower_inclusive": False,
        "upper_inclusive": False,
    }


def test_T24(load, out):
    d = load("pair")
    i = d["inputs"]
    i["ps_status"]["value"] = "censored"
    i["pet_status"]["value"] = "event"
    i["pet_time"] = dict(i.pop("ps_time"), value=20)
    assert out(d, "M13.delta")["value"] == {
        "upper": -100,
        "lower": None,
        "lower_inclusive": False,
        "upper_inclusive": False,
    }


def test_T25(load, out):
    d = load("pair")
    d["inputs"]["ps_status"]["value"] = "censored"
    del d["inputs"]["ps_time"]
    o = out(d, "M13.delta")
    assert o["reason"] == "both_censored" and o["value"] is None


@pytest.mark.parametrize(
    "key,status", [("controls_valid", "invalid"), ("full_window", "blocked")]
)
def test_T26(load, out, key, status):
    d = load("pair")
    d["inputs"][key]["value"] = False
    assert out(d, "M13.delta")["availability"] == status


@pytest.mark.parametrize(
    "change",
    [
        {"value": float("nan")},
        {"value": float("inf")},
        {"unit": None},
        {"basis": None, "value": 0.4, "unit": "%"},
    ],
)
def test_T27(load, change):
    d = load("mat")
    d["inputs"]["capture"].update(change)
    with pytest.raises(ContractError):
        evaluate(d)


def test_T28(load, out):
    d = load("partial")
    a = out(d, "M01.loading")
    d["inputs"]["polymer_mass"].update(value=600, unit="mg", original="600 mg")
    assert out(d, "M01.loading")["value"] == pytest.approx(a["value"])
    assert d["inputs"]["polymer_mass"]["original"] == "600 mg"


def test_T29(load):
    d = load("jet")
    d["mode"] = "research"
    o = evaluate(d)["outputs"]
    assert o["M05.ratio"]["availability"] == "blocked"
    assert o["M05.field"]["input_origins"] == ["assumed"]
    assert o["M05.field"]["output_origin"] == "derived"
    assert o["M05.field"]["calibration"] == "uncalibrated"
    assert any("Scenario" in w for w in o["M05.field"]["warnings"])

"""Synthetic in-memory probes of the research branch. Never export as observations."""

from dataclasses import replace

import pytest

from esresearch.domain.contract import ContractError
from esresearch.domain.status import Calibration
from esresearch.models import MODELS
from esresearch.workflows.evaluate import evaluate


@pytest.fixture
def observed(load):
    def record(name):
        d = load(name)
        # Exercise policy branches only. All fixture files remain synthetic.
        d.update(mode="research", synthetic=False, schema_version="1.1.0")
        for entry in d["inputs"].values():
            entry.update(origin="observed", verification="verified")
        return d

    return record


@pytest.mark.parametrize(
    "key,model",
    [
        ("closed_charge", "M01.wt"),
        ("complete_inventory", "M01.wt"),
        ("full_retention", "M01.wv"),
    ],
)
@pytest.mark.parametrize(
    "patch",
    [
        {"origin": "assumed"},
        {"origin": "reported"},
        {"verification": "provisional"},
        {"verification": "disputed"},
        {"value": False},
        {"value": None, "verification": "unknown", "reason": "not checked"},
    ],
)
def test_declaration_gates(observed, key, model, patch):
    d = observed("solution")
    d["inputs"][key].update(patch)
    results = evaluate(d)["outputs"]
    o = results.pop(model)
    assert (o["availability"], o["support"], o["value"]) == (
        "blocked",
        "not_applicable",
        None,
    )
    assert key in o["dependencies"]
    assert next(iter(results.values()))["support"] == "verified_observations"


def test_retained_route(observed, out):
    d = observed("solution")
    i = d["inputs"]
    del i["full_retention"]
    i["retained_polymer"] = dict(
        i["polymer_mass"],
        kind="retained_polymer",
        basis="retained_in_solution",
        source="SYN-recovered",
        value=0.5,
        original="0.5 g",
    )
    o = out(d, "M01.wv")
    assert o["value"] == pytest.approx(10)
    assert o["qualifiers"]["retention_basis"] == "retained_mass"
    assert o["support"] == "verified_observations"
    i["full_retention"] = dict(i["closed_charge"])
    assert out(d, "M01.wv")["reason"] == "retention_conflict"


def test_synthetic_and_teaching(load, observed, out):
    for name, value in (("M01.wt", 15), ("M01.wv", 12)):
        o = out(load("solution"), name)
        assert o["value"] == pytest.approx(value)
        assert o["support"] == "teaching_only"
        d = observed("solution")
        d["synthetic"] = True
        assert out(d, name)["support"] == "synthetic_only"
    assert (
        out(load("mat"), "M07.weighed_mass")["qualifiers"]["conditioning"]
        == "scenario_only"
    )


@pytest.mark.parametrize(
    "patch",
    [
        None,
        {"value": False},
        {"origin": "assumed"},
        {"verification": "provisional"},
        {"verification": "disputed"},
        {"value": None, "verification": "unknown", "reason": "no log"},
    ],
)
def test_conditioning_chain(observed, patch):
    d = observed("mat")
    if patch is None:
        del d["inputs"]["conditioned"]
    else:
        d["inputs"]["conditioned"].update(patch)
    o = evaluate(d)["outputs"]
    for key in ("M07.weighed_mass", "M07.basis", "M07.thickness", "M08.void"):
        assert o[key]["availability"] == "blocked"
        assert o[key]["value"] is None
        assert o[key]["qualifiers"]["conditioning"] == "unconfirmed"
        assert "conditioned" in o[key]["dependencies"]
    assert o["M07.predicted_mass"]["value"] == pytest.approx(5e-5)
    assert o["M07.predicted_basis"]["value"] == pytest.approx(0.005)
    assert "conditioned" not in o["M07.predicted_basis"]["dependencies"]


def test_dry_support(observed):
    d = observed("mat")
    before = evaluate(d)["outputs"]
    assert before["M08.void"]["support"] == "conditional"
    d["inputs"]["thickness"]["method"] = "SYN-load"
    o = evaluate(d)["outputs"]
    for k, expected in (
        ("M07.weighed_mass", 5e-5),
        ("M07.basis", 0.005),
        ("M07.thickness", 25e-6),
        ("M08.void", 0.8),
    ):
        assert o[k]["support"] == "verified_observations"
        assert o[k]["value"] == pytest.approx(expected)
        assert o[k]["qualifiers"]["conditioning"] == "verified_declaration"
        assert o[k]["output_origin"] == "derived"
    assert o["M07.thickness"]["calibration"] == "uncalibrated"
    d["inputs"]["dry_mass"]["origin"] = "simulated"
    o = evaluate(d)["outputs"]
    assert o["M07.basis"]["support"] == o["M07.thickness"]["support"] == "conditional"
    assert o["M08.void"]["availability"] == "blocked"
    assert o["M07.weighed_mass"]["support"] == "verified_observations"


@pytest.mark.parametrize(
    "origin,state",
    [
        ("assumed", "verified"),
        ("observed", "provisional"),
        ("derived", "verified"),
        ("literature", "verified"),
        ("design", "verified"),
        ("reported", "verified"),
    ],
)
def test_preview_axes(observed, out, origin, state):
    d = observed("mat")
    d["inputs"]["capture"].update(origin=origin, verification=state)
    o = out(d, "M07.predicted_mass")
    assert o["support"] == "conditional" and o["availability"] == "available"
    assert (
        o["calibration"] == "uncalibrated"
        and o["evidence_class"] == "theoretical_estimate"
    )
    assert origin in o["input_origins"] and state in o["input_verification"]
    d["inputs"]["capture"]["verification"] = "disputed"
    assert out(d, "M07.predicted_mass")["availability"] == "blocked"


def test_card_calibration_independent():
    card = MODELS["M07.thickness"].card
    other = replace(card, calibration=Calibration.NONE)
    assert other.evidence == card.evidence and other.calibration != card.calibration


def target(value):
    return {
        "source": "SYN-request",
        "origin": "design",
        "verification": "verified",
        "value": value,
    }


@pytest.mark.parametrize(
    "route",
    ["direct", "transitive", "common_parent", "inverse", "conditioning", "void"],
)
def test_overlap(observed, out, route):
    d = observed("mat")
    i = d["inputs"]
    model = "M07.thickness"
    i["validation_target"] = target("SYN-target")
    if route == "direct":
        i["area"]["source"] = "SYN-target"
    elif route == "transitive":
        i["void_fraction"].update(
            origin="derived", ancestors=[i["feed_time"]["source"]]
        )
        i["feed_time"]["ancestors"] = ["SYN-target"]
    elif route == "common_parent":
        i["validation_target"]["ancestors"] = ["SYN-common"]
        i["solid_density"]["ancestors"] = ["SYN-common"]
    elif route == "inverse":
        i["void_fraction"]["ancestors"] = [i["thickness"]["source"]]
    elif route == "conditioning":
        i["conditioned"]["source"] = "SYN-target"
    else:
        model = "M08.void"
        i["void_validation_target"] = target(i["thickness"]["source"])
    o = out(d, model)
    assert o["availability"] == "invalid" and o["reason"] == "circular_validation"
    assert o["value"] is None


def test_provenance_limits(observed, out):
    d = observed("mat")
    i = d["inputs"]
    i["validation_target"] = target("SYN-external")
    i["void_fraction"]["origin"] = "derived"
    assert out(d, "M07.thickness")["reason"] == "missing_ancestry"
    i["void_fraction"]["ancestors"] = ["SYN-unseen"]
    o = out(d, "M07.thickness")
    assert o["qualifiers"]["validation_screen"] == "no_declared_overlap"
    assert "independence_unverified" in o["limitations"]
    assert o["support"] == "conditional" and o["calibration"] == "uncalibrated"
    i["validation_target"]["verification"] = "provisional"
    assert out(d, "M07.thickness")["reason"] == "unverified_target"
    i["validation_target"]["verification"] = "verified"
    i["void_fraction"]["verification"] = "provisional"
    assert out(d, "M07.thickness")["reason"] == "unverified_ancestry"


def test_cycles_and_algebra(observed, out):
    d = observed("mat")
    i = d["inputs"]
    i["void_fraction"]["ancestors"] = [i["thickness"]["source"]]
    o = out(d, "M07.thickness")
    assert (
        o["qualifiers"]["validation_screen"] == "algebra_only"
        and o["support"] == "conditional"
    )
    i["thickness"]["ancestors"] = [i["void_fraction"]["source"]]
    assert out(d, "M07.thickness")["reason"] == "cyclic_ancestry"
    i["thickness"]["ancestors"] = ["SYN-parent"] * 2
    with pytest.raises(ContractError):
        evaluate(d)


def test_ancestor_is_not_authentication(observed, out):
    d = observed("mat")
    i = d["inputs"]
    i["dry_mass"]["ancestors"] = ["SYN-external"]
    assert out(d, "M07.basis")["support"] == "conditional"
    i["validation_target"] = target("SYN-Y")
    i["validation_target"]["origin"] = "derived"
    assert out(d, "M07.thickness")["reason"] == "missing_ancestry"

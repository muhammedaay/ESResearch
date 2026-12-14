"""Additional failure modes found during Phase 01 review."""

import pytest

from esresearch.adapters.records import decode
from esresearch.domain.contract import ContractError
from esresearch.workflows.evaluate import evaluate


def test_numeric_underflow_is_not_an_observed_zero():
    with pytest.raises(ContractError):
        decode(b"1e-999")


def test_configured_criterion(load):
    d = load("checks")
    d["criterion"].update(
        independence_rule="SYN-I", success_rule="SYN-S", failure_rule="SYN-F"
    )
    assert evaluate(d)["procedure_review"] == "configured_not_evaluated"


def test_scenario_declaration_is_not_current_evidence(load, out):
    d = load("jet")
    d["mode"] = "research"
    for item in d["inputs"].values():
        item.update(origin="observed", method="SYN-measurement")
    d["inputs"]["credible_current"]["origin"] = "assumed"
    assert out(d, "M05.ratio")["availability"] == "blocked"


def test_no_implicit_observations(load, out):
    d = load("pair")
    d["mode"] = "research"
    assert out(d, "M13.delta")["availability"] == "blocked"
    d = load("mat")
    d["mode"] = "research"
    assert out(d, "M07.weighed_mass")["availability"] == "blocked"
    assert out(d, "M07.predicted_mass")["evidence_class"] == "theoretical_estimate"


def test_incompatible_jet_regime(load, out):
    d = load("jet")
    d["inputs"]["comparable_jets"]["value"] = False
    assert out(d, "M05.ratio")["availability"] == "outside_domain"


def test_missing_unit_rejected(load):
    d = load("mat")
    del d["inputs"]["dry_mass"]["unit"]
    with pytest.raises(ContractError):
        evaluate(d)


def test_no_promotion(load):
    d = load("jet")
    d["calibration"] = "independently_validated"
    with pytest.raises(ContractError):
        evaluate(d)


def test_zero_feed(load, out):
    d = load("mat")
    d["inputs"]["feed_time"]["value"] = 0
    assert out(d, "M07.predicted_mass")["value"] == 0
    assert out(d, "M07.weighed_mass")["value"] > 0


def test_incompatible_session(load):
    d = load("checks")
    d["lineage"] = {
        "lots": ["SYN-L1"],
        "runs": ["SYN-R1"],
        "depositions": ["SYN-D1", "SYN-D2"],
    }
    assert evaluate(d)["outputs"]["M03.active"]["value"] == 7200
    d["lineage"]["depositions"].append("SYN-D1")
    with pytest.raises(ContractError):
        evaluate(d)

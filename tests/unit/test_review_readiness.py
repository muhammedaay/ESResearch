"""Window and censoring oracles. Generated records exist only in memory."""

import pytest

from esresearch.domain.contract import ContractError
from esresearch.workflows.evaluate import evaluate


@pytest.fixture
def history(load):
    d = load("checks")
    d.update(schema_version="1.1.0", mode="research", synthetic=False)
    i = d["inputs"]
    i["observation_end"] = dict(i["elapsed.t4"], source="SYN-end")
    i["mixing_complete"] = dict(i["rule"], value=True, source="SYN-declaration")
    for entry in i.values():
        entry["origin"] = "observed"
    return d


@pytest.mark.parametrize(
    "patch",
    [
        None,
        {"value": False},
        {"origin": "assumed"},
        {"verification": "provisional"},
        {"verification": "disputed"},
        {"value": None, "reason": "missing log", "verification": "unknown"},
    ],
)
def test_recorded_only(history, out, patch):
    i = history["inputs"]
    if patch is None:
        i.pop("mixing_complete")
    else:
        i["mixing_complete"].update(patch)
    o = out(history, "M03.active")
    assert o["value"] == 7200 and o["qualifiers"]["mixing_history"] == "recorded_only"
    assert o["support"] == "conditional"
    assert out(history, "M03.readiness")["value"]["upper"] == 10800
    i["mixing"]["value"] = []
    assert out(history, "M03.active")["reason"] == "empty_unconfirmed_history"


def test_confirmed_window(history, out):
    i = history["inputs"]
    i["observation_end"].update(value=240, unit="min", original="240 min")
    o = out(history, "M03.active")
    assert o["value"] == 7200 and o["support"] == "verified_observations"
    assert o["qualifiers"]["mixing_history"] == "confirmed_through_end"
    assert out(history, "M03.readiness")["value"] == {
        "lower": 7200,
        "upper": 10800,
        "lower_inclusive": False,
        "upper_inclusive": True,
    }
    i["mixing"]["value"] = []
    assert out(history, "M03.active")["value"] == 0
    del i["mixing"]
    assert out(history, "M03.active")["reason"] == "missing:mixing"


def test_absent_window(history, load, out):
    del history["inputs"]["observation_end"]
    assert out(history, "M03.active")["qualifiers"]["mixing_history"] == "recorded_only"
    assert out(history, "M03.readiness")["support"] == "conditional"
    legacy = load("checks")
    assert out(legacy, "M03.active")["value"] == 7200
    legacy["inputs"]["mixing_complete"] = history["inputs"]["mixing_complete"]
    with pytest.raises(ContractError, match="1.1.0"):
        evaluate(legacy)


def test_synthetic_history(history, out):
    history["synthetic"] = True
    o = out(history, "M03.active")
    assert (
        o["support"] == "synthetic_only"
        and o["qualifiers"]["mixing_history"] == "recorded_only"
    )


@pytest.mark.parametrize(
    "end,active,ready",
    [
        (3, "available", "invalid"),
        (2, "invalid", "invalid"),
        (-1, "invalid", "invalid"),
        (4, "available", "available"),
    ],
)
def test_horizon(history, end, active, ready):
    history["inputs"]["observation_end"]["value"] = end
    o = evaluate(history)["outputs"]
    assert o["M03.active"]["availability"] == active
    assert o["M03.readiness"]["availability"] == ready


def test_horizon_missing_or_disputed(history, out):
    end = history["inputs"]["observation_end"]
    end["verification"] = "disputed"
    for key in history["requests"]:
        assert out(history, key)["availability"] == "blocked"
    end.update(verification="unknown", value=None, reason="not recorded")
    assert out(history, "M03.readiness")["reason"] == "observation_end:unknown"


def test_overlap_and_adjacency(history, out):
    periods = history["inputs"]["mixing"]["value"]
    periods[1]["start"] = "elapsed.t0"
    assert out(history, "M03.active")["reason"] == "invalid_mixing_order"
    assert out(history, "M03.readiness")["availability"] == "available"
    periods[1]["start"] = "elapsed.t1"
    assert out(history, "M03.active")["value"] == 10800
    periods[1]["stop"] = "elapsed.t1"
    assert out(history, "M03.active")["availability"] == "invalid"
    periods[1]["stop"] = "elapsed.unrecorded"
    assert out(history, "M03.active")["availability"] == "blocked"


@pytest.mark.parametrize(
    "outcomes,reason,bounds",
    [
        (["missing"] * 3, "no_observations", None),
        (["fail", "pass", "missing"], "unconfirmed_pass", None),
        (["pass", "missing", "fail"], "reversal_after_pass", None),
        (["fail", "missing", "missing"], None, (7200, None)),
        (["missing", "pass", "pass"], None, (None, 10800)),
        (["pass", "missing", "pass"], None, (None, 7200)),
    ],
)
def test_censored_checks(history, out, outcomes, reason, bounds):
    for row, state in zip(history["inputs"]["checks"]["value"], outcomes, strict=True):
        row["outcome"] = state
    o = out(history, "M03.readiness")
    assert o["reason"] == reason
    if reason:
        assert o["value"] is None
    else:
        assert o["value"] == {
            "lower": bounds[0],
            "upper": bounds[1],
            "lower_inclusive": False,
            "upper_inclusive": bounds[1] is not None,
        }


def test_missing_rule_and_observations(history, out):
    i = history["inputs"]
    i["rule"]["origin"] = "assumed"
    assert (
        out(history, "M03.readiness")["reason"] == "verified_observation_required:rule"
    )
    del i["checks"]
    assert out(history, "M03.readiness")["reason"] == "missing:checks"
    assert out(history, "M03.active")["value"] == 7200

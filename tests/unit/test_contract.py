import copy
import math

import pint
import pytest

from esresearch.domain.contract import ContractError
from esresearch.domain.units import SPECS, normalize, registry
from esresearch.models import MODELS
from esresearch.workflows.evaluate import evaluate


def test_independent_dimensions():
    u = registry()
    assert (u.kg / u.m**3).dimensionality == u("g/dL").dimensionality
    assert (u.volt / u.m).dimensionality == u("kV/cm").dimensionality
    assert ((u.N / u.m) * (u.F / u.m) * (u.m**3 / u.s / u.A) ** 2).dimensionality == (
        u.m**3
    ).dimensionality
    assert (u.m**3 / u.s * (u.kg / u.m**3) * u.s).dimensionality == u.kg.dimensionality
    assert (u.kg / u.m**2 / (u.kg / u.m**3)).dimensionality == u.m.dimensionality
    assert (u.N / u.m / u.m).dimensionality == u.Pa.dimensionality
    assert (
        (u.kg / u.m**3) * (u.m / u.s**2) * u.m
    ).dimensionality == u.Pa.dimensionality
    with pytest.raises(pint.DimensionalityError):
        u.Quantity(1, "V").to("A")


def test_registry():
    assert registry() is registry()
    for kind, spec in SPECS.items():
        for unit in spec.units:
            assert normalize(kind, 1, unit).check(spec.si)


def test_semantics():
    assert normalize("temperature", 20, "°C").magnitude == pytest.approx(293.15)
    assert normalize("delta_temperature", 20, "delta_degC").magnitude == 20
    assert normalize("rotation_rate", 60, "rpm").magnitude == 1
    assert normalize("angular_velocity", 2 * math.pi, "rad/s").magnitude == 2 * math.pi
    assert normalize("wall_angle", 90, "°").magnitude == pytest.approx(math.pi / 2)
    assert normalize("capture", 50, "%").magnitude == 0.5


@pytest.mark.parametrize(
    "kind,unit",
    [
        ("current", "V"),
        ("temperature", "delta_degC"),
        ("delta_temperature", "°C"),
        ("rotation_rate", "rad/s"),
        ("angular_velocity", "rpm"),
        ("feed_concentration", "%"),
        ("wall_angle", "fraction"),
        ("dry_mass", "kg;import os"),
        ("liquid_density", ""),
    ],
)
def test_incompatible(kind, unit):
    with pytest.raises(ContractError):
        normalize(kind, 1, unit)


@pytest.mark.parametrize(
    "patch",
    [
        {"kind": "charged_volume"},
        {"basis": "added_solvent"},
        {"value": True},
        {"value": "1"},
        {"unit": "mL/h"},
        {"unknown": 1},
        {"origin": "verified"},
        {"verification": "available"},
        {"source": ""},
        {"value": None},
        {"std_u": -1},
    ],
)
def test_bad_envelope(load, patch):
    d = load("solution")
    d["inputs"]["final_volume"].update(patch)
    with pytest.raises(ContractError):
        evaluate(d)


def test_missing_below_detection(load, out):
    d = load("jet")
    x = d["inputs"]["test_current"]
    x.update(
        value=None,
        verification="below_detection",
        reason="instrument floor",
        limit=0.01,
    )
    assert out(d, "M05.ratio")["reason"] == "test_current:below_detection"
    x.pop("limit")
    with pytest.raises(ContractError):
        evaluate(d)


def test_independent_axes_and_immutable_input(load):
    d = load("partial")
    d["inputs"]["polymer_mass"].update(verification="provisional", origin="reported")
    before = copy.deepcopy(d)
    o = evaluate(d)["outputs"]["M01.loading"]
    assert d == before
    assert o["input_origins"] == ["assumed", "reported"]
    assert o["input_verification"] == ["provisional", "verified"]
    assert (o["availability"], o["evidence_class"], o["calibration"]) == (
        "available",
        "direct_calculation",
        "not_applicable",
    )
    d["inputs"]["polymer_mass"]["verification"] = "disputed"
    assert evaluate(d)["outputs"]["M01.loading"]["availability"] == "blocked"


def test_criterion_is_never_approval(load):
    d = load("checks")
    for n in [None, 2, 3, 5]:
        d["criterion"]["target"] = n
        assert evaluate(d)["procedure_review"] == "pending_definition"
    d["criterion"]["revision"] = "other"
    with pytest.raises(ContractError):
        evaluate(d)
    d.pop("criterion")
    assert evaluate(d)["procedure_review"] == "not_evaluated"


def test_criterion_positive_integer(load):
    d = load("checks")
    d["criterion"]["target"] = True
    with pytest.raises(ContractError):
        evaluate(d)


def test_session_timestamp(load):
    d = load("checks")
    d["session"]["first_contact"] = "2025-01-01T08:00:00"
    with pytest.raises(ContractError):
        evaluate(d)


def test_all_cards_exercised(load):
    covered = set()
    for name in ("partial", "jet", "solution", "checks", "mat", "pressure", "pair"):
        d = load(name)
        assert d["synthetic"] and d["mode"] == "teaching"
        for key, o in evaluate(d)["outputs"].items():
            if o["availability"] == "available":
                covered.add(key)
            assert all(o["model"].values())
            assert o["calibration"] in ("not_applicable", "uncalibrated")
    assert covered == set(MODELS)

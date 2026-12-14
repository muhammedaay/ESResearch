"""Presentation descriptors, reconciled at import with the installed catalogue."""

import json
from dataclasses import asdict
from pathlib import Path

from esresearch.domain.contract import (
    EMPTY,
    EVENTS,
    FACTS,
    FLAGS,
    SCHEMA,
    expected_kind,
)
from esresearch.domain.status import Origin, Verification
from esresearch.domain.units import SPECS
from esresearch.models import MODELS

FAMILIES = {
    "M01": "Solution science",
    "M03": "Mixing & readiness",
    "M05": "Electrospinning",
    "M07": "Deposition & membrane",
    "M08": "Membrane structure",
    "M11": "Pressure",
    "M13": "Directional transport",
}
FEED = "feed_flow feed_concentration feed_time capture"
NET = "dry_mass area conditioned"
HEAD = "liquid_density gravity datum"
ROWS = {
    "M01.loading": ("Solvent loading", "partial", "polymer_mass charged_volume"),
    "M01.wt": (
        "Charge mass fraction",
        "solution",
        "polymer_mass component.solvent complete_inventory closed_charge",
    ),
    "M01.wv": (
        "Final concentration",
        "solution",
        "final_volume ?retained_polymer ?polymer_mass ?full_retention",
    ),
    "M03.active": (
        "Active mixing time",
        "checks_window",
        "elapsed.* mixing ?mixing_complete ?observation_end ?temperature ?rotation_rate",
    ),
    "M03.readiness": (
        "Readiness interval",
        "checks_window",
        "rule elapsed.* checks ?observation_end ?temperature ?rotation_rate",
    ),
    "M05.field": ("Nominal electric field", "partial", "voltage gap"),
    "M05.ratio": (
        "Wet jet radius ratio",
        "jet",
        "ref_flow ref_current ref_tension ?ref_permittivity test_flow test_current test_tension ?test_permittivity same_medium comparable_jets credible_current",
    ),
    "M07.predicted_mass": ("Predicted dry mass", "mat", FEED),
    "M07.weighed_mass": ("Weighed dry mass", "mat", "dry_gross tare conditioned"),
    "M07.predicted_basis": ("Predicted basis weight", "mat", FEED + " area"),
    "M07.basis": ("Dry basis weight", "mat", NET),
    "M07.thickness": (
        "Envelope thickness",
        "mat",
        NET + " solid_density void_fraction ?validation_target",
    ),
    "M08.void": (
        "Void fraction",
        "mat",
        NET + " thickness solid_density mat_present ?void_validation_target",
    ),
    "M11.entry": (
        "Capillary entry pressure",
        "pressure",
        "wall_angle surface_tension ?throat_radius ?throat_diameter ?apparent_angle",
    ),
    "M11.head": ("Hydrostatic pressure", "pressure", HEAD + " head"),
    "M11.ramp": (
        "Breakthrough bracket",
        "pressure",
        HEAD + " dwell resolution ?last_no ?first_yes ?ramp_complete",
    ),
    "M13.delta": (
        "Directional arrival contrast",
        "pair",
        "window ps_mat ps_coupon ps_status ?ps_time pet_mat pet_coupon pet_status ?pet_time matched_protocol controls_valid fresh_siblings full_window",
    ),
}
assert set(ROWS) == set(MODELS) and len(ROWS) == 17


def descriptor(key):
    if key not in FACTS:
        kind = expected_kind(key)
        spec = SPECS[kind]
        return dict(kind=kind, basis=spec.basis, units=spec.units)
    options = (
        ["true", "false"]
        if key in FLAGS
        else ["event", "censored", "missing", "invalid"]
        if key in EVENTS
        else []
    )
    return dict(options=options)


def page(model):
    title, fixture, names = ROWS[model]
    sample = json.loads(
        (
            Path(__file__).resolve().parents[1]
            / "fixtures"
            / "synthetic"
            / (fixture + ".json")
        ).read_bytes()
    )["inputs"]
    fields = {}
    initial = {}
    for name in names.split():
        keys = (
            [k for k in sample if k.startswith("elapsed.")]
            if name == "elapsed.*"
            else [name.lstrip("?")]
        )
        for k in keys:
            fields[k] = dict(descriptor(k), optional=name.startswith("?"))
            if k in sample:
                initial[k] = sample[k]
    card = asdict(MODELS[model].card)
    assert card["id"] == model
    return dict(
        title=title,
        group=FAMILIES[model[:3]],
        card=card,
        fields=fields,
        initial=initial,
    )


PAGES = {k: page(k) for k in ROWS}
CATALOG = dict(
    pages=PAGES,
    origins=list(Origin),
    states=list(Verification),
    empty=sorted(EMPTY),
    schema=SCHEMA,
)

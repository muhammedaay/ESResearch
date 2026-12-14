"""Pure evaluation. No implicit file reads, persistent state or network access."""

import math
from dataclasses import asdict

from ..domain.contract import parse
from ..domain.model import Context, scalar
from ..domain.status import Availability as A
from ..domain.status import Unavailable
from ..domain.units import REGISTRY_VERSION
from ..models import MODELS


def review_state(criterion):
    if criterion is None:
        return "not_evaluated"
    complete = all(
        criterion.get(k) is not None
        for k in ("target", "independence_rule", "success_rule", "failure_rule")
    )
    return "configured_not_evaluated" if complete else "pending_definition"


def evaluate(doc):
    values, normalized = parse(doc, MODELS)
    outputs = {}
    for key in doc["requests"]:
        m = MODELS[key]
        c = Context(doc, values)
        reason = None
        value = None
        try:
            result = m.compute(c)
            value = result if isinstance(result, dict) else scalar(result, m.card.unit)
            availability = A.AVAILABLE
        except Unavailable as exc:
            availability = exc.state
            reason = exc.reason
        except ArithmeticError as exc:
            availability = A.OUTSIDE
            reason = f"numerical_failure:{type(exc).__name__}"
        origins = sorted({x["origin"] for x in c.used.values() if x["origin"]})
        verification = sorted({x["verification"] for x in c.used.values()})
        if doc["synthetic"]:
            c.warn("Synthetic data. Exclude from experimental evidence.")
        if doc["mode"] == "teaching":
            c.warn("Teaching illustration only.")
        if set(origins) & {"assumed", "design", "simulated"}:
            c.warn("Scenario inputs present.")
        if "provisional" in verification:
            c.warn("Provisional input. Review before interpretation.")
        if "reported" in origins:
            c.warn("Reported input. Check source before interpretation.")
        outputs[key] = {
            "availability": availability.value,
            "reason": reason,
            "support": c.support(availability).value,
            "limitations": sorted(c.limitations),
            "qualifiers": c.qualifiers,
            "value": value,
            "unit": m.card.unit,
            "output_origin": "derived" if availability == A.AVAILABLE else None,
            "input_origins": origins,
            "input_verification": verification,
            "evidence_class": m.card.evidence.value,
            "calibration": m.card.calibration.value,
            "dependencies": c.used,
            "warnings": c.warnings,
            "model": asdict(m.card),
        }
    return {
        "registry_version": REGISTRY_VERSION,
        "mode": doc["mode"],
        "synthetic": doc["synthetic"],
        "procedure_review": review_state(doc.get("criterion")),
        "normalized": normalized,
        "outputs": outputs,
    }


def compare(old, new, path=""):
    """Compare unrounded results. Relative tolerance only to preserve signs near zero."""
    if isinstance(old, dict) and isinstance(new, dict):
        return [
            j
            for k in sorted(set(old) | set(new))
            for j in (
                [path + "/" + k]
                if k not in old or k not in new
                else compare(old[k], new[k], path + "/" + k)
            )
        ]
    if isinstance(old, float) and isinstance(new, float):
        return [] if math.isclose(old, new, rel_tol=1e-12, abs_tol=0) else [path]
    return [] if old == new and type(old) is type(new) else [path]

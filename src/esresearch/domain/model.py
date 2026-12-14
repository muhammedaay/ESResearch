"""Shared contracts for pure, dependency-tracked calculations."""

import math
from collections.abc import Callable
from dataclasses import dataclass

from .status import Availability as A
from .status import Calibration, Evidence, Support, Unavailable, require


@dataclass(frozen=True)
class Card:
    id: str
    unit: str
    evidence: Evidence
    equation: str
    reference: str
    assumptions: str
    tests: str
    calibration: Calibration
    version: str


@dataclass(frozen=True)
class Model:
    card: Card
    compute: Callable


def model(
    name,
    unit,
    evidence,
    equation,
    reference,
    tests,
    *,
    calibration=Calibration.NONE,
    version="1.0.0",
):
    def wrap(fn):
        return Model(
            Card(
                name,
                unit,
                evidence,
                equation,
                reference,
                fn.__doc__.strip(),
                tests,
                calibration,
                version,
            ),
            fn,
        )

    return wrap


class Context:
    """One per output. A failed calculation cannot pollute another's provenance."""

    def __init__(self, doc, values):
        self.doc = doc
        self.values = values
        self.used = {}
        self.warnings = []
        self.qualifiers = {}
        self.limitations = set()

    def support(self, availability):
        if availability != A.AVAILABLE:
            return Support.UNAVAILABLE
        if self.doc["mode"] == "teaching":
            return Support.TEACHING
        if self.doc["synthetic"]:
            return Support.SYNTHETIC
        if self.limitations or not self.used:
            return Support.CONDITIONAL
        return Support.OBSERVED

    def observed(self, k):
        item = self.doc["inputs"].get(k, {})
        return (
            item.get("origin") == "observed" and item.get("verification") == "verified"
        )

    def has(self, k):
        return k in self.values

    def track(self, k):
        item = self.doc["inputs"].get(k)
        self.used[k] = (
            {key: item[key] for key in ("origin", "verification", "source")}
            if item
            else {"origin": None, "verification": "unknown", "source": None}
        )
        if item and item.get("ancestors"):
            self.limitations.add(f"ancestry_not_authenticated:{k}")
            self.used[k]["ancestors"] = list(item["ancestors"])
        if not self.observed(k):
            self.limitations.add(f"unverified_observation:{k}")
        return item

    def read(self, k, *, measured=False):
        item = self.track(k)
        if not item:
            raise Unavailable(f"missing:{k}")
        state = item["verification"]
        if state == "invalid":
            raise Unavailable(f"invalid:{k}", A.INVALID)
        if self.values[k] is None or state == "disputed":
            raise Unavailable(f"{k}:{state}")
        if measured and self.doc["mode"] == "research":
            require(
                self.observed(k),
                f"verified_observation_required:{k}",
                A.BLOCKED,
            )
        return self.values[k]

    def q(self, k, *, positive=False, nonnegative=False, measured=False):
        x = self.read(k, measured=measured)
        if positive:
            require(x.magnitude > 0, f"positive_required:{k}")
        if nonnegative:
            require(x.magnitude >= 0, f"nonnegative_required:{k}")
        return x

    def flag(self, k, reason=None, state=A.BLOCKED, *, measured=False):
        require(self.read(k, measured=measured), reason or f"confirm:{k}", state)

    def warn(self, msg):
        if msg not in self.warnings:
            self.warnings.append(msg)


def scalar(value, unit):
    result = float(value.to(unit).magnitude)
    require(math.isfinite(result), "nonfinite_result", A.OUTSIDE)
    return result


def interval(unit, lower=None, upper=None, *, lower_closed=False, upper_closed=True):
    require(lower is not None or upper is not None, "no_bounds", A.BLOCKED)
    return {
        "lower": scalar(lower, unit) if lower is not None else None,
        "upper": scalar(upper, unit) if upper is not None else None,
        "lower_inclusive": lower is not None and lower_closed,
        "upper_inclusive": upper is not None and upper_closed,
    }

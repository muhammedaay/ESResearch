"""Uniform potential gradient and a relative liquid-jet scale."""

import math

from ..domain.model import model
from ..domain.status import Availability as A
from ..domain.status import Calibration, require
from ..domain.status import Evidence as E
from ..domain.units import registry


@model(
    "M05.field",
    "V/m",
    E.THEORY,
    "abs(delta_V) / gap",
    "Mean potential gradient along electrode gap",
    "T09,T12",
    calibration=Calibration.UNCALIBRATED,
)
def field(c):
    """Uniform-field approximation. Excludes local tip enhancement and cone onset."""
    return abs(c.q("voltage")) / c.q("gap", positive=True)


@model(
    "M05.ratio",
    "dimensionless",
    E.THEORY,
    "[(gamma2/gamma1)(epsilon2/epsilon1)(Q2/Q1)^2(I1/I2)^2]^(1/3)",
    "Fridrikh et al. (2003) Eq. 3, doi:10.1103/PhysRevLett.90.144502. Common prefactor cancels.",
    "T09-T13,T29",
    calibration=Calibration.UNCALIBRATED,
)
def ratio(c):
    """Stable comparable single jets with common geometry factor. Current magnitude must exclude leakage. Evaporation and elasticity limit the wet scaling. Never a dry diameter."""
    c.flag("comparable_jets", "incomparable_jets", A.OUTSIDE, measured=True)
    c.flag("credible_current", "unverified_current_channel", measured=True)

    def pair(k):
        return [
            c.q(f"{side}_{k}", positive=True, measured=True).magnitude
            for side in ("test", "ref")
        ]

    def difference(k):
        x, y = pair(k)
        return math.log(x) - math.log(y)

    terms = [difference("tension"), 2 * difference("flow"), -2 * difference("current")]
    if c.has("same_medium") and c.read("same_medium", measured=True):
        if c.has("test_permittivity") or c.has("ref_permittivity"):
            x, y = pair("permittivity")
            require(math.isclose(x, y, rel_tol=1e-12), "inconsistent_medium")
        c.warn("Equal exterior permittivity explicitly declared.")
    else:
        terms.append(difference("permittivity"))
    if c.doc["mode"] == "research":
        for key in ("test_current", "ref_current"):
            require(
                c.doc["inputs"][key].get("method"),
                f"document_current_method:{key}",
                A.BLOCKED,
            )
    result = math.exp(math.fsum(terms) / 3)
    require(result > 0, "ratio_underflow", A.OUTSIDE)
    return registry().Quantity(result, "dimensionless")

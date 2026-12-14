"""Mass definitions. No implicit density or volume additivity."""

import math

from ..domain.model import model
from ..domain.status import Availability as A
from ..domain.status import Evidence as E
from ..domain.status import require
from ..domain.units import registry


@model(
    "M01.loading",
    "kg/m^3",
    E.DIRECT,
    "m_polymer / V_charged",
    "Definition per volume of added solvent",
    "T01,T03,T28",
)
def loading(c):
    """Charged-solvent basis only. Solvent volume excludes polymer."""
    return c.q("polymer_mass", nonnegative=True) / c.q("charged_volume", positive=True)


@model(
    "M01.wt",
    "percent",
    E.DIRECT,
    "100 m_polymer / (m_polymer + sum m_other)",
    "Closed-charge mass balance",
    "T01,T02,T03",
    version="1.1.0",
)
def wt(c):
    """Research requires observed, verified charge closure, inventory and masses including additives. No inference after loss."""
    c.flag("closed_charge", measured=True)
    c.flag("complete_inventory", measured=True)
    m = c.q("polymer_mass", nonnegative=True, measured=True)
    keys = sorted(k for k in c.values if k.startswith("component."))
    require(keys, "missing:component_masses", A.BLOCKED)
    total = math.fsum(
        [m.magnitude]
        + [c.q(k, nonnegative=True, measured=True).magnitude for k in keys]
    )
    require(total > 0, "zero_total_mass")
    return m / registry().Quantity(total, "kg")


@model(
    "M01.wv",
    "g/dL",
    E.DIRECT,
    "m_retained[g] / V_final[dL]",
    "Mass per 100 mL final solution",
    "T01,T02",
    version="1.1.0",
)
def wv(c):
    """Research requires measured final volume and either measured retained mass or measured charge with observed, verified full retention. g/dL is g per 100 mL."""
    volume = c.q("final_volume", positive=True, measured=True)
    if c.has("retained_polymer"):
        m = c.q("retained_polymer", nonnegative=True, measured=True)
        c.qualifiers["retention_basis"] = "retained_mass"
        if c.has("polymer_mass"):
            initial = c.q("polymer_mass", nonnegative=True)
            equal = math.isclose(m.magnitude, initial.magnitude, rel_tol=1e-12)
            require(m <= initial or equal, "retained_mass_exceeds_charge")
            if c.has("full_retention") and c.read("full_retention"):
                require(equal, "retention_conflict")
    else:
        c.qualifiers["retention_basis"] = "declared_full_retention"
        c.flag("full_retention", measured=True)
        c.warn("Complete polymer retention declared. Check for sampling or loss.")
        m = c.q("polymer_mass", nonnegative=True, measured=True)
    return m / volume

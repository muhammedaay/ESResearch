"""Keep theoretical delivery, independent weighing and net inputs separate."""

from ..domain.model import model
from ..domain.provenance import screen
from ..domain.status import Availability as A
from ..domain.status import Calibration, require
from ..domain.status import Evidence as E
from ..domain.units import registry


@model(
    "M07.predicted_mass",
    "kg",
    E.THEORY,
    "eta Q c_final t",
    "Integrate dm/dt = eta Q c_final from zero",
    "T14,T17",
    calibration=Calibration.UNCALIBRATED,
)
def predicted_mass(c):
    """Constant inputs, dry solids per final volume and common capture footprint. Active feed time only."""
    eff = c.q("capture", nonnegative=True)
    require(eff.magnitude <= 1, "capture_above_one")
    vals = [
        eff,
        c.q("feed_flow", nonnegative=True),
        c.q("feed_concentration", nonnegative=True),
        c.q("feed_time", nonnegative=True),
    ]
    result = vals[0] * vals[1] * vals[2] * vals[3]
    require(
        result.magnitude or any(v.magnitude == 0 for v in vals),
        "mass_underflow",
        A.OUTSIDE,
    )
    return result


def conditioning(c):
    c.qualifiers["conditioning"] = "unconfirmed"
    c.flag("conditioned", "dry_conditioning_unconfirmed", measured=True)
    if c.doc["synthetic"]:
        c.qualifiers["conditioning"] = "scenario_only"
    else:
        c.qualifiers["conditioning"] = "verified_declaration"


@model(
    "M07.weighed_mass",
    "kg",
    E.DIRECT,
    "dry gross - tare",
    "Subtraction of support mass",
    "T17,gross_minus_tare",
    version="1.1.0",
)
def weighed_mass(c):
    """Same support. Research requires observed, verified conditioning and mass readings. Teaching gives scenario arithmetic only."""
    conditioning(c)
    m = c.q("dry_gross", nonnegative=True, measured=True) - c.q(
        "tare", nonnegative=True, measured=True
    )
    require(m.magnitude >= 0, "negative_net_mass")
    return m


@model(
    "M07.predicted_basis",
    "kg/m^2",
    E.THEORY,
    "eta Q c_final t / A",
    "Delivery balance per footprint",
    "T14",
    calibration=Calibration.UNCALIBRATED,
)
def predicted_basis(c):
    """Same capture area over the entire active interval, constant delivery."""
    return predicted_mass.compute(c) / c.q("area", positive=True)


@model(
    "M07.basis",
    "kg/m^2",
    E.DIRECT,
    "m_dry / A",
    "Dry basis weight definition",
    "T14,T15",
    version="1.1.0",
)
def basis(c):
    """Net dry mass per area. Research requires verified observed conditioning. Scenario mass or area yields a conditional estimate."""
    conditioning(c)
    return c.q("dry_mass", nonnegative=True) / c.q("area", positive=True)


@model(
    "M07.thickness",
    "m",
    E.THEORY,
    "m_dry / [A rho_s (1-void)]",
    "V_solid = m/rho_s = A H (1-void)",
    "T15-T17",
    calibration=Calibration.UNCALIBRATED,
    version="1.1.0",
)
def thickness(c):
    """Dry basis requires confirmed conditioning in research. Uniform envelope and true density. A reference screen never certifies independence."""
    e = c.q("void_fraction", nonnegative=True).magnitude
    require(e < 1, "void_must_be_below_one")
    raw = c.doc["inputs"]["void_fraction"]
    u = raw.get("std_u", 0) / (100 if raw["unit"] == "%" else 1)
    if 1 - e < 1e-5 or e + u >= 1:
        c.warn("Near singularity or uncertainty reaches the void limit.")
    result = basis.compute(c) / (c.q("solid_density", positive=True) * (1 - e))
    screen(c, "validation_target", "thickness")
    if c.has("thickness") or raw["origin"] == "derived":
        c.warn(
            "Treat inverse reconstruction as algebra only unless independence is established."
        )
    return result


@model(
    "M08.void",
    "dimensionless",
    E.DIRECT,
    "1 - m_dry / (A H rho_s)",
    "V_void = V_total - V_solid",
    "T16,T17",
    version="1.1.0",
)
def void(c):
    """Research requires confirmed conditioning, actual mat and measured envelope. Document load and method. No connected pore inference or independent validation."""
    c.flag("mat_present", measured=True)
    conditioning(c)
    m = c.q("dry_mass", positive=True, measured=True)
    h = c.q("thickness", positive=True, measured=True)
    if not c.doc["inputs"]["thickness"].get("method"):
        c.limitations.add("thickness_method_undocumented")
        c.warn("Thickness load and method need documentation.")
    area = c.q("area", positive=True, measured=True)
    rho = c.q("solid_density", positive=True)
    screen(c, "void_validation_target", "void_fraction")
    result = 1 - (m / (area * h * rho)).to("dimensionless").magnitude
    require(0 <= result < 1, "infeasible_void")
    return registry().Quantity(result, "dimensionless")

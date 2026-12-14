"""A closed unit vocabulary. No submitted text is evaluated as a Pint expression."""

import math
from dataclasses import dataclass
from functools import lru_cache
from types import MappingProxyType

import pint

from .status import ContractError

REGISTRY_VERSION = "1.0.0"


@lru_cache(maxsize=1)
def registry():
    return pint.UnitRegistry()


@dataclass(frozen=True)
class Spec:
    si: str
    basis: str
    units: tuple[str, ...]


def spec(si, basis, units):
    return Spec(si, basis, tuple(units.split()))


MASS = "kg g mg ug"
VOLUME = "m^3 L mL uL"
LENGTH = "m cm mm um nm"
TIME = "s min h"
_specs = {
    "polymer_mass": spec("kg", "dry_charged_polymer", MASS),
    "component_mass": spec("kg", "other_charged_component", MASS),
    "retained_polymer": spec("kg", "retained_in_solution", MASS),
    "charged_volume": spec("m^3", "added_solvent", VOLUME),
    "final_volume": spec("m^3", "final_solution", VOLUME),
    "elapsed": spec("s", "since_first_contact", TIME),
    "temperature": spec("K", "absolute", "K degC °C"),
    "delta_temperature": spec("K", "increment", "K delta_degC"),
    "rotation_rate": spec("Hz", "rotations_per_time", "rpm Hz"),
    "angular_velocity": spec("rad/s", "angle_per_time", "rad/s"),
    "voltage": spec("V", "potential_difference", "V kV"),
    "gap": spec("m", "electrode_separation", LENGTH),
    "flow": spec("m^3/s", "jet_volume_rate", "m^3/s mL/h mL/min uL/min L/h"),
    "current": spec("A", "jet_current_magnitude", "A mA uA nA pA"),
    "tension": spec("N/m", "jet_solution", "N/m mN/m"),
    "permittivity": spec("F/m", "absolute_exterior", "F/m pF/m"),
    "feed_flow": spec("m^3/s", "actual_feed_rate", "m^3/s mL/h mL/min uL/min L/h"),
    "feed_concentration": spec(
        "kg/m^3", "dry_mass_per_final_feed", "kg/m^3 g/L g/mL mg/mL"
    ),
    "capture": spec("dimensionless", "footprint_capture", "fraction %"),
    "feed_time": spec("s", "active_feed", TIME),
    "dry_gross": spec("kg", "dry_supported_mass", MASS),
    "tare": spec("kg", "support_mass", MASS),
    "dry_mass": spec("kg", "net_dry_mat", MASS),
    "area": spec("m^2", "collection_footprint", "m^2 cm^2 mm^2"),
    "solid_density": spec("kg/m^3", "true_solid", "kg/m^3 g/cm^3"),
    "void_fraction": spec("dimensionless", "dry_void", "fraction %"),
    "thickness": spec("m", "measured_envelope", LENGTH),
    "throat_radius": spec("m", "connected_radius", LENGTH),
    "throat_diameter": spec("m", "connected_diameter", LENGTH),
    "wall_angle": spec("rad", "advancing_through_liquid", "deg ° rad"),
    "apparent_angle": spec("rad", "apparent_mat", "deg ° rad"),
    "surface_tension": spec("N/m", "invading_liquid", "N/m mN/m"),
    "liquid_density": spec("kg/m^3", "liquid", "kg/m^3 g/cm^3 g/mL"),
    "gravity": spec("m/s^2", "acceleration", "m/s^2"),
    "head": spec("m", "above_datum", LENGTH),
    "resolution": spec("m", "head_resolution", LENGTH),
    "dwell": spec("s", "per_ramp_step", TIME),
    "window": spec("s", "verified_common_window", TIME),
    "arrival": spec("s", "receiving_face_event", TIME),
}
SPECS = MappingProxyType(_specs)
ALIASES = {
    "fraction": "dimensionless",
    "%": "percent",
    "°": "degree",
    "°C": "degC",
    "rpm": "1/min",
}


def number(value):
    if type(value) not in (int, float) or not math.isfinite(float(value)):
        raise ContractError("expected a finite real number")
    return float(value)


def normalize(kind, value, unit):
    definition = SPECS[kind]
    if not isinstance(unit, str):
        raise ContractError("unit required")
    label = (
        unit.replace("µ", "u").replace("μ", "u").replace("³", "^3").replace("²", "^2")
    )
    if label not in definition.units:
        raise ContractError(f"{kind} requires one of {definition.units}")
    raw = number(value)
    converted = registry().Quantity(raw, ALIASES.get(label, label)).to(definition.si)
    number(converted.magnitude)
    if raw and not converted.magnitude and label != "°C" and label != "degC":
        raise ContractError("conversion underflow")
    if kind == "temperature" and converted.magnitude < 0:
        raise ContractError("temperature below absolute zero")
    return converted

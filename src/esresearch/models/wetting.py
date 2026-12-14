"""Signed pressures and bounded arrival observations."""

import math

from ..domain.model import interval, model
from ..domain.status import Availability as A
from ..domain.status import Calibration, Unavailable, require
from ..domain.status import Evidence as E


@model(
    "M11.entry",
    "Pa",
    E.THEORY,
    "-2 gamma cos(theta_adv) / r",
    "Balance delta_p pi r^2 = -2 pi r gamma cos(theta)",
    "T18-T21",
    calibration=Calibration.UNCALIBRATED,
)
def entry(c):
    """Vented circular throat. Liquid minus gas. Advancing wall angle through liquid only. Negative values are retained."""
    require(
        not (c.has("throat_radius") and c.has("throat_diameter")), "choose_one_geometry"
    )
    r = (
        c.q("throat_diameter", positive=True) / 2
        if c.has("throat_diameter")
        else c.q("throat_radius", positive=True)
    )
    theta = c.q("wall_angle", nonnegative=True).magnitude
    require(theta <= math.pi, "angle_over_180")
    gamma = c.q("surface_tension", positive=True)
    return -2 * gamma * (0 if theta == math.pi / 2 else math.cos(theta)) / r


def gradient(c):
    c.read("datum")
    return c.q("liquid_density", positive=True) * c.q("gravity", positive=True)


@model(
    "M11.head",
    "Pa",
    E.DIRECT,
    "rho g h",
    "Hydrostatic pressure difference for constant density",
    "T22,head",
)
def head(c):
    """Static liquid column above a documented datum. Separate from throat entry."""
    return gradient(c) * c.q("head", nonnegative=True)


@model(
    "M11.ramp",
    "Pa",
    E.SUMMARY,
    "(rho g h_last_no, rho g h_first_yes]",
    "Stepwise bracketing with fixed dwell",
    "T22",
)
def ramp(c):
    """Calibrated height zero, known resolution and fixed dwell. One-sided limits remain one-sided."""
    grad = gradient(c)
    c.q("dwell", positive=True)
    res = c.q("resolution", positive=True)
    lo = c.q("last_no", nonnegative=True, measured=True) if c.has("last_no") else None
    hi = (
        c.q("first_yes", nonnegative=True, measured=True)
        if c.has("first_yes")
        else None
    )
    if lo is None and hi is None:
        raise Unavailable("missing_ramp_bounds")
    if hi is None:
        c.flag("ramp_complete", measured=True)
    if lo is not None and hi is not None:
        require(lo < hi, "reversed_ramp")
        if hi - lo < res:
            c.warn("Step smaller than instrument resolution.")
    if hi is not None and hi < res:
        c.warn("Upper bound below resolution.")
    return interval(
        "Pa", None if lo is None else grad * lo, None if hi is None else grad * hi
    )


@model(
    "M13.delta",
    "s",
    E.SUMMARY,
    "t_PET_up - t_PS_up",
    "Subtract observed times or censor inequalities at common window W",
    "T23-T26",
)
def delta(c):
    """Fresh matched sibling coupons. Same dose, geometry, gravity and observation window. No directional mechanism inferred."""
    c.flag("controls_valid", "invalid_controls", A.INVALID, measured=True)
    c.flag("matched_protocol", "unmatched_protocol", A.INVALID, measured=True)
    c.flag("fresh_siblings", "not_fresh_siblings", A.INVALID, measured=True)
    require(
        c.read("ps_mat", measured=True) == c.read("pet_mat", measured=True),
        "different_mats",
    )
    require(
        c.read("ps_coupon", measured=True) != c.read("pet_coupon", measured=True),
        "reused_coupon",
    )
    c.flag("full_window", "observation_incomplete", measured=True)
    window = c.q("window", positive=True, measured=True)

    def event(side):
        state = c.read(side + "_status", measured=True)
        key = side + "_time"
        if state == "invalid":
            raise Unavailable("invalid_exposure:" + side, A.INVALID)
        if state == "missing":
            raise Unavailable("missing_exposure:" + side)
        if state == "censored":
            if c.has(key) and c.doc["inputs"][key]["verification"] in (
                "invalid",
                "disputed",
                "below_detection",
            ):
                raise Unavailable("conflicting_event_record:" + key, A.INVALID)
            require(not c.has(key) or c.values[key] is None, "time_for_censored_event")
            return None
        t = c.q(key, nonnegative=True, measured=True)
        require(t <= window, "event_outside_window")
        return t

    x, y = event("ps"), event("pet")
    if x is None and y is None:
        raise Unavailable("both_censored")
    if x is None:
        return interval("s", upper=y - window, upper_closed=False)
    if y is None:
        return interval("s", lower=window - x)
    return y - x

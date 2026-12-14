"""Observed event bounds. The final check does not backfill missing time."""

from ..domain.model import interval, model
from ..domain.status import Availability as A
from ..domain.status import Evidence as E
from ..domain.status import Unavailable, require
from ..domain.units import registry


def horizon(c):
    """One declared elapsed window for the history, never an access window."""
    if not c.has("observation_end"):
        c.qualifiers["window"] = "unspecified"
        c.limitations.add("observation_end_unspecified")
        return None
    end = c.q("observation_end", nonnegative=True, measured=True)
    c.qualifiers["window"] = "declared"
    return end


@model(
    "M03.active",
    "s",
    E.SUMMARY,
    "sum(stop - start)",
    "Disjoint intervals since first contact",
    "T04,active_periods",
    version="1.1.0",
)
def active(c):
    """Sum recorded disjoint periods only. A complete history requires an explicit verified declaration through a known elapsed end. Pauses are excluded."""
    c.qualifiers["mixing_history"] = "recorded_only"
    end = horizon(c)
    segments = c.read("mixing", measured=True)
    total = registry().Quantity(0, "s")
    previous = None
    for seg in segments:
        start, stop = [
            c.q(seg[k], nonnegative=True, measured=True) for k in ("start", "stop")
        ]
        require(
            stop > start and (previous is None or start >= previous),
            "invalid_mixing_order",
        )
        require(end is None or stop <= end, "mixing_outside_window")
        total += stop - start
        previous = stop
    complete = False
    if c.has("mixing_complete"):
        entry = c.track("mixing_complete")
        if entry["verification"] == "invalid":
            raise Unavailable("invalid:mixing_complete", A.INVALID)
        complete = (
            c.observed("mixing_complete")
            and entry["value"] is True
            and end is not None
            and c.observed("observation_end")
            and not c.doc["synthetic"]
        )
    if complete:
        c.qualifiers["mixing_history"] = "confirmed_through_end"
    else:
        c.limitations.add("incomplete_mixing_evidence")
        require(segments, "empty_unconfirmed_history", A.BLOCKED)
    return total


@model(
    "M03.readiness",
    "s",
    E.SUMMARY,
    "last fail < t <= first pass, with later confirmation",
    "Operational interval-censor definition",
    "T04-T08",
    version="1.1.0",
)
def readiness(c):
    """One rule from first contact. Check within any declared elapsed window. Missing follow-up adds no bound. First pass requires confirmation. No kinetics."""
    checks = c.read("checks", measured=True)
    if not checks:
        raise Unavailable("no_observations")
    c.read("rule", measured=True)
    end = horizon(c)
    previous = last_fail = None
    passes = []
    for row in checks:
        t = c.q(row["at"], nonnegative=True, measured=True)
        require(previous is None or t > previous, "nonmonotonic_checks")
        require(end is None or t <= end, "check_outside_window")
        previous = t
        if row["outcome"] == "pass":
            passes.append(t)
        elif row["outcome"] == "fail":
            require(not passes, "reversal_after_pass")
            last_fail = t
        else:
            c.warn("Missing check excluded. No observation at that time.")
    if len(passes) == 1:
        raise Unavailable("unconfirmed_pass")
    if not passes and last_fail is None:
        raise Unavailable("no_observations")
    return interval("s", last_fail, passes[0] if passes else None)

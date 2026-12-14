"""Canonical vocabularies. These are separate axes, never an approval ladder."""

from enum import StrEnum


class Availability(StrEnum):
    AVAILABLE = "available"
    BLOCKED = "blocked"
    INVALID = "invalid"
    OUTSIDE = "outside_domain"


class Origin(StrEnum):
    OBSERVED = "observed"
    REPORTED = "reported"
    LITERATURE = "literature"
    DESIGN = "design"
    ASSUMED = "assumed"
    SIMULATED = "simulated"
    DERIVED = "derived"


class Verification(StrEnum):
    VERIFIED = "verified"
    PROVISIONAL = "provisional"
    DISPUTED = "disputed"
    UNKNOWN = "unknown"
    NOT_REPORTED = "not_reported"
    BELOW_DETECTION = "below_detection"
    NOT_APPLICABLE = "not_applicable"
    INVALID = "invalid"


class Evidence(StrEnum):
    DIRECT = "direct_calculation"
    THEORY = "theoretical_estimate"
    SUMMARY = "observation_summary"


class Calibration(StrEnum):
    NONE = "not_applicable"
    UNCALIBRATED = "uncalibrated"
    FITTED = "fitted"
    VALIDATED = "independently_validated"


class Support(StrEnum):
    """Qualification of this calculation's inputs. Never a validation decision."""

    UNAVAILABLE = "not_applicable"
    TEACHING = "teaching_only"
    SYNTHETIC = "synthetic_only"
    CONDITIONAL = "conditional"
    OBSERVED = "verified_observations"


class ContractError(ValueError):
    """Malformed record, as distinct from a valid record with partial evidence."""


class Unavailable(Exception):
    def __init__(self, reason: str, state: Availability = Availability.BLOCKED):
        self.reason = reason
        self.state = state
        super().__init__(reason)


def require(condition, reason, state=Availability.INVALID):
    if not condition:
        raise Unavailable(reason, state)

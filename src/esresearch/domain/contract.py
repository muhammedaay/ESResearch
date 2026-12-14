"""Validate record structure first. Missing evidence is resolved per requested output."""

import re
from dataclasses import dataclass

from .status import ContractError, Origin, Verification
from .units import SPECS, normalize, number

SCHEMA = "1.1.0"
SUPPORTED = ("1.0.0", SCHEMA)
NEW_FIELDS = {"observation_end", "mixing_complete", "void_validation_target"}
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/+ -]{0,119}")
ALIASED = {
    **{
        f"{s}_{k}": k
        for s in ("ref", "test")
        for k in ("flow", "current", "tension", "permittivity")
    },
    "observation_end": "elapsed",
    "last_no": "head",
    "first_yes": "head",
    "ps_time": "arrival",
    "pet_time": "arrival",
}
FLAGS = {
    "mixing_complete",
    "closed_charge",
    "complete_inventory",
    "full_retention",
    "same_medium",
    "comparable_jets",
    "credible_current",
    "conditioned",
    "mat_present",
    "ramp_complete",
    "matched_protocol",
    "controls_valid",
    "fresh_siblings",
    "full_window",
}
LABELS = {
    "void_validation_target",
    "rule",
    "datum",
    "ps_coupon",
    "pet_coupon",
    "ps_mat",
    "pet_mat",
    "validation_target",
}
EVENTS = {"ps_status", "pet_status"}
FACTS = FLAGS | LABELS | EVENTS | {"checks", "mixing"}
EMPTY = {"unknown", "not_reported", "not_applicable", "below_detection", "invalid"}
META = {"origin", "verification", "source", "value", "reason", "ancestors", "method"}
QFIELDS = {"kind", "basis", "unit", "original", "std_u", "limit", "temperature_ref"}


def check(ok, why):
    if not ok:
        raise ContractError(why)


def token(x):
    return isinstance(x, str) and TOKEN.fullmatch(x) is not None


def fields(obj, allow, required=()):
    check(isinstance(obj, dict), "object required")
    check(set(obj) <= set(allow), f"unexpected fields {sorted(set(obj) - set(allow))}")
    check(
        set(required) <= set(obj), f"missing fields {sorted(set(required) - set(obj))}"
    )


def expected_kind(key):
    if re.fullmatch(r"component\.[A-Za-z0-9_-]+", key):
        return "component_mass"
    if re.fullmatch(r"elapsed\.[A-Za-z0-9_-]+", key):
        return "elapsed"
    if key in ALIASED:
        return ALIASED[key]
    if key in SPECS and key not in {
        "component_mass",
        "elapsed",
        "arrival",
        "flow",
        "tension",
        "current",
        "permittivity",
    }:
        return key
    raise ContractError(f"unknown field {key}")


def validate_fact(key, v):
    if key in FLAGS:
        check(type(v) is bool, "boolean required")
    elif key in LABELS:
        check(token(v), "invalid identifier")
    elif key in EVENTS:
        check(v in ("event", "censored", "invalid", "missing"), "invalid event state")
    else:
        check(isinstance(v, list), "expected a list")
        for entry in v:
            keys = {"at", "outcome"} if key == "checks" else {"start", "stop"}
            fields(entry, keys, keys)
            if key == "checks":
                check(entry["outcome"] in ("pass", "fail", "missing"), "invalid check")
            for field in keys - {"outcome"}:
                check(
                    isinstance(entry[field], str)
                    and expected_kind(entry[field]) == "elapsed",
                    "use elapsed.<id>",
                )


@dataclass(frozen=True)
class ReviewCriterion:
    procedure: str
    revision: str
    target: int | None = None
    independence_rule: str | None = None
    success_rule: str | None = None
    failure_rule: str | None = None

    def __post_init__(self):
        for name in ("procedure", "revision"):
            check(token(getattr(self, name)), "procedure and revision required")
        for item in (self.independence_rule, self.success_rule, self.failure_rule):
            check(item is None or token(item), "invalid rule identifier")
        check(
            self.target is None or (type(self.target) is int and self.target > 0),
            "bad review target",
        )


def validate_metadata(doc):
    lineage = doc.get("lineage", {})
    fields(
        lineage,
        {
            "lots",
            "batch",
            "runs",
            "depositions",
            "mat",
            "coupon",
            "measurement",
            "observation",
        },
    )
    for k, v in lineage.items():
        if k in {"lots", "runs", "depositions"}:
            check(
                isinstance(v, list) and all(map(token, v)) and len(v) == len(set(v)),
                "invalid parents",
            )
        else:
            check(token(v), "invalid lineage token")
    session = doc.get("session", {})
    fields(
        session,
        {
            "session_id",
            "sop",
            "revision",
            "supervision_ref",
            "access_ref",
            "first_contact",
        },
    )
    check(all(token(v) for v in session.values()), "invalid session references")
    if "first_contact" in session:
        from datetime import datetime

        dt = datetime.fromisoformat(session["first_contact"])
        check(dt.utcoffset() is not None, "first_contact requires UTC offset")
    if "criterion" in doc:
        c = doc["criterion"]
        fields(c, ReviewCriterion.__annotations__, {"procedure", "revision"})
        criterion = ReviewCriterion(**c)
        check(
            session.get("sop", criterion.procedure) == criterion.procedure
            and session.get("revision", criterion.revision) == criterion.revision,
            "criterion scope mismatch",
        )


def parse_one(key, entry):
    fact = key in FACTS
    fields(
        entry,
        META if fact else META | QFIELDS,
        {"value", "source", "verification", "origin"},
    )
    Origin(entry["origin"])
    state = Verification(entry["verification"])
    check(token(entry["source"]), "source ID required")
    for k in ("method", "reason", "temperature_ref"):
        if k in entry:
            check(token(entry[k]), f"invalid {k}")
    ancestors = entry.get("ancestors", [])
    check(
        isinstance(ancestors, list) and all(map(token, ancestors)), "invalid ancestry"
    )
    check(len(set(ancestors)) == len(ancestors), "duplicate ancestor")
    v = entry["value"]
    if not fact:
        kind = expected_kind(key)
        check(entry.get("kind") == kind, f"expected semantic kind {kind}")
        check(
            entry.get("basis") == SPECS[kind].basis,
            f"expected basis {SPECS[kind].basis}",
        )
        check(
            isinstance(entry.get("original"), str)
            and 0 < len(entry["original"]) <= 240,
            "original text required",
        )
        if "std_u" in entry:
            check(
                number(entry["std_u"]) >= 0 and v is not None,
                "invalid standard uncertainty",
            )
        if "limit" in entry:
            check(state == "below_detection", "limit requires below_detection")
            normalize(kind, entry["limit"], entry.get("unit"))
        if v is None and "unit" in entry:
            normalize(kind, 0, entry["unit"])
    if state in EMPTY:
        check(v is None and "reason" in entry, "unresolved field needs null and reason")
        if state == "below_detection":
            check("limit" in entry, "detection limit required")
        return None
    check(v is not None, "null requires a missing state")
    if fact:
        validate_fact(key, v)
        return v
    return normalize(kind, v, entry.get("unit"))


def parse(doc, cards):
    fields(
        doc,
        {
            "schema_version",
            "id",
            "mode",
            "synthetic",
            "requests",
            "inputs",
            "session",
            "criterion",
            "lineage",
        },
        {"schema_version", "id", "mode", "synthetic", "requests", "inputs"},
    )
    check(doc["schema_version"] in SUPPORTED and token(doc["id"]), "bad schema or ID")
    check(
        doc["mode"] in ("research", "teaching") and type(doc["synthetic"]) is bool,
        "invalid mode or synthetic flag",
    )
    check(
        doc["mode"] != "teaching" or doc["synthetic"],
        "use a separate synthetic copy for teaching",
    )
    names = doc["requests"]
    check(
        isinstance(names, list)
        and names
        and all(isinstance(k, str) and k in cards for k in names)
        and len(set(names)) == len(names),
        "unknown or duplicate request",
    )
    check(isinstance(doc["inputs"], dict), "inputs must be an object")
    if doc["schema_version"] != SCHEMA:
        check(NEW_FIELDS.isdisjoint(doc["inputs"]), "new fields require schema 1.1.0")
    try:
        validate_metadata(doc)
    except (TypeError, ValueError) as e:
        raise ContractError(f"metadata: {e}") from e
    values = {}
    normalized = {}
    for k, item in doc["inputs"].items():
        try:
            check(isinstance(k, str), "invalid key")
            v = parse_one(k, item)
            if "temperature_ref" in item:
                check(
                    k != "temperature"
                    and item["temperature_ref"] == "temperature"
                    and "temperature" in doc["inputs"],
                    "unknown temperature reference",
                )
            values[k] = v
            if k not in FACTS and v is not None:
                normalized[k] = {
                    "value": v.magnitude,
                    "unit": SPECS[item["kind"]].si,
                    "kind": item["kind"],
                    "basis": item["basis"],
                }
        except (TypeError, ValueError, ArithmeticError) as e:
            raise ContractError(f"{k}: {e}") from e
    return values, normalized

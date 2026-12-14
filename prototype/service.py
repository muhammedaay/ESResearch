"""Application adapter including reviewed M05 regression scenario. Every value and every sweep point comes from the core."""

import hashlib
import json
import math
import re
from copy import deepcopy
from decimal import Decimal
from pathlib import Path

from esresearch.adapters.records import encode, make_record
from esresearch.domain.contract import SCHEMA, expected_kind

from registry import PAGES

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MODEL = "M05.field"
DEFAULT = dict(voltage="12", vu="kV", gap="15", gu="cm", mode="teaching")


def record(raw):
    return make_record(raw)


def field(draft):
    doc = json.loads((ROOT / "fixtures/synthetic/partial.json").read_bytes())
    doc.update(id="SYN-field-workbench", requests=[MODEL], mode=draft["mode"])
    doc["inputs"] = {k: doc["inputs"][k] for k in ("voltage", "gap")}
    try:
        for key, unit in (("voltage", "vu"), ("gap", "gu")):
            text = str(draft[key]).strip()
            if not text:
                del doc["inputs"][key]
                continue
            value = float(text)
            if not math.isfinite(value):
                raise ValueError("A finite numeric input is required.")
            value = int(value) if value.is_integer() else value
            doc["inputs"][key].update(
                value=value, unit=draft[unit], original=f"{value} {draft[unit]}"
            )
        rec = record(encode(doc))
        return {"record": rec, "output": rec["calculation"]["outputs"][MODEL]}
    except (ValueError, ArithmeticError) as exc:
        return {"error": str(exc)}


def sweep(mode):
    points = []
    for index in range(50):
        gap = 5 + 25 * index / 49
        data = field(dict(DEFAULT, gap=str(gap), mode=mode))
        rec, output = data["record"], data["output"]
        assert output["availability"] == "available" and output["unit"] == "V/m"
        points.append(
            dict(
                gap_cm=gap,
                field_vm=output["value"],
                input=rec["input"],
                input_sha256=rec["input_sha256"],
                science_sha256=rec["science_sha256"],
            )
        )
    payload = dict(
        model=MODEL, version=output["model"]["version"], synthetic=True, points=points
    )
    return dict(payload, manifest_sha256=hashlib.sha256(encode(payload)).hexdigest())


def numeric(text):
    if not isinstance(text, str):
        return text
    if len(text) > 48 or not re.fullmatch(
        r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?", text, re.ASCII
    ):
        raise ValueError("Use a decimal point and a finite number.")
    value = float(text)
    if not math.isfinite(value) or (value == 0 and Decimal(text) != 0):
        raise ValueError("Number exceeds the supported range.")
    return int(text) if re.fullmatch(r"-?\d+", text) else value


def apply(model, mode, inputs, *, scenario_id=None):
    if model not in PAGES or len(inputs) > 80:
        raise ValueError("Select a model and use at most 80 fields.")
    cleaned = deepcopy(inputs)
    for key, entry in cleaned.items():
        if key not in PAGES[model]["fields"] and not (
            model == "M01.wt"
            and expected_kind(key) == "component_mass"
            or model.startswith("M03.")
            and expected_kind(key) == "elapsed"
        ):
            raise ValueError("Unexpected input for this model.")
        if not isinstance(entry, dict) or len(key) > 80:
            raise ValueError("Invalid field.")
        for attr in ("std_u", "limit", "value"):
            if attr in entry and "kind" in entry:
                entry[attr] = numeric(entry[attr])
        if isinstance(entry.get("value"), list) and len(entry["value"]) > 100:
            raise ValueError("Use at most 100 observation rows.")
    return record(
        encode(
            dict(
                schema_version=SCHEMA,
                id=scenario_id or "SYN-" + model,
                synthetic=True,
                mode=mode,
                requests=[model],
                inputs=cleaned,
            )
        )
    )

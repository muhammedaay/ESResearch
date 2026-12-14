import copy

import pytest
from esresearch.adapters.records import encode, make_record

import registry
import service


@pytest.mark.parametrize("model", registry.ROWS)
def test_forms(model):
    inputs = copy.deepcopy(registry.PAGES[model]["initial"])

    def run():
        rec = service.apply(model, "teaching", inputs)
        assert rec["calculation"] == make_record(encode(rec["input"]))["calculation"]
        return rec["calculation"]["outputs"][model]

    out = run()
    assert out["availability"] == "available"
    if model == "M03.active":
        assert out["qualifiers"]["mixing_history"] == "recorded_only"
    if model == "M13.delta":
        assert (
            out["value"]["lower"] == 108
            and not out["value"]["lower_inclusive"]
            and out["value"]["upper"] is None
        )
    if model == "M11.ramp":
        assert out["value"]["upper_inclusive"] and not out["value"]["lower_inclusive"]
    key = next(
        k
        for k, v in inputs.items()
        if "kind" in v and (not model.startswith("M03") or k == "elapsed.t2")
    )
    entry = inputs.pop(key)
    assert run()["availability"] != "available"
    inputs[key] = dict(entry, value=None, reason="SYN-invalid", verification="invalid")
    assert run()["availability"] != "available"
    inputs[key] = dict(entry, unit="bad")
    with pytest.raises(ValueError):
        run()
    inputs[key] = dict(entry, value="1,5")
    with pytest.raises(ValueError):
        run()


def test_boundaries():
    for model, page in registry.PAGES.items():
        r = service.apply(model, "research", page["initial"])
        assert (
            r["input"]["synthetic"]
            and r["calculation"]["outputs"][model]["support"] != "verified_observations"
        )
    for inputs in ({"other": {}}, {"voltage": {"value": "1e9999"}}):
        with pytest.raises(ValueError):
            service.apply("M05.field", "research", inputs)

import json
import math

import pytest
from esresearch.adapters.records import encode, make_record, sha

import explore
import registry
import service


def example(k):
    return service.apply(k, "teaching", registry.PAGES[k]["initial"])


@pytest.mark.parametrize("k", registry.ROWS)
def test_manifest(k):
    rec = example(k)
    original = encode(rec)
    axes = explore.axes(k, rec["input"]["inputs"])
    if not axes:
        assert explore.manifest(rec)["rows"]
    for axis, a in axes.items():
        s = explore.manifest(rec, axis, a["low"], a["high"], 25)
        assert s.pop("manifest_sha256") == sha(encode(s))
        for p in s["points"]:
            raw = encode(p["input"])
            r = make_record(raw)
            assert p["input"]["inputs"][axis]["origin"] == "assumed"
            assert p["science_sha256"] == r["science_sha256"]
            assert p["y"] == r["calculation"]["outputs"][k]["value"]
        assert encode(rec) == original


def test_signed_and_limits(tmp_path, monkeypatch):
    rec = example("M11.entry")
    s = explore.manifest(rec, "wall_angle", 0, 180, 25)
    assert math.isclose(s["points"][0]["y"], -14400) and math.isclose(
        s["points"][-1]["y"], 14400
    )
    rec = example("M05.field")
    for n in (24, 101):
        with pytest.raises(ValueError):
            explore.manifest(rec, "gap", 5, 30, n)
    s = explore.manifest(rec, "gap", 0, 24, 25)
    assert s["points"][0]["y"] is None and s["points"][15]["y"] == 80000
    assert (
        explore.manifest(example("M07.thickness"), "void_fraction", 0, 1, 25)["points"][
            -1
        ]["y"]
        is None
    )
    monkeypatch.setenv("ES_HOME", str(tmp_path / "Ölçü"))
    for data in [s, explore.manifest(example("M13.delta"))]:
        path = explore.Path(explore.export(data))
        assert json.loads((path / "manifest.json").read_bytes()) == json.loads(
            encode(data)
        )
        assert (path / "figure.pdf").read_bytes().startswith(b"%PDF")
        assert data["manifest_sha256"] in (path / "figure.svg").read_text()

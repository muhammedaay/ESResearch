import json
from pathlib import Path

import pytest
from test_records import invoke

from esresearch.adapters import records
from esresearch.domain.contract import ContractError
from esresearch.models import MODELS


def test_cli_qualifications(tmp_path, load):
    raw = records.encode(load("checks"))
    path = tmp_path / "example.json"
    path.write_bytes(raw)
    v = invoke("validate", path)["outputs"]["M03.active"]
    assert v["support"] == "teaching_only"
    run = invoke("calculate", path, "--out", tmp_path)
    folder = Path(run["run"])
    assert run["qualifiers"]["M03.active"]["mixing_history"] == "recorded_only"
    assert run["support"]["M03.active"] == "teaching_only"
    report = (folder / "report.md").read_text(encoding="utf-8")
    assert "recorded_only" in report and "teaching_only" in report
    assert invoke("replay", folder)["exact_science_hash"]
    p = folder / "result.json"
    result = json.loads(p.read_bytes())
    assert result["schema_version"] == "1.1.0"
    result["calculation"]["outputs"]["M03.active"]["support"] = "verified_observations"
    p.write_bytes(records.encode(result))
    with pytest.raises(ContractError, match="integrity"):
        records.replay(folder)


def test_versioned_catalog():
    models = invoke("catalog")["models"]
    assert set(models) == set(MODELS)
    assert {k for k, v in models.items() if v["version"] == "1.1.0"} == {
        "M01.wt",
        "M01.wv",
        "M03.active",
        "M03.readiness",
        "M07.weighed_mass",
        "M07.basis",
        "M07.thickness",
        "M08.void",
    }
    assert models["M05.field"]["calibration"] == "uncalibrated"


def test_replay_policy_drift(tmp_path, load, monkeypatch):
    folder = records.save(records.encode(load("solution")), tmp_path)
    before = (folder / "result.json").read_bytes()
    real = records.evaluate

    def changed(doc):
        o = real(doc)
        o["outputs"]["M01.wt"]["support"] = "conditional"
        return o

    monkeypatch.setattr(records, "evaluate", changed)
    result = records.replay(folder)
    assert not result["match"] and not result["exact_science_hash"]
    assert "/outputs/M01.wt/support" in result["differences"]
    assert (folder / "result.json").read_bytes() == before


def test_installed_fingerprints():
    import tomllib
    from importlib.metadata import version

    from esresearch import __version__
    from esresearch._build import LOCK_SHA256

    root = Path(__file__).resolve().parents[2]
    lock = tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))
    pins = {p["name"]: p["version"] for p in lock["package"]}
    env = records.fingerprint()
    assert env["release_lock_sha256"] == LOCK_SHA256
    assert env["package"] == __version__ == pins["esresearch"] == version("esresearch")
    for name, installed in env["packages"].items():
        assert installed == pins[name.replace("_", "-")]
    assert version("pytest") == pins["pytest"]


def test_window_demo(load):
    r = records.make_record(records.encode(load("checks_window")))
    assert r["input"]["schema_version"] == r["schema_version"] == "1.1.0"
    o = r["calculation"]["outputs"]
    assert o["M03.active"]["value"] == 7200
    assert o["M03.active"]["support"] == "teaching_only"
    assert o["M03.active"]["qualifiers"] == {
        "mixing_history": "recorded_only",
        "window": "declared",
    }
    assert o["M03.readiness"]["value"]["upper"] == 10800

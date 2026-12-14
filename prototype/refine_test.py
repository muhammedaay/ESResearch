"""06A interface contracts. Exercise real authenticated endpoints separately from UI."""

import json
from pathlib import Path
from urllib.parse import urlsplit
import pytest
from cal_test import post as post
from janus_test import example, AP
from charged_test import SI
import fiber, capillary, evolution


def test_supplement():
    root = Path(__file__).parent
    d, base = (
        json.loads((root / path).read_text())
        for path in ["methods.json", "literature.json"]
    )
    assert d["version"] == "1.0.0" and len(base["sources"]) == 27
    ids = {s["source_id"] for s in base["sources"]}
    dois = {s["doi"].lower() for s in base["sources"] if s.get("doi")}
    for s in d["sources"]:
        assert s["id"] not in ids
        ids.add(s["id"])
        assert all(
            s[k] for k in "authors title venue year role access relation".split()
        )
        loc = urlsplit(s["url"])
        assert loc.scheme == "https" and not loc.query and not loc.fragment
        if s["doi"]:
            assert s["url"] == "https://doi.org/" + s["doi"]
            assert s["doi"].lower() not in dois
            dois.add(s["doi"].lower())
        else:
            assert loc.netloc in {"itl.nist.gov", "stoch.math.kit.edu"}
        if s["role"] == "Direct equations":
            assert s["id"] == "feng"
    assert len(d["studies"]) == 18
    assert {r["id"] for r in d["studies"]} == set(
        "S1.morphology S2.plates S2.rod S3.mass S3.wet S3.jet S3.charged S4.channel S4.diffusion S4.hydraulic S4.janus S4.aperture Cal.explore Cal.sensitivity Cal.identifiability Cal.fit Cal.uncertainty Cal.assessment".split()
    )
    for r in d["studies"]:
        assert set(r["sources"]) <= ids and r["sources"]
        assert all(r[k] for k in "equation symbols method limits verification".split())
        assert all((root / t).is_file() for t in r["verification"])


def test_consent_required(post):
    for name, payload in [
        ("transport", dict(studio="channel", request=capillary.preset())),
        ("transport", dict(studio="jet", request=evolution.preset())),
        ("physics", dict(studio="fiber", request=fiber.preset("mass"), compare=False)),
        ("physics", dict(studio="fiber", request=fiber.preset("wet"), compare=False)),
        ("janus", example() | dict(accepted=False)),
        ("janus", AP | dict(accepted=False)),
        ("charged", SI | dict(accepted=False)),
    ]:
        post(dict(action="start"), name, 401, Authorization="Bearer invalid")
        key = post(dict(action="start"), name)["key"]
        post(dict(action="calculate", key=key, payload=payload), name, 422)
        post(
            dict(action="export", key=key, payload=dict(format="zip", digest="0" * 64)),
            name,
            422,
        )

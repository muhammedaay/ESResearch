"""Stable structured refusals and release identity."""

import json
from pathlib import Path
import desktop, pytest, issue
from cal_test import post as post
from charged_test import SI

ROOT = Path(__file__).parent


def test_readers_and_identity():
    s = json.loads((ROOT / "methods.json").read_text("utf8"))
    sources = {x["id"]: x for x in s["sources"]}
    studies = {r["id"]: r for r in s["studies"]}
    assert studies["Cal.sensitivity"]["sources"] == ["gum-linear"]
    assert studies["Cal.uncertainty"]["sources"] == ["gum-linear", "gum"]
    assert (
        "100:2008" in sources["gum-linear"]["venue"]
        and "101:2008" in sources["gum"]["venue"]
    )
    assert len(studies) == 18 and "deferred" in studies["S3.wet"]["limits"]
    assert desktop.APP_VERSION == "1.0.0-rc.2"
    assert (
        json.loads((ROOT / "package-lock.json").read_text())["packages"][""]["version"]
        == desktop.APP_VERSION
    )


def test_api_structured(post):
    for endpoint in ["janus", "charged"]:
        k = post(dict(action="start"), endpoint)["key"]
        obj = post(
            dict(action="calculate", key=k, payload=SI | dict(accepted=False)),
            endpoint,
            422,
        )
        assert (
            obj["error"] and obj["code"] == endpoint + ".refused" and "field" not in obj
        )
        obj = post(dict(action="export", key="stale", payload={}), endpoint, 422)
        assert obj["category"] == "expired" and "field" not in obj


@pytest.mark.parametrize(
    "text", ["grid viscosity input", "unrelated text", "Süre doldu"]
)
def test_no_text_guess(text):
    e = issue.tagged(ValueError(text), "worker.deadline", "resource")
    assert json.loads(issue.study_error(e, "charged", {}).body) == dict(
        code="worker.deadline", category="resource", error=text
    )


def test_roots(tmp_path):
    d = tmp_path / "Ünicode path"
    assert (
        desktop.home("darwin", {}, d) == d / "Library/Application Support/ESResearch/v1"
    )
    assert desktop.home("win32", {"LOCALAPPDATA": str(d)}, d) == d / "ESResearch/v1"
    for name in ["darwin", "win32"]:
        assert desktop.home(name, {"ES_HOME": str(d)}, tmp_path) == d
    assert not d.exists()

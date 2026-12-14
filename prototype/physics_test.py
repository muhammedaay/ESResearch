import zipfile
import io
import time
import threading
from xml.etree import ElementTree
from cal_test import post as post
import pytest
import physics_api as p
import fiber
import field_fv
import morph


def test_guard(request):
    call = request.getfixturevalue("post")
    for code, headers in [
        (401, {"Authorization": "Bearer invalid"}),
        (403, {"Origin": "null"}),
        (403, {"method": "GET"}),
        (415, {"Content-Type": "text/plain"}),
    ]:
        call({}, "physics", code, **headers)
    call({"action": "PRIVATE_HINT" * 6600}, "physics", 413)
    call({}, "physics?path=PRIVATE_HINT", 422)
    call({}, "experiments", 405)  # static mount rejects POST to absent API route
    call(dict(action="catalog", path="PRIVATE_HINT"), "physics", 422)
    call(dict(action="export", key="stale", payload={}), "physics", 422)


def payload(studio):
    return dict(
        studio=studio,
        request=field_fv.preset(True)
        if studio == "field"
        else fiber.preset("wet") | dict(accept=True),
        compare=studio == "field",
    )


def test_integrated(request):
    call = request.getfixturevalue("post")

    def start(path):
        return call(dict(action="start"), path)["key"]

    for studio in ("field", "fiber"):
        k = start("physics")

        def go(action, q, status=200):
            return call(dict(action=action, key=k, payload=q), "physics", status)

        value = go("calculate", payload(studio))
        assert value["digest"] == morph.sha(morph.encode(value["result"]))
        go("calculate", payload(studio), 422)
        profile = dict(component="Ez", index=1) if studio == "field" else {}
        go("export", dict(format="zip", profile=profile, path="PRIVATE_HINT"), 422)
        go(
            "export",
            dict(format="zip", profile={"index": 999, "component": "phi"}),
            422,
        )
        raw = [
            go("export", dict(format=ext, profile=profile))
            for ext in ("json", "svg", "zip")
        ]
        assert ElementTree.fromstring(raw[1]).tag.endswith("svg")
        with zipfile.ZipFile(io.BytesIO(raw[2])) as z:
            assert (
                not z.testzip()
                and z.read("manifest.json") == raw[0]
                and z.read("profile.svg") == raw[1]
            )
            for row in z.read("SHA256SUMS").decode().splitlines():
                h, name = row.split("  ")
                assert morph.sha(z.read(name)) == h
        msg = dict(digest=value["digest"], consent=True)
        go("transfer", msg | dict(consent=False), 422)
        if studio == "field":
            go("transfer", msg, 422)
        else:
            dry = go("transfer", msg)
            assert dry.pop("diameter") == 0.6
            req = morph.preset()
            req["layers"][0]["source"] = dry["id"]

            def link(status):
                return call(
                    dict(
                        key=start("morphology"),
                        action="linked",
                        payload=dict(request=req, dry=dry),
                    ),
                    "morphology",
                    status,
                )

            link(422)
            req["layers"][0]["marks"][0]["d"] = 0.6
            assert (
                link(200)["manifest"]["copiedAssumptions"][0]["result"]
                == value["result"]
            )
            dry["request"]["inputs"]["wet"]["value"] = 3
            link(422)
        go("cancel", {})
        go("transfer", msg, 422)
    assert not call({}, "history")["rows"]


def test_g1():
    import sim_test
    import simple

    s = p.Session()
    w = sim_test.flow(*simple.example().values())
    s.remember(w)
    a = payload("field")
    a.update(request=field_fv.preset() | dict(source=w["digest"]), compare=False)
    key = s.run(dict(action="start"))["key"]
    assert (
        s.run(dict(action="calculate", key=key, payload=a))["result"]["copiedG1"][
            "voltage"
        ]
        == 12000
    )
    a["request"]["gap"] = 99
    key = s.run(dict(action="start"))["key"]
    with pytest.raises(p.Invalid):
        s.run(dict(action="calculate", key=key, payload=a))
    s.clear(end=True)
    assert not s.g1 and not s.result


def test_expire():
    s = p.Session(0.08)
    key = s.run(dict(action="start"))["key"]
    s.run(dict(action="calculate", key=key, payload=payload("fiber")))
    time.sleep(0.16)
    assert not s.key and s.result is None


def test_cancel(monkeypatch):
    s = p.Session()
    event = threading.Event()
    leave = threading.Event()

    def hold(q, compare, tick):
        event.set()
        leave.wait(2)
        tick()

    monkeypatch.setattr(field_fv, "solve", hold)
    key = s.run(dict(action="start"))["key"]
    errors = []

    def work():
        try:
            s.run(dict(action="calculate", key=key, payload=payload("field")))
        except p.Invalid as ex:
            errors.append(str(ex))

    worker = threading.Thread(target=work)
    worker.start()
    assert event.wait(2)
    s.run(dict(action="cancel", key=key, payload={}))
    leave.set()
    worker.join(2)
    assert errors == ["Operation cancelled."] and s.result is None

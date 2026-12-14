import base64
import numpy as np
import pytest
import morph as m
import morph_export as e


@pytest.mark.parametrize("kind", ["random", "bilayer", "aligned"])
def test_mark_projection(kind, monkeypatch):
    snap = m.generate(m.preset(kind))
    source = m.encode(snap[0])
    out = e.continuous(snap)
    assert out["total"] == sum(len(g.r) for g in snap[2])
    for t, g, raw in zip(
        snap[0]["metrics"]["layers"], snap[2], out["buffers"], strict=True
    ):
        marks = np.frombuffer(base64.b64decode(raw), "<f4").reshape(-1, 7)
        expected = np.column_stack((g.a, g.b, g.r)) / 0.25
        expected[:, [2, 5]] += t["offset"]
        np.testing.assert_array_equal(marks, expected.astype("<f4"))
        assert len(marks) == t["intersecting"]
    monkeypatch.setattr(e, "SMOOTH_CAP", 1)
    assert not e.continuous(snap)["buffers"]
    assert m.encode(snap[0]) == source


def test_preservation():
    s = m.generate(m.preset())
    assert (
        s[0]["metrics"]["maskSHA256"]
        == "33249f3ccd29f678bd4173e6746f1df8b2c010091e76c6e23f37052c5457050c"
    )
    assert m.compare(s, "resolution")["rows"][1]["void"] == 0.7945613861083984
    q = e.nano()
    assert e.preview(q)["ratio"] == 4 and e.preview(q)["fine"]
    assert m.bits(m.generate(q)[1]) == m.bits(s[1])
    assert not e.preview(q | {"h": 31.25})["fine"]
    with pytest.raises(m.Invalid):
        e.preview(q | {"h": 15.625})

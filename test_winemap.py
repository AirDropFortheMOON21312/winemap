"""Run: python test_winemap.py   (or pytest)"""
import os, tempfile
import winemap


def test_presets_resolve():
    for key, s in winemap.presets().items():
        for g in s.get("groups", []):
            _, miss = winemap.find(g.get("regions", []), g.get("countries", s.get("countries")))
            assert not miss, (key, miss)


def test_search_is_accent_insensitive():
    hits, miss = winemap.find(["cotes du rhone"], ["FR"])
    assert hits and not miss


def test_render_small_map():
    out = os.path.join(tempfile.mkdtemp(), "m.png")
    assert winemap.render(winemap.presets()["champagne"], out, dpi=40, quiet=True) == []
    assert os.path.getsize(out) > 5000


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)

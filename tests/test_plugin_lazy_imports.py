"""Plugin discovery must not load large optional vision runtimes."""

from core.lazyimport import LazyModule


def test_auto_pause_does_not_import_opencv_during_discovery():
    from plugins import auto_pause_eyes

    assert isinstance(auto_pause_eyes.cv2, LazyModule)
    assert auto_pause_eyes.cv2._module is None


def test_a_module_that_exits_reads_as_missing(monkeypatch, tmp_path):
    import pytest

    from core.lazyimport import LazyModule

    (tmp_path / "quits_on_import.py").write_text("raise SystemExit('no tkinter')\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    with pytest.raises(ImportError, match="no tkinter"):
        LazyModule("quits_on_import").anything

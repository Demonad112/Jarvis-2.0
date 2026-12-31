import json
from types import SimpleNamespace

import pytest

from gui.app.main_window import MainWindow
from memory.config_snapshot import ConfigSnapshot, ConfigSnapshotStore


def _replace_contents(path, content):
    replacement = path.with_suffix(".next")
    replacement.write_text(content, encoding="utf-8")
    replacement.replace(path)


def test_store_reloads_changed_valid_settings_only(tmp_path):
    path = tmp_path / "api_keys.json"
    _replace_contents(
        path,
        json.dumps(
            {
                "config_schema_version": 1,
                "ui_language": "en",
                "tasks_max_parallel": 2,
                "gemini_api_key": "never-cached",
            }
        ),
    )
    store = ConfigSnapshotStore(path)

    assert store.snapshot == ConfigSnapshot(1, "en", 2)
    assert store.reload_if_changed() is None

    _replace_contents(
        path,
        json.dumps(
            {
                "config_schema_version": 1,
                "ui_language": "ru",
                "tasks_max_parallel": 3,
                "gemini_api_key": "rotated-secret",
            }
        ),
    )
    result = store.reload_if_changed()

    assert result is not None
    assert result.changed_keys == frozenset({"ui_language", "tasks_max_parallel"})
    assert result.snapshot == ConfigSnapshot(1, "ru", 3)
    assert not hasattr(result.snapshot, "gemini_api_key")


def test_invalid_external_change_retains_last_valid_snapshot(tmp_path):
    path = tmp_path / "api_keys.json"
    path.write_text(
        '{"config_schema_version": 1, "ui_language": "en"}', encoding="utf-8"
    )
    store = ConfigSnapshotStore(path)
    valid = store.snapshot

    _replace_contents(path, '{"config_schema_version": 1, "ui_language": "xx"}')
    result = store.reload_if_changed()

    assert result is not None
    assert result.error == "ValueError"
    assert result.changed_keys == frozenset()
    assert result.snapshot == valid
    assert store.snapshot == valid
    assert store.last_error == "ValueError"


def test_new_valid_change_recovers_after_rejected_config(tmp_path):
    path = tmp_path / "api_keys.json"
    path.write_text(
        '{"config_schema_version": 1, "ui_language": "en"}', encoding="utf-8"
    )
    store = ConfigSnapshotStore(path)
    _replace_contents(path, "{invalid")
    assert store.reload_if_changed().error == "JSONDecodeError"

    _replace_contents(path, '{"config_schema_version": 1, "ui_language": "uz"}')
    result = store.reload_if_changed()

    assert result.error is None
    assert result.snapshot.ui_language == "uz"
    assert store.last_error is None


def test_future_schema_and_invalid_task_ranges_are_rejected(tmp_path):
    path = tmp_path / "api_keys.json"
    path.write_text(
        '{"config_schema_version": 1, "ui_language": "ru"}', encoding="utf-8"
    )
    store = ConfigSnapshotStore(path)
    good = store.snapshot

    for values in (
        {"config_schema_version": 99, "ui_language": "en"},
        {"config_schema_version": 1, "ui_language": "en", "tasks_max_parallel": 9},
        {"config_schema_version": 1, "ui_language": "en", "tasks_max_parallel": True},
    ):
        _replace_contents(path, json.dumps(values))
        result = store.reload_if_changed()
        assert result.error == "ValueError"
        assert store.snapshot == good


def test_deleting_config_resets_only_supported_settings_to_defaults(tmp_path):
    path = tmp_path / "api_keys.json"
    path.write_text(
        '{"config_schema_version": 1, "ui_language": "uz"}', encoding="utf-8"
    )
    store = ConfigSnapshotStore(path)
    path.unlink()

    result = store.reload_if_changed()

    assert result.changed_keys == frozenset({"ui_language"})
    assert result.snapshot == ConfigSnapshot()


def test_main_window_applies_external_language_change(tmp_path):
    path = tmp_path / "api_keys.json"
    path.write_text(
        '{"config_schema_version": 1, "ui_language": "en"}', encoding="utf-8"
    )
    logs = []
    window = SimpleNamespace(
        _config_snapshot_store=ConfigSnapshotStore(path),
        _ui_language="en",
        _settings_center=None,
        _log_sig=SimpleNamespace(emit=logs.append),
    )
    _replace_contents(path, '{"config_schema_version": 1, "ui_language": "ru"}')

    MainWindow._reload_external_config(window)

    assert window._ui_language == "ru"
    assert logs == []


def test_main_window_reports_external_task_limit_restart_boundary(tmp_path):
    path = tmp_path / "api_keys.json"
    path.write_text(
        '{"config_schema_version": 1, "tasks_max_parallel": 2}',
        encoding="utf-8",
    )
    logs = []
    window = SimpleNamespace(
        _config_snapshot_store=ConfigSnapshotStore(path),
        _settings_center=None,
        _log_sig=SimpleNamespace(emit=logs.append),
    )
    _replace_contents(
        path, '{"config_schema_version": 1, "tasks_max_parallel": 4}'
    )

    MainWindow._reload_external_config(window)

    assert len(logs) == 1
    assert "engine is recreated" in logs[0]


def _profile(monkeypatch, tmp_path, **settings):
    from memory import config_manager

    path = tmp_path / "api_keys.json"
    if settings:
        path.write_text(json.dumps(settings), encoding="utf-8")
    monkeypatch.setattr(config_manager, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(config_manager, "CONFIG_FILE", path)
    return config_manager, lambda: json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("old", ("#00d4ff", "#00D4FF", "#f2f2f2", "#ffffff", "#000000"))
def test_new_look_forgets_an_old_default_accent_once(monkeypatch, tmp_path, old):
    config, read = _profile(monkeypatch, tmp_path, ui_color=old, user_name="Tony")
    assert config.migrate_qt_look()
    assert "ui_color" not in read()
    assert read()["user_name"] == "Tony"

    saved = (tmp_path / "api_keys.json").read_bytes()
    assert not config.migrate_qt_look()
    assert (tmp_path / "api_keys.json").read_bytes() == saved

    config.update_settings({"ui_color": old})  # chosen again: a real choice now
    assert not config.migrate_qt_look()
    assert read()["ui_color"] == old


def test_new_look_leaves_every_other_choice(monkeypatch, tmp_path):
    kept = {
        "ui_color": "#2764ff",
        "hud_style": "orbital",
        "workspace_layout": {"workspace": [600, 200], "center": [500, 100, 0]},
    }
    config, read = _profile(monkeypatch, tmp_path, **kept)
    assert config.migrate_qt_look()
    assert {key: read()[key] for key in kept} == kept


def test_saved_widths_of_the_narrower_side_panels_are_forgotten_once(
    monkeypatch, tmp_path
):
    old = {"main": [220, 760], "root": [980, 400]}
    config, read = _profile(
        monkeypatch,
        tmp_path,
        workspace_layout={**old, "center": [500, 100, 0]},
        qt_look=2,
    )
    assert config.migrate_qt_look()
    assert read()["workspace_layout"] == {"center": [500, 100, 0]}
    config.save_workspace_layout_settings(**old)  # pulled there again
    assert not config.migrate_qt_look()
    assert config.get_workspace_layout_settings()["main"] == old["main"]


@pytest.mark.parametrize("before", (0, 1))
def test_the_old_default_centrepiece_becomes_the_sphere_once(
    monkeypatch, tmp_path, before
):
    config, read = _profile(monkeypatch, tmp_path, hud_style="helix", qt_look=before)
    assert config.migrate_qt_look()
    assert read()["hud_style"] == config.get_hud_style() == "graphite"
    config.save_hud_style("helix")  # chosen again: a real choice now
    assert not config.migrate_qt_look()
    assert config.get_hud_style() == "helix"


@pytest.mark.parametrize("style", ("orbital", "core"))
def test_other_centrepieces_stay_with_who_chose_them(monkeypatch, tmp_path, style):
    config, _read = _profile(monkeypatch, tmp_path, hud_style=style, qt_look=1)
    assert config.migrate_qt_look()
    assert config.get_hud_style() == style


def test_a_new_profile_gets_the_sphere(monkeypatch, tmp_path):
    config, _read = _profile(monkeypatch, tmp_path)
    assert config.get_hud_style() == "graphite"


def test_a_colour_chosen_in_a_new_profile_is_never_taken_for_an_old_one(
    monkeypatch, tmp_path
):
    config, read = _profile(monkeypatch, tmp_path)
    config.migrate_qt_look()
    config.update_settings({"ui_color": "#00d4ff"})
    assert not config.migrate_qt_look()
    assert read()["ui_color"] == "#00d4ff"


def test_a_later_step_of_the_look_runs_once_after_the_first(monkeypatch, tmp_path):
    config, read = _profile(monkeypatch, tmp_path, ui_color="#ffffff")
    assert config.migrate_qt_look()
    config.update_settings({"ui_color": "#ffffff", "menu": 1})
    monkeypatch.setattr(
        config,
        "_QT_LOOK_STEPS",
        (*config._QT_LOOK_STEPS, lambda data: data.update(menu=2)),
    )
    assert config.migrate_qt_look()
    assert read()["menu"] == 2
    assert read()["ui_color"] == "#ffffff", "the first step does not run again"
    assert not config.migrate_qt_look()


def test_a_damaged_config_is_left_alone_by_the_new_look(monkeypatch, tmp_path):
    config, _read = _profile(monkeypatch, tmp_path)
    path = tmp_path / "api_keys.json"
    path.write_text("{broken", encoding="utf-8")
    assert not config.migrate_qt_look()
    assert path.read_text(encoding="utf-8") == "{broken"


def _saving_window(path, monkeypatch):
    from gui.app import main_window

    monkeypatch.setattr(main_window, "API_FILE", path)
    return SimpleNamespace(
        _log=SimpleNamespace(append_log=lambda _line: None),
        _preview_ui_opacity=lambda _value: None,
        _apply_theme_state=lambda **_state: True,
        setWindowTitle=lambda _text: None,
        _title_lbl=SimpleNamespace(
            setText=lambda _text: None, setToolTip=lambda _text: None
        ),
        hud=SimpleNamespace(),
        on_voice_change=None,
    )


def test_the_default_accent_is_never_written(monkeypatch, tmp_path):
    from gui.themes.tokens import DEFAULT_UI_COLOR

    path = tmp_path / "api_keys.json"
    path.write_text('{"ui_color": "#2764ff"}', encoding="utf-8")
    window = _saving_window(path, monkeypatch)

    def saved():
        return json.loads(path.read_text(encoding="utf-8")).get("ui_color")

    def appearance(colour):
        assert MainWindow._apply_appearance_settings(window, "", "", colour, "", 100)

    def identity(colour):
        assert MainWindow._apply_name_update(window, "JARVIS", "Tony", colour)

    for save in (appearance, identity):
        save(DEFAULT_UI_COLOR)
        assert saved() is None
        save("#00d4ff")
        assert saved() == "#00d4ff"

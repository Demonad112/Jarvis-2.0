"""The Gemini key never reaches the settings file in plain text."""

import ast
import json
from pathlib import Path

import pytest

from core import config_secrets, secretstore
from memory import config_manager as config

KEY = "test-gemini-key-0123456789abcdef"


@pytest.fixture
def config_file(tmp_path, monkeypatch):
    path = tmp_path / "api_keys.json"
    monkeypatch.setattr(config, "CONFIG_FILE", path)
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    if not secretstore.available():
        monkeypatch.setattr("core.oskey.key", lambda: b"k" * 32)
    return path


def _write(path, **values):
    path.write_text(json.dumps({"config_schema_version": 1, **values}), "utf-8")


@pytest.mark.parametrize("save", [config.save_gemini_key, config.save_api_keys])
def test_saved_key_is_protected_on_disk_and_readable(config_file, save):
    save(KEY)
    assert KEY not in config_file.read_text(encoding="utf-8")
    assert config.get_gemini_key() == KEY
    assert config.is_configured()


def test_plaintext_key_is_migrated_once_without_touching_the_rest(config_file):
    _write(config_file, gemini_api_key=KEY, ui_language="uz", extension={"a": [1]})
    assert config.get_gemini_key() == KEY, "an older file must keep working"
    assert config.protect_stored_secrets() is True
    raw = json.loads(config_file.read_text(encoding="utf-8"))
    assert config_secrets.is_sealed(raw["gemini_api_key"])
    assert raw["ui_language"] == "uz" and raw["extension"] == {"a": [1]}
    assert config.get_gemini_key() == KEY
    before = config_file.read_bytes()
    assert config.protect_stored_secrets() is False
    assert config_file.read_bytes() == before


def test_failed_protection_leaves_the_file_unchanged(config_file, monkeypatch):
    _write(config_file, gemini_api_key=KEY)
    before = config_file.read_bytes()
    monkeypatch.setattr(secretstore, "reveal", lambda *_a, **_k: "something else")
    with pytest.raises(secretstore.SecretStoreError):
        config.protect_stored_secrets()
    assert config_file.read_bytes() == before


def test_rollback_restores_the_plain_value(config_file):
    config.save_gemini_key(KEY)
    assert config.unprotect_stored_secrets() is True
    raw = json.loads(config_file.read_text(encoding="utf-8"))
    assert raw["gemini_api_key"] == KEY


def test_key_from_another_computer_reads_as_missing_and_is_kept(config_file):
    foreign = secretstore.protect(KEY, "another-setting")
    _write(config_file, gemini_api_key=foreign)
    assert not config.is_configured()
    config.save_country_code("UZ")
    config.unprotect_stored_secrets()
    raw = json.loads(config_file.read_text(encoding="utf-8"))
    assert raw["gemini_api_key"] == foreign


def test_unrelated_save_does_not_put_the_key_back_in_plain_text(config_file):
    config.save_gemini_key(KEY)
    config.save_country_code("UZ")
    assert KEY not in config_file.read_text(encoding="utf-8")


def test_every_direct_reader_opens_the_key(config_file, monkeypatch):
    from types import SimpleNamespace

    import config as config_package
    from actions import computer_control
    from core import gemini
    from dashboard import server
    from plugins import chat_takeover

    config.save_gemini_key(KEY)
    paths = SimpleNamespace(api_config_file=config_file)
    monkeypatch.setattr(gemini, "_KEY_FILE", config_file)
    monkeypatch.setattr(gemini, "_cached_key", None)
    monkeypatch.setattr(computer_control, "_CONFIG_PATH", config_file)
    monkeypatch.setattr(config_package, "_CONFIG_PATH", config_file)
    for module in (server, chat_takeover):
        monkeypatch.setattr(module, "PATHS", paths)
    assert gemini.api_key(refresh=True) == KEY
    assert computer_control._get_api_key() == KEY
    assert server._get_gemini_key() == KEY
    assert chat_takeover._config()["gemini_api_key"] == KEY
    assert config_package.get_config()["gemini_api_key"] == KEY


def test_identity_settings_cannot_write_an_opened_key_back(config_file, monkeypatch):
    from gui.app import main_window

    config.save_gemini_key(KEY)
    monkeypatch.setattr(main_window, "API_FILE", config_file)
    assert config_secrets.is_sealed(main_window._read_full_config()["gemini_api_key"])


def test_the_keys_of_other_models_are_protected_too(config_file):
    config.save_provider_config(
        "openai_compat", {"api_key": KEY, "model": "m"}, "online"
    )
    config.save_providers(environment="offline", creds={"whisper": {"api_key": KEY}})
    assert KEY not in config_file.read_text(encoding="utf-8")
    stored = config.get_provider_config("openai_compat", "online")
    assert stored == {"api_key": KEY, "model": "m"}
    # Another field, or the whole form saved back, does not expose it again.
    config.save_provider_config("openai_compat", stored, "online")
    config.save_provider_config("openai_compat", {"model": "n"}, "online")
    assert KEY not in config_file.read_text(encoding="utf-8")
    assert config.get_provider_config("openai_compat", "online")["api_key"] == KEY
    assert config.get_provider_config("whisper", "offline")["api_key"] == KEY
    config.save_provider_config("openai_compat", {"api_key": ""}, "online")
    assert config.get_provider_config("openai_compat", "online")["api_key"] == ""


def test_the_plain_keys_of_other_models_are_migrated_and_can_go_back(config_file):
    creds = {"openai_compat": {"api_key": KEY, "model": "m"}, "elevenlabs": {}}
    _write(config_file, providers={"creds": creds, "creds_online": creds, "x": 1})
    assert config.get_provider_config("openai_compat", "online")["api_key"] == KEY
    assert config.protect_stored_secrets() is True
    assert KEY not in config_file.read_text(encoding="utf-8")
    assert config.get_provider_config("openai_compat", "online")["api_key"] == KEY
    assert config.protect_stored_secrets() is False
    assert config.unprotect_stored_secrets() is True
    raw = json.loads(config_file.read_text(encoding="utf-8"))
    assert raw["providers"] == {"creds": creds, "creds_online": creds, "x": 1}


# ── what plugins keep ────────────────────────────────────────────────────────

TOKEN = "123456:test-bot-token-abcdef"


def _shipped_password_fields():
    """(plugin file, field) of every password field in the shipped plugins."""
    root = Path(__file__).resolve().parents[1] / "plugins"
    for path in sorted(root.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if not isinstance(node, ast.Dict):
                continue
            pairs = {
                key.value: value
                for key, value in zip(node.keys, node.values)
                if isinstance(key, ast.Constant)
            }
            kind, field = pairs.get("type"), pairs.get("key")
            if isinstance(kind, ast.Constant) and kind.value == "password":
                transient = pairs.get("transient")
                if not (isinstance(transient, ast.Constant) and transient.value):
                    yield path.name, field.value


def test_the_token_of_a_plugin_is_protected_and_the_plugin_reads_it(config_file):
    config.save_plugin_config(
        "telegram_remote", {"bot_token": TOKEN, "allowed_chat_ids": "42"}
    )
    raw = json.loads(config_file.read_text(encoding="utf-8"))
    stored = raw["plugin_config"]["telegram_remote"]
    assert config_secrets.is_sealed(stored["bot_token"])
    assert stored["allowed_chat_ids"] == "42", "other settings stay readable"
    assert config.get_plugin_config("telegram_remote")["bot_token"] == TOKEN


def test_plain_plugin_secrets_are_migrated_and_can_go_back(config_file):
    values = {"printer": {"access_code": "code-1", "ip": "10.0.0.2"}}
    _write(config_file, plugin_config=values)
    assert config.get_plugin_config("printer")["access_code"] == "code-1"
    assert config.protect_stored_secrets() is True
    assert "code-1" not in config_file.read_text(encoding="utf-8")
    assert config.protect_stored_secrets() is False
    assert config.unprotect_stored_secrets() is True
    raw = json.loads(config_file.read_text(encoding="utf-8"))
    assert raw["plugin_config"] == values


def test_an_unrelated_save_leaves_the_token_protected(config_file):
    config.save_plugin_config("google", {"token": '{"refresh_token": "r-1"}'})
    before = json.loads(config_file.read_text(encoding="utf-8"))["plugin_config"]
    config.save_country_code("UZ")
    # The whole form saved again with the same token is no change either.
    config.save_plugin_config("google", config.get_plugin_config("google"))
    after = json.loads(config_file.read_text(encoding="utf-8"))["plugin_config"]
    assert after == before


def test_a_token_that_does_not_open_here_is_not_lost_with_the_form(config_file):
    foreign = secretstore.protect(TOKEN, "another-setting")
    _write(config_file, plugin_config={"telegram_remote": {"bot_token": foreign}})
    form = config.get_plugin_config("telegram_remote")
    assert form["bot_token"] == ""
    config.save_plugin_config("telegram_remote", {**form, "allowed_chat_ids": "7"})
    raw = json.loads(config_file.read_text(encoding="utf-8"))
    assert raw["plugin_config"]["telegram_remote"]["bot_token"] == foreign
    config.save_plugin_config("telegram_remote", {"bot_token": TOKEN})
    assert config.get_plugin_config("telegram_remote")["bot_token"] == TOKEN


def test_a_token_can_be_removed(config_file):
    config.save_plugin_config("telegram_remote", {"bot_token": TOKEN})
    config.save_plugin_config("telegram_remote", {"bot_token": ""})
    raw = json.loads(config_file.read_text(encoding="utf-8"))
    assert raw["plugin_config"]["telegram_remote"]["bot_token"] == ""


def test_every_password_field_of_a_shipped_plugin_is_known_by_its_name():
    found = list(_shipped_password_fields())
    assert found
    unknown = [
        one for one in found if not config_secrets.is_secret_field("any", one[1])
    ]
    assert not unknown, "protect_stored_secrets runs before plugins are loaded"


def test_a_password_field_of_an_added_plugin_is_protected(config_file, monkeypatch):
    monkeypatch.setattr(config_secrets, "_declared", set())
    config_secrets.declare("mine", [{"key": "pin", "type": "password"}, {"key": "a"}])
    config.save_plugin_config("mine", {"pin": "4711", "a": "plain"})
    raw = json.loads(config_file.read_text(encoding="utf-8"))["plugin_config"]["mine"]
    assert config_secrets.is_sealed(raw["pin"]) and raw["a"] == "plain"
    assert config.get_plugin_config("mine") == {"pin": "4711", "a": "plain"}

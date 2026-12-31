"""Tests for Gemini 30-voice catalog, JARVIS voice presets, and Piper preset parity."""

from memory import config_manager as config
from providers import tts_piper


EXPECTED_30_VOICES = [
    "Charon",
    "Puck",
    "Kore",
    "Fenrir",
    "Aoede",
    "Orus",
    "Zephyr",
    "Leda",
    "Iapetus",
    "Sulafat",
    "Algieba",
    "Alnilam",
    "Rasalgethi",
    "Sadaltager",
    "Schedar",
    "Achird",
    "Umbriel",
    "Sadachbia",
    "Algenib",
    "Enceladus",
    "Zubenelgenubi",
    "Erinome",
    "Gacrux",
    "Despina",
    "Vindemiatrix",
    "Achernar",
    "Callirrhoe",
    "Autonoe",
    "Laomedeia",
    "Pulcherrima",
]

EXPECTED_PRESETS = {
    "classic_jarvis": ("Charon", "en_GB-northern_english_male-medium", "en-GB"),
    "deep_analytical": ("Orus", "en_GB-aru-medium", "en-GB"),
    "crisp_executive": ("Kore", "en_GB-cori-medium", "en-GB"),
    "warm_conversational": ("Sulafat", "en_GB-alba-medium", "en-GB"),
    "fast_tactical": ("Iapetus", "en_US-joe-medium", "en-US"),
}


def test_available_voices_contains_all_30_verified_gemini_voices():
    assert len(config.AVAILABLE_VOICES) == 30
    assert len(set(config.AVAILABLE_VOICES)) == 30
    assert config.AVAILABLE_VOICES == EXPECTED_30_VOICES
    assert config.AVAILABLE_VOICES[:5] == ["Charon", "Puck", "Kore", "Fenrir", "Aoede"]
    assert config.DEFAULT_VOICE == "Charon"


def test_voice_presets_mapping_and_piper_parity():
    assert config.DEFAULT_VOICE_PRESET == "classic_jarvis"
    assert set(config.VOICE_PRESETS.keys()) == set(EXPECTED_PRESETS.keys())
    assert set(tts_piper.PIPER_VOICE_PRESETS.keys()) == set(EXPECTED_PRESETS.keys())

    for preset_id, (gemini_voice, piper_voice, locale) in EXPECTED_PRESETS.items():
        spec = config.VOICE_PRESETS[preset_id]
        assert spec["gemini"] == gemini_voice
        assert spec["gemini"] in config.AVAILABLE_VOICES
        assert spec["piper"] == piper_voice
        assert spec["locale"] == locale
        assert tts_piper.PIPER_VOICE_PRESETS[preset_id] == piper_voice
        assert tts_piper.preset_voice_for(preset_id) == piper_voice


def test_en_gb_alan_is_excluded_from_all_presets():
    for spec in config.VOICE_PRESETS.values():
        assert "en_GB-alan" not in spec["piper"]
    for voice_id in tts_piper.PIPER_VOICE_PRESETS.values():
        assert "en_GB-alan" not in voice_id


def test_piper_preset_voice_for_fallbacks():
    default_piper = tts_piper.PIPER_VOICE_PRESETS["classic_jarvis"]
    assert tts_piper.preset_voice_for(None) == default_piper
    assert tts_piper.preset_voice_for("") == default_piper
    assert tts_piper.preset_voice_for("   ") == default_piper
    assert tts_piper.preset_voice_for("unknown_preset") == default_piper
    assert tts_piper.preset_voice_for("  fast_tactical  ") == "en_US-joe-medium"


def test_voice_and_preset_persistence_and_fallback(monkeypatch):
    stored: dict[str, str] = {}

    monkeypatch.setattr(config, "load_api_keys", lambda: dict(stored))
    monkeypatch.setattr(config, "_patch_config", lambda **kwargs: stored.update(kwargs))

    # Defaults when unset
    assert config.get_voice() == "Charon"
    assert config.get_voice_preset() == "classic_jarvis"

    # Saving one of the newly added 30 voices persists cleanly
    config.save_voice("Sulafat")
    assert stored["voice_name"] == "Sulafat"
    assert config.get_voice() == "Sulafat"

    # Unknown voice falls back to Charon
    config.save_voice("NotARealVoice")
    assert stored["voice_name"] == "Charon"
    assert config.get_voice() == "Charon"

    # Saving a preset persists preset and synchronizes Gemini voice by default
    chosen = config.save_voice_preset("deep_analytical")
    assert chosen == "deep_analytical"
    assert stored["voice_preset"] == "deep_analytical"
    assert stored["voice_name"] == "Orus"
    assert config.get_voice_preset() == "deep_analytical"
    assert config.get_voice() == "Orus"

    # Saving a preset with apply_voice=False leaves voice_name untouched
    chosen = config.save_voice_preset("fast_tactical", apply_voice=False)
    assert chosen == "fast_tactical"
    assert stored["voice_preset"] == "fast_tactical"
    assert stored["voice_name"] == "Orus"

    # Unknown preset collapses to default
    chosen = config.save_voice_preset("nonexistent_preset")
    assert chosen == "classic_jarvis"
    assert stored["voice_preset"] == "classic_jarvis"
    assert stored["voice_name"] == "Charon"

    # Corrupted stored values fall back cleanly on read
    stored["voice_preset"] = "corrupted_value"
    stored["voice_name"] = "corrupted_voice"
    assert config.get_voice_preset() == "classic_jarvis"
    assert config.get_voice() == "Charon"

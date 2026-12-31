from core import i18n
from memory import translations


def test_supported_languages_are_copy():
    languages = i18n.supported()
    languages.clear()
    assert i18n.supported()


def test_current_falls_back_to_english(monkeypatch):
    monkeypatch.setattr("memory.config_manager.get_ui_language", lambda: "invalid")
    assert i18n.current() == "en"


def test_translation_preserves_missing_placeholders(monkeypatch):
    monkeypatch.setattr(i18n, "current", lambda: "en")
    assert i18n.t("Missing {name}") == "Missing {name}"


def test_explicit_language_falls_back_to_english():
    assert i18n.in_language("Unknown phrase", "unsupported") == "Unknown phrase"


def test_non_string_is_returned_unchanged():
    assert i18n.t(None) is None


def test_external_ui_locales_are_complete_and_valid():
    assert set(i18n.supported()) == {"en", "ru", "uz"}
    report = translations.locale_diagnostics()
    for language, details in report.items():
        assert details["load_error"] == "", language
        assert details["missing"] == [], (language, details["missing"])
        assert details["extra"] == [], (language, details["extra"])
        assert details["placeholder_mismatch"] == [], (
            language,
            details["placeholder_mismatch"],
        )


def test_nothing_stands_outside_the_translations_of_a_catalog():
    """A text beside "translations" is never read, and no other check sees it."""
    import json

    for language in i18n.supported():
        path = translations._locale_dir() / f"{language}.json"
        document = json.loads(path.read_text(encoding="utf-8"))
        assert set(document) == {"language", "language_name", "translations"}, language


def test_every_text_of_the_core_is_in_the_catalogs():
    """A text the English catalog lacks is shown in English in every language."""
    import ast
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    known = translations._TRANSLATIONS["en"]
    helpers = {"_t", "_tr", "t", "tr", "in_language", "translate"}
    folders = ("actions", "core", "jarvis_core", "memory", "plugins", "providers")
    seen = 0
    unknown = []
    for path in (file for name in folders for file in (root / name).rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            name = getattr(node.func, "attr", getattr(node.func, "id", ""))
            text = node.args[0]
            if (
                name in helpers
                and isinstance(text, ast.Constant)
                and isinstance(text.value, str)
            ):
                seen += 1
                if text.value not in known:
                    unknown.append(f"{path.relative_to(root)}:{node.lineno}: {text.value}")
    assert seen > 400  # the scan still finds the calls
    assert not unknown, unknown


def test_coverage_scanner_finds_the_texts_of_the_stage():
    from pathlib import Path

    from tools.i18n_coverage import scan_stage

    root = Path(__file__).resolve().parents[1]
    found, callsites = scan_stage(root)
    assert found
    assert callsites >= len(found)
    assert "Play" in found


def test_strict_coverage_fails_for_catalog_diagnostics():
    from tools.i18n_coverage import has_locale_errors

    clean = {
        "en": {
            "missing": [],
            "extra": [],
            "placeholder_mismatch": [],
            "load_error": "",
        }
    }
    assert not has_locale_errors(clean)
    for key, issue in (
        ("missing", ["phrase"]),
        ("extra", ["phrase"]),
        ("placeholder_mismatch", ["phrase"]),
        ("load_error", "invalid json"),
    ):
        broken = {"en": {**clean["en"], key: issue}}
        assert has_locale_errors(broken), key


def test_a_known_text_differs_in_each_language():
    source = "Settings"
    russian = translations.translate(source, "ru")
    uzbek = translations.translate(source, "uz")
    assert russian != source
    assert uzbek != source
    assert translations.translate(source, "en") == source


def test_low_resource_mode_has_its_name_in_each_language():
    text = "Low-resource mode"
    assert translations.translate(text, "ru") == "Режим низкой нагрузки"
    assert translations.translate(text, "uz") == "Kam resursli rejim"


def test_catalog_loader_rejects_duplicate_json_keys(tmp_path, monkeypatch):
    locale_dir = tmp_path / "locales"
    locale_dir.mkdir()
    (locale_dir / "en.json").write_text(
        '{"language":"en","language_name":"English",'
        '"translations":{"Settings":"Settings","Settings":"Preferences"}}',
        encoding="utf-8",
    )
    monkeypatch.setattr(translations, "_locale_dir", lambda: locale_dir)
    _name, _catalog, error = translations._load_catalog("en")
    assert "duplicate locale key: Settings" in error


def test_no_text_lost_letters_to_a_wrong_encoding():
    """71 Uzbek texts read "yorlig?i" for "yorlig‘i"; nothing noticed."""
    from tools.i18n_coverage import damaged_texts

    assert damaged_texts({"en": {"Exit?": "Exit?"}, "uz": {"Exit?": "Yo?q?"}})["uz"]
    assert damaged_texts({"en": {"Open...": "Open..."}, "uz": {"Open...": "Och?"}})[
        "uz"
    ]
    found = {
        code: keys
        for code, keys in damaged_texts(translations._TRANSLATIONS).items()
        if keys
    }
    assert not found

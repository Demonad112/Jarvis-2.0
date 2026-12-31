# UI localization coverage

The interface of the installer's window is in English, Russian and Uzbek. Its
catalogs are `locales/ui/{en,ru,uz}.json`; `memory.translations` loads them from the
source tree and from the PyInstaller resource root, and `core.i18n` is the way in for
the core, actions and plugins.

The Qt window (`gui/`) is in English only since 2026-12-31. Its texts stand in the
code, and `gui/i18n.py` only fills their placeholders. It neither shows nor changes the
saved interface language. Texts that the core writes into it are kept in English by
`core.i18n.keep_to`, which `main.py` calls before it opens the window; what JARVIS
speaks still follows the saved language.

Run `python -m tools.i18n_coverage --strict` from the repository root. It fails for
missing or extra entries in a catalog, different placeholders, a catalog that does not
load, letters lost to a wrong encoding, and for literal texts of the stage
(`gui/stage*.py`, drawn beside the installer's window) that no catalog has. It cannot
see texts that are put together while the program runs.

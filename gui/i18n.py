"""Words of the Qt window, which is in English only.

The interface language that is saved belongs to the window of the installer and
is left alone here. Its catalogs are read through :mod:`core.i18n`.
"""

from __future__ import annotations


def words(text: str, **values: object) -> str:
    """The text with its placeholders filled."""
    return text.format(**values) if values else text

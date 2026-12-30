"""Centralized, deterministic theme application for the JARVIS Qt UI.

Every widget stylesheet is kept as a source snapshot paired with the semantic
palette that was active when it was authored. Theme changes are always rendered
from that snapshot, never by repeatedly replacing colours in already-mutated QSS.
Custom-painted widgets can implement apply_jarvis_theme() to refresh cached
paint colours after the semantic tokens change.
"""

from __future__ import annotations

import re
import weakref
from typing import Callable, Iterable

from PyQt6.QtCore import QEvent, QObject
from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QApplication, QToolTip, QWidget

from gui.themes.tokens import (
    C,
    apply_ui_accent,
    apply_ui_theme,
    current_palette,
    primary_fill,
)


class ThemeManager(QObject):
    """Single owner of live theme transitions, Qt palettes and widget refresh."""

    _instances = weakref.WeakKeyDictionary()

    def __init__(self, app: QApplication):
        super().__init__(app)
        self._app = app
        self._applying = False
        self._sources = weakref.WeakKeyDictionary()
        self._app.installEventFilter(self)
        self._capture_all()

    @classmethod
    def for_app(cls, app: QApplication | None = None) -> "ThemeManager":
        selected_app = app or QApplication.instance()
        if selected_app is None:
            raise RuntimeError("ThemeManager requires an active QApplication")
        manager = cls._instances.get(selected_app)
        if manager is None:
            manager = cls(selected_app)
            cls._instances[selected_app] = manager
        return manager

    def eventFilter(self, watched, event):
        if (
            not self._applying
            and event.type() == QEvent.Type.StyleChange
            and isinstance(watched, QWidget)
        ):
            self._capture_widget(watched)
        return False

    def _capture_widget(self, widget: QWidget) -> None:
        try:
            self._sources[widget] = (widget.styleSheet(), current_palette())
        except RuntimeError:
            self._sources.pop(widget, None)

    def _capture_all(self) -> None:
        for widget in self._app.allWidgets():
            self._capture_widget(widget)

    @staticmethod
    def _replace(source: str, old: dict[str, str], new: dict[str, str]) -> str:
        """Put the new colours where the old ones stand. Every token has a value
        of its own (``tokens._distinct``), so a value names one token."""
        targets = {
            value.lower(): new[key]
            for key, value in old.items()
            if key in new and new[key].lower() != value.lower()
        }
        return re.sub(
            r"#[0-9a-fA-F]{6}\b",
            lambda match: targets.get(match.group(0).lower(), match.group(0)),
            source,
        )

    def _render_widget(
        self, widget: QWidget, source: str, palette: dict[str, str]
    ) -> None:
        rendered = self._replace(source, palette, current_palette())
        if widget.styleSheet() != rendered:
            widget.setStyleSheet(rendered)

    def retheme(self, old: dict[str, str], new: dict[str, str]) -> None:
        """Compatibility bridge for legacy callers; new code should use apply()."""
        self._applying = True
        try:
            for widget in self._app.allWidgets():
                source = widget.styleSheet()
                rendered = self._replace(source, old, new)
                if rendered != source:
                    widget.setStyleSheet(rendered)
                widget.update()
        finally:
            self._applying = False
        self._capture_all()

    def _apply_native_palette(self) -> None:
        palette = self._app.palette()
        roles = {
            QPalette.ColorRole.Window: C.BG,
            QPalette.ColorRole.WindowText: C.TEXT,
            QPalette.ColorRole.Base: C.PANEL2,
            QPalette.ColorRole.AlternateBase: C.PANEL2,
            QPalette.ColorRole.ToolTipBase: C.PANEL,
            QPalette.ColorRole.ToolTipText: C.TEXT,
            QPalette.ColorRole.Text: C.TEXT,
            QPalette.ColorRole.Button: C.PANEL,
            QPalette.ColorRole.ButtonText: C.TEXT,
            QPalette.ColorRole.BrightText: C.PRI,
            QPalette.ColorRole.Highlight: primary_fill(),
            QPalette.ColorRole.HighlightedText: C.ON_PRI,
            QPalette.ColorRole.Link: C.ACCENT_TEXT,
            QPalette.ColorRole.LinkVisited: C.ACCENT_TEXT,
        }
        for role, value in roles.items():
            palette.setColor(role, QColor(value))
        self._app.setPalette(palette)
        QToolTip.setPalette(palette)  # does not follow the application's

    def apply(
        self,
        *,
        accent: str | None = None,
        mode: str | None = None,
        refresh_callbacks: Iterable[Callable[[], object]] = (),
    ) -> bool:
        """Apply one atomic theme transition and refresh all theme-aware UI."""
        if accent is not None and (
            not isinstance(accent, str)
            or not re.fullmatch(r"#[0-9a-fA-F]{6}", accent.strip())
        ):
            return False
        if mode is not None and str(mode).strip().lower() not in {
            "dark",
            "light",
            "black",
            "white",
        }:
            return False

        selected_mode = str(mode or "").strip().lower() if mode is not None else None
        if selected_mode == "black":
            selected_mode = "dark"
        elif selected_mode == "white":
            selected_mode = "light"

        self._applying = True
        try:
            if selected_mode is not None and not apply_ui_theme(selected_mode):
                return False
            if accent is not None and not apply_ui_accent(accent):
                return False
            for widget, (source, source_palette) in list(self._sources.items()):
                try:
                    self._render_widget(widget, source, source_palette)
                except RuntimeError:
                    self._sources.pop(widget, None)
            self._apply_native_palette()
            for widget in self._app.allWidgets():
                widget.update()
        finally:
            self._applying = False

        # Complex layout-specific QSS is rebuilt by its owning window.
        for callback in refresh_callbacks:
            try:
                callback()
            except Exception as exc:
                print(f"[Theme] owner refresh failed: {exc}")

        # Custom-painted controls refresh cached semantic colours explicitly.
        for widget in self._app.allWidgets():
            refresh = getattr(widget, "apply_jarvis_theme", None)
            if callable(refresh):
                try:
                    refresh()
                except Exception as exc:
                    print(
                        f"[Theme] widget refresh failed for {type(widget).__name__}: {exc}"
                    )
        self._app.sendPostedEvents(None, QEvent.Type.UpdateRequest)
        return True

# The previous window (Qt)

What `jarvis` opens from a source checkout, and the only window on macOS and Linux. It gets no new features by plan; its look is Graphite. Almost all of it is `gui/app/main_window.py`, about 19,000 lines.

## Character

A science-fiction HUD in the Graphite look, dark only and in English only: grey ground, ice for structure, gold for live; captions in Inter, status chip and sound bars. The opposite of the new window's calm glass. Do not mix the two languages by accident.

The centrepiece is `HudCanvas`, chosen by `hud_style` (Settings → Appearance, or Showcase): **graphite** (default, the sphere in `gui/components/sphere.py` on the grid of `gui/components/ground.py`), helix (`_paint_helix`), orbital (`_paint_orb3d`), core (`_paint_core`). The style changes at once.

## Graphite, the look

Finished: phases 0 to 9 are merged, and the task, reminder, context and activity panels and the lock followed. `design/graphite/` is the specification it was built from (its pictures were the target); `HANDOFF.md` says where the window differs, and why. Do not "correct" the window to the specification without reading that.

- Shared parts: `gui/components/panel.py` (side panels, tabs, tags, icon buttons) and `gui/components/controls.py` (one style sheet for menus, questions, palette, settings and setup).
- Still in the older shape, with new fonts and colours only: remote key, clipboard, quick actions, screen region, quiz, results, camera.
- Removed on the user's word: light theme, other languages, mini orb, toasts, quick drawer. Do not bring them back.
- Not verified: painting time on the user's laptop, and the window on a real Windows PC.

Gold means live, ice means structure; states by shape and word, not colour alone. Painting time is limited (`HANDOFF.md`), so in `sphere.py` what stands still is one prepared picture and light a prepared spot, never a blur.

Previews, without opening JARVIS or touching the profile, into `design/out/`:

```
python design/preview_window.py --state listening      whole window, sample data
python design/preview_screens.py <name>                dialogs and panels
python design/preview_look.py --style graphite         centrepiece, controls, palette
python design/preview_look.py --time                   painting time
```

## Layout

| Place | Built by | Content |
|---|---|---|
| Header | `MainWindow._build_header` | Core, connection, goal of the chat, time, microphone; what shows or hides a part is in the View menu |
| Left | `_build_left_panel`, `_build_project_explorer` | Tabs: system (four rings, load history, details), activity, project files |
| Centre | `HudCanvas` | The centrepiece; camera, video and the editor take its place |
| Lower | `_build_content_panel`, `_build_quiz_panel`, `_build_terminal_panel` | Results and quiz under the orb; debug console and terminal as tabs under left and centre |
| Right | `_build_right_panel` | Tabs: chat, context, tasks with reminders; below them the computer-control pill, Interrupt, Stop everything and the input row |
| Input | `_build_input_row` | Mute, a + menu (file, goal, lectures), lecture recording, send; goal, screenshot and file are chips above |
| Overlays | `ConfirmBanner`, `RemoteKeyOverlay` | Question, phone key. `ProvidersOverlay`, `PluginManagerOverlay`, `MemoryOverlay`, `CustomizeOverlay` and `AudioDeviceOverlay` keep the name but are now embedded in settings pages |

Only here: built-in editor, terminal, project explorer, cursor assistant (follower, radial menu, screen region), command palette, developer page, lecture recording, typed-command MCP servers. Lessons, glass panels and quiet cards are only in the new window; the plan of the day opens here as a text.

Keys: `Ctrl+K` palette, `F4` microphone, `F11` full screen, `Esc` interrupt, `Ctrl+S` in the editor. Double-click the centrepiece to mute. Configurable hotkeys for push to talk, cursor assistant and screen region.

## Classes

- `JarvisUI`: the `UiPort` implementation; the core sees only this.
- `MainWindow`: everything else. Methods called from other threads emit a `pyqtSignal`; a direct call into a widget from a worker thread is a bug.
- Smaller, reusable pieces live in `gui/components/`, `gui/panels/`, `gui/settings/`. Put new code there.

## Theme

`gui/themes/tokens.py` (colours `C`, `Space` 4/8/12/16/24/32, `Radius` 6/10/14/18, `Motion`, `Focus`), `typography.py` (Inter and JetBrains Mono from `assets/fonts/`; call `load_fonts()` after the QApplication exists), `styles.py`, `manager.py`. Read values there. Words in a colour use the `_TEXT` tokens, words on the accent `ON_PRI` over `primary_fill()`.

Dark only, any accent; the accent changes only the ice, not surfaces, words or states. The default accent is not written to the config. `migrate_qt_look()` (`memory/config_manager.py`) runs once per new step when the window opens; `qt_look` counts the steps, so add new ones at the end. It is separate from the new window's `look`; the settings of one do nothing in the other.

Traps:
- `ThemeManager` switches by **replacing colour values inside finished stylesheets**. So no two tokens may have the same value; `_distinct` in `tokens.py` sees to it. A literal that equals a token changes with it.
- Many colours, radii and `setStyleSheet` calls in `main_window.py` are literal, so changing a token does not reach everything.
- A style sheet without a selector on a panel also takes the background from the tooltips inside it. Name the widget in the rule.
- A new centrepiece must set `_orb_hit_center` and `_orb_hit_radius`, or double-click-to-mute stops working. `tests/test_cursor_assistant_ui.py` pins the older three, `tests/test_graphite_sphere.py` the sphere, `tests/test_main_window_look.py` the switch between styles.
- Low-resource mode stops the animation at rest; speech, thinking and the pointer wake it, at about 30 instead of 60 pictures a second and without the falling glyphs. A design must work as a still image.
- Painting is on the processor; avoid blur and many shapes.

## Binding

Import Qt through `core/qt/` in new code, so plugins never load a second binding. PyQt6 by default, PySide6 with `QT_API=pyside6`. Nearly all of `gui/` except the `gui/stage*.py` files still imports `PyQt6` directly.

## Settings

`gui/settings/settings_center.py` with metadata in `gui/settings/registry.py`; pages are built by `MainWindow._build_*_settings_page` or `gui/settings/categories/`. A setting shared by both windows needs work in **both** `jarvis_core/settings.py` and here.

## Texts

Plain English strings in the code, with `.format()` for placeholders. Only `gui/stage*.py` uses `locales/ui/`, because the Rust window shows it; `python -m tools.i18n_coverage --strict` checks those. What JARVIS speaks still follows the saved language.

## Before a look change

The second half of `design/LOOK.md` lists where each part of the look lives and the tests to run.

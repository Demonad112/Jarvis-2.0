# How JARVIS's look is built

Read this before changing the look. It covers the **Qt window**, the one `jarvis` opens from source.

## Two windows, two looks

| | Qt window (this guide) | New window (Rust) |
|---|---|---|
| Opens with | `jarvis` from this checkout | the 2.0.2 installer |
| Look | wireframe orb, dark HUD panels | small drop of glass, floating windows |
| Changed by | Python in `gui/` | its Settings, or Rust in `desktop/crates/app/src/` (`look.rs`, `style.rs`, `glass.rs`, `orb.rs`) |
| Needs | Python only | Rust and a long build |

The new window offers theme, accent, size, glass or solid, density, corners and tint without code (`LOOK_CHOICES` in `memory/config_manager.py`). Those choices do nothing in the Qt window.

## What can be changed without code

Settings → Appearance: dark or light, any accent colour, window opacity (60–100%). A custom accent also tints every surface; only the default cyan keeps the original near-black blue.

`hud_style` (`core` / `orbital`) looks like a setting but **has no effect**: the Qt window always draws the orb.

## Where the look lives

| Part | Place |
|---|---|
| Colours | `gui/themes/tokens.py`: `_DARK_SURFACES`, `_LIGHT_SURFACES`, `_DARK_ACCENT_BASE`, `_LIGHT_ACCENT_BASE`; status colours in class `C` |
| Spacing, corners, motion, focus | `Space`, `Radius`, `Motion`, `Focus` in the same file |
| Fonts | `gui/themes/typography.py` (Inter, JetBrains Mono, with system fallbacks); the files are in `assets/fonts/` and `load_fonts()` registers them |
| Buttons, fields, lists, tabs, scrollbars, menus | `gui/themes/styles.py` |
| Live theme switching | `gui/themes/manager.py` |
| Centrepiece | `HudCanvas` in `gui/app/main_window.py` |
| Main layout | `MainWindow._build_header`, `_build_left_panel`, `_build_right_panel`, `_build_input_row`, `_build_footer` |
| Mini window | `MiniOrb`, `_MiniOrbPaint` |
| Icons | `assets/icons/*.svg`, tinted in code |

### The centrepiece

`HudCanvas.paintEvent` draws, in order: the card, falling digits (`_paint_matrix`), the orb (`_paint_orb3d`), the status chip and the sound bars.

- `_core_colours()` picks the colours for muted and thinking.
- `_step()` moves the animation; `_amp_disp` (0–1) is the smoothed sound level, `_core_phase` and `_orb_rot` are the clocks.
- `_paint_core()` is a complete second design, a reactor, that nothing calls.
- A replacement must set `_orb_hit_center` and `_orb_hit_radius`, or the pointer and double-click-to-mute stop working.

## Traps

- **Tokens do not reach everything.** `main_window.py` has over 60 literal colours and about 380 `setStyleSheet` calls. Corner radii are written as numbers (3 to 14 px), so changing `Radius` alone changes little.
- **Themes are switched by replacing colours in finished stylesheets.** Two tokens with the same value are ambiguous there. Give each token its own value.
- **`apply_ui_theme()` saves** to the registry, shared with the real app. For experiments set `tokens.THEME_MODE` instead, as the preview does.
- **Status colours carry meaning** (green, amber, orange, red) and stay the same in every theme.
- **A test pins the orb:** `test_hud_restores_original_orbital_renderer` in `tests/test_cursor_assistant_ui.py`. A new centrepiece has to update it on purpose.
- **Low-resource mode has to look good too.** With it on, the falling digits are hidden and the picture stands still unless JARVIS speaks, thinks or is touched. So a design must work as a still image.
- **Painting is on the processor**, up to 30 times a second. Avoid blur and large numbers of shapes.

## Preview

Renders four states, sample controls and the palette to `design/out/`, without opening JARVIS or touching the real profile:

```powershell
.\.venv\Scripts\python.exe design\preview_look.py --low
.\.venv\Scripts\python.exe design\preview_look.py --accent "#ff8a3d" --name amber --low
.\.venv\Scripts\python.exe design\preview_look.py --variant reactor_core --low
```

A variant is a file in `design/variants/` with `tokens(C)`, `paint(hud, p, cx, cy, r, W, H)` or both; `reactor_core.py` is an example. The preview does not show the real panels or layout, so the final design still needs a look in the app.

The whole window, with sample readings and a sample conversation, and the painting time of the centrepiece:

```powershell
.\.venv\Scripts\python.exe design\preview_window.py --state listening
.\.venv\Scripts\python.exe design\preview_look.py --time
```

`design/graphite/` holds the specification of the Graphite look, which is being built in phases. Its pictures are the target, not the present state.

## Check after a change

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python.exe -m pytest -q tests/test_theme_manager.py tests/test_monochrome_theme.py tests/test_cursor_assistant_ui.py tests/test_settings_components.py
.\.venv\Scripts\python.exe -m tools.i18n_coverage --strict
```

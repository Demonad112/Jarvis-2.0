# How JARVIS looks

One style: the drop of glass and the windows around it. The rules are on this page; every window follows them, and tests measure it. The second half is about the previous (Qt) window, which keeps its own look.

See it: [every window on one sheet](../docs/plans/run/pictures/look-sheet.jpg), and [what changed, before and now](../docs/plans/run/pictures/look-changes.jpg).

# The rules

**In one sentence:** a calm surface, one accent colour, few sizes, and nothing that moves without a reason.

| | Rule | Why |
|---|---|---|
| **Text sizes** | 12 signs and sources, 13 explanations, 14 the drop and its cards, 15 windows to read or work in, 18 heading of a part, 22 heading of a window. Nothing smaller than 12. | Six sizes show what matters first; a seventh only adds noise. |
| **Room** | 4 between lines that belong together, 8 between buttons, 12 between parts, 16 to the edge. | What belongs together stands together. |
| **Corners** | The window: the person's choice (round, soft, square). Inside: 12 a box, 8 a button or field, 6 in something round. | The inner corner is always tighter than the outer one. |
| **Colours** | Surface, ink, a softer ink, one accent. Amber is a warning, red a danger, and only that. Text has a contrast of 4.5 : 1 or more, on every surface. | A colour that always means the same is understood without reading. |
| **Buttons** | One main button, in the accent colour, first. A single button is not coloured. What cannot be undone is red on pale red. They go into a second line, never out of the window. | One look tells what happens next. |
| **Words** | Sentence case, no capitals. In English, Russian and Uzbek. A long text goes on in the next line. Only what the person wrote may be shortened with "…", on a button or in a list. | Capitals are slower to read, and Russian and Uzbek need more room than English. |
| **Motion** | Only the drop moves by itself; other things move when they come, go or are touched. No glow, no blinking. | Movement takes the eye away from the work. |
| **Low-resource mode** | Solid windows, nothing moves, a sign on the drop tells the state. A board is drawn once a second. | It is for a small computer. It must look finished as a still picture. |

The numbers are points at 100 %; the size in the settings multiplies them.

## Where they are kept

| What | Place |
|---|---|
| Sizes, corners, room, colours | `desktop/crates/app/src/look.rs`: `text`, `round`, `space`, `Colors` |
| Buttons, cards | `desktop/crates/app/src/style.rs`, and `actions()` in `assistant.rs` |
| The window for videos and boards | `gui/stage_look.py`; a test compares its colours with `look.rs` |
| Boards: computer, weather, battery, disk | `plugins/_live_panels_core.py`. They are drawn on 1600 by 1000 and made smaller, so 12, 14, 18 and 22 are 19, 22, 28 and 34 there (`SIZES`). |

The globe, the building guide and the Holo Desk draw everything themselves and stay as they are. The network and electricity boards wear the colours, but not yet the words and sizes.

## Tests, and how to draw the sheet again

- `cargo test tests::look` (in `desktop`): every letter of 46 windows in three languages, dark at 100 % and light at 150 %: none cut off, contrast 4.5 or more; every accent colour also in high contrast; only the sizes above. It reads what is really drawn and needs no graphics driver.
- `pytest tests/test_board_look.py`: the same for the four boards, in every theme and both sizes, and that they stand still in low-resource mode.
- The sheet: the commands are at the top of `design/look_sheet.py`.

# The previous window (Qt)

Read this before changing the look of the window that `jarvis` opens from source.

## Two windows, two looks

| | Qt window (this part) | New window (Rust) |
|---|---|---|
| Opens with | `jarvis` from this checkout | the 2.0.2 installer |
| Look | Graphite: a sphere of light between two dark panels | small drop of glass, floating windows: the rules above |
| Changed by | Python in `gui/` | its Settings, or Rust in `desktop/crates/app/src/` (`look.rs`, `style.rs`, `glass.rs`, `orb.rs`) |
| Needs | Python only | Rust and a long build |

The new window offers theme, accent, size, glass or solid, density, corners and tint without code (`LOOK_CHOICES` in `memory/config_manager.py`). Those choices do nothing in the Qt window.

## What can be changed without code

Settings → Appearance: dark or light, any accent colour, window opacity (60–100%). A custom accent also tints every surface; only the default cyan keeps the original near-black blue.

`hud_style` picks the centrepiece: `graphite` (the sphere, default), `helix`, `orbital` or `core`. It is Style in Settings → Appearance.

## Where the look lives

| Part | Place |
|---|---|
| Colours | `gui/themes/tokens.py`: `_DARK_SURFACES`, `_LIGHT_SURFACES`, `_DARK_ACCENT_BASE`, `_LIGHT_ACCENT_BASE`; status colours in class `C` |
| Spacing, corners, motion, focus | `Space`, `Radius`, `Motion`, `Focus` in the same file |
| Fonts | `gui/themes/typography.py` (Inter, JetBrains Mono, with system fallbacks); the files are in `assets/fonts/` and `load_fonts()` registers them |
| Buttons, fields, lists, tabs, scrollbars, menus | `gui/themes/styles.py` |
| Live theme switching | `gui/themes/manager.py` |
| Centrepiece | `HudCanvas` in `gui/app/main_window.py` (state, clocks, older styles), `gui/components/sphere.py` (painting) |
| Ground and grid | `gui/components/ground.py` |
| Gauges, load history, system details | `gui/panels/system_monitor/widgets.py`, filled by `MainWindow._update_metrics` |
| Dialogs, settings pages, small windows | `gui/components/controls.py`: `controls_qss()` is one sheet for all their controls, `set_kind()` says what a button is, `card_qss()` is the surface |
| Main layout | `MainWindow._build_header`, `_build_left_panel`, `_build_right_panel`, `_build_control_row`, `_build_input_row`, `_build_footer`; `_update_adaptive_chrome` fits them to the width |
| Panels, their tabs, header buttons, tags, the computer-control pill, frame of the message field, chips | `gui/components/panel.py` |
| Conversation | `MainWindow._refresh_chat` (HTML) and `_ChatBrowser`, which draws the marks (`mark:copy.svg?TEXT_DIM`) |
| Mini window | `MiniOrb`, `_MiniOrbPaint` |
| Icons | `assets/icons/*.svg`, tinted in code |

### The centrepiece

`HudCanvas.paintEvent` hands everything to `Centrepiece.paint`. It draws, in order: the still layer (ground, grid, arcs, name, state chip, hint), which is one prepared picture; the sphere, or an older style in its place; the sound bars.

- `_shown_state()` picks the shape, the word and the hint. Asleep, starting and idle are `resting`: only LISTENING may look as if he listens.
- `HudCanvas` paints all of itself, so the ground behind it is not redrawn. Both take their place in the window from `place_in_window`, so there is one grid.

- `_core_colours()` picks the colours of the older styles.
- `_step()` moves the animation; `_amp_disp` (0–1) is the smoothed sound level, `_core_phase` and `_orb_rot` are the clocks.
- A replacement must set `_orb_hit_center` and `_orb_hit_radius`, or the pointer and double-click-to-mute stop working.

## Traps

- **Tokens do not reach everything.** `main_window.py` has over 60 literal colours and about 380 `setStyleSheet` calls. Corner radii are written as numbers (3 to 14 px), so changing `Radius` alone changes little.
- **Themes are switched by replacing colours in finished stylesheets.** Two tokens with the same value are ambiguous there. Give each token its own value.
- **`apply_ui_theme()` saves** to the registry, shared with the real app. For experiments set `tokens.THEME_MODE` instead, as the preview does.
- **A style sheet without a selector on a panel takes the background from every tooltip inside it.** Name the widget in the rule.
- **`_apply_design_system()` styles the finished window** and wins over what a `_build_…` method set.
- **Status colours carry meaning** (green, amber, orange, red) and stay the same in every theme.
- **A test pins the orb:** `test_hud_restores_original_orbital_renderer` in `tests/test_cursor_assistant_ui.py`. A new centrepiece has to update it on purpose.
- **Low-resource mode has to look good too.** With it on, the picture stands still unless JARVIS speaks, thinks or is touched. So a design must work as a still image.
- **Painting is on the processor**, up to 30 times a second. Avoid blur and large numbers of shapes.

## Preview

Renders four states, sample controls and the palette to `design/out/`, without opening JARVIS or touching the real profile:

```powershell
.\.venv\Scripts\python.exe design\preview_look.py --low
.\.venv\Scripts\python.exe design\preview_look.py --accent "#ff8a3d" --name amber --low
.\.venv\Scripts\python.exe design\preview_look.py --style helix --low
.\.venv\Scripts\python.exe design\preview_look.py --variant reactor_core --low
```

A variant is a file in `design/variants/` with `tokens(C)`, `paint(hud, p, cx, cy, r, W, H)` or both; `reactor_core.py` is an example. The preview does not show the real panels or layout, so the final design still needs a look in the app.

The whole window, with sample readings and a sample conversation, and the painting time of the centrepiece:

```powershell
.\.venv\Scripts\python.exe design\preview_window.py --state listening
.\.venv\Scripts\python.exe design\preview_window.py --left 330
.\.venv\Scripts\python.exe design\preview_look.py --time
.\.venv\Scripts\python.exe design\preview_window.py --time
```

The menus, questions, settings pages and small windows, all or by name (`--list`):

```powershell
.\.venv\Scripts\python.exe design\preview_screens.py confirm settings-general
```

`design/graphite/` holds the specification of the Graphite look, which is being built in phases. Its pictures are the target, not the present state.

## Check after a change

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python.exe -m pytest -q tests/test_theme_manager.py tests/test_monochrome_theme.py tests/test_cursor_assistant_ui.py tests/test_settings_components.py
.\.venv\Scripts\python.exe -m tools.i18n_coverage --strict
```

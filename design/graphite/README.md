JARVIS is an instrument, not a chat page. In the middle a shell of glass holds a core of light: he listens, thinks and speaks there. Around it, graphite panels show readings and the conversation. Build with quiet graphite surfaces, thin outlines, ice for structure and one gold for life. Everything that glows or moves says something.

## The look in five rules

1. **Graphite first.** The ground is `bg` with a still `grid`. Surfaces run from `panel-hi` at the top to `panel`; inside them `panel2`, raised on them `panel3`. Dark is the first theme, light the second.
2. **Gold means live, ice means structure.** `warm` is the core, LISTENING, his sound, and a load that rises. `pri` is the shell, data at rest, links and the one primary button. Titles, tabs and icons are neutral: grey at rest, white when selected.
3. **One light.** The core is the only lamp in the room. Its light falls on the edges of the panels that face it, gold on the readings and ice on the conversation, and nowhere else. No drop shadows, no blur behind panels.
4. **Outlines and one soft step.** Every surface has a 1px `border`, a short line of `edge` light on top, and a gradient so slight that it reads as one colour.
5. **States have fixed colours and shapes,** and are always written out.

## Colour

| Job | Token |
|---|---|
| Window ground and its lines | `bg`, `grid` |
| Header, panels, cards | `panel-hi` to `panel`, top to bottom |
| Inside a panel, then raised on it | `panel2`, `panel3` |
| Footer, command palette | `dark` |
| Outline: resting, fields, stronger, hovered | `border`, `border-a`, `border-b`, `border-h` |
| Selected | fill `panel3`, outline `border-b`, words `white` |
| Pressed, checked, a fact | fill `pri-gho`, words `accent-text` or `text-med` |
| Words: figures and typed text, body, titles, metadata | `white`, `text`, `text-med`, `text-dim` |
| Keyboard focus | 2px ring in `focus` |

Set coloured words in the `-text` tokens: `accent-text`, `warm-text`, `green-text`, `acc2-text`, `acc-text`, `red-text`, `muted-c-text`. The plain colours are for marks, lines and fills. On a `pri` fill write in `on-pri`; on `red` or `green-d` in `on-status`.

### States

| State | Colour | Also shown by |
|---|---|---|
| Listening | `warm` | Gold core, three orbits with a satellite each; LISTENING |
| Thinking | `pri` | Ice core, three runners on a ring, faster turn; THINKING |
| Speaking | `white` | White shell, a larger core, a ring of ticks that follows the voice; SPEAKING |
| Microphone off | `muted-c` | No core, faint shell, dashed ring, a bar across; MICROPHONE MUTED |
| Connected, on | `green` | A dot and the word |
| Offline, warning | `acc2` | A dot and the word |
| A question, attention | `acc` | The outline of the question |
| Error, danger, stop | `red` | The word ERROR, or what failed |

The first four belong to the sphere, the last four to the system. Never use gold for a warning. These stay the same when the person picks another accent: an accent changes `pri` alone.

A load is `pri` when low and `warm` when it rises; above 65% it turns `acc`, above 85% `red`.

## Type

**Inter** (`ui`) does everything a person reads: names, states, figures, conversation, settings. Figures have equal width, so a reading does not jump. **JetBrains Mono** (`mono`) is only for the console, the terminal and code. Both are free; the app falls back to Segoe UI and Consolas.

- Capitals for tabs, `panel-title`, `state`, the header line and the line under a gauge: LOAD HISTORY, CHAT. Never for a sentence.
- The name under the sphere is `wordmark`, 44px and tracked wide. In the header it is `header-name`: JARVIS, with the version under it.
- The conversation is 15px `answer`; everything around it is smaller: 12px `secondary`, 11px `data`, and 10px `micro` is the least. Make things quieter with `text-med` and `text-dim`, not with smaller type.

## Space, corners, layout

- Gaps come from `space-xs` to `space-xxl` (4, 8, 12, 16, 24, 32). Side panels have `panel-pad` 18px inside, cards 16px.
- Corners follow size: 6px for chips and menu rows, 8px for fields and the selected tab, 10px for buttons and the tray of the tabs, 14px for the header, panels, cards and questions, a full pill for states and tags.
- The window: `frame-pad` 28px round everything, a floating header of 54px, `frame-gap` 20px, then the left panel (readings, 330px), the sphere and the right panel (conversation, 330px), and a footer of 34px across the whole width.
- The sphere stands on the ground without a card. It always keeps its place; panels can be hidden.
- One accent button in view, no card inside a card.

## Motion

| Name | Time | For |
|---|---|---|
| fast | 120 ms | Hover and press |
| base | 180 ms | A panel or menu opens |
| slow | 260 ms | A view changes |
| gauge | 520 ms | A reading moves to its new value |

All ease out (`OutCubic`). The shell turns slowly at rest and faster while thinking or speaking; core, ticks and sound bars follow the real sound level. The grid, the graduated arcs and the light on the panels never move. In low-resource mode, or when the system asks for reduced motion, the sphere stands still, so every state must work as a still picture.

## Real readings only

This look is full of small technical text, and all of it is true. Version, provider, microphone, latency, threads and uptime come from the app. A reading that does not exist is `N/A` with NO READING under it, or it is left out. Never invent a line to fill a place.

## Voice

- JARVIS is called by name and speaks plainly: “Send a message to start a conversation with JARVIS.” “JARVIS asks before it uses the mouse and keyboard.”
- Say what is missing and what to do: “No folder is open. Open a folder to browse and edit its files in JARVIS.”
- Buttons say what happens: Open Folder..., Set goal, Stop everything. Questions name the exact thing: “Delete 3 files from Downloads?”
- Keys go in square brackets: [F4] Mute. Facts are joined with a middle dot: PDF · 1.2 MB.
- No exclamation marks, no emoji in new text. Every text also exists in Russian and Uzbek, so leave a third more room.

## Logo and icons

- **Logo:** the sphere, a bar of light and the wide JARVIS lettering with “AI DESKTOP ASSISTANT” (`jarvis-logo.png`). It is the artwork from before this look, in a brighter cyan (`logo-cyan`). Its glow is part of the picture and ends in a rough edge, so place it only on black or `bg`, never on `panel3`, a photo or light. Use it for splash screens, installers and covers, not inside the window. Do not redraw the lettering in a font.
- **App icon:** the sphere in a rounded frame (`jarvis-app-icon.png`), for the desktop and stores.
- **Icons:** one line set, 24px, round 1.7 to 2px stroke, one colour, no fills but the panel switches and `send-solid`. 15 to 17px in tabs and controls, in `text-med`. Every icon button has a name that is read out.

## Not covered

- JARVIS has a second window, the glass drop of the installer (`desktop/`), with its own neutral look. It is not part of this system.
- The other centrepieces (helix, orbital, reactor), and larger tools (provider setup, terminal, editor) are not built as components.
- Components are written for the web. They show how the Qt window should look and measure, but do not share code with it. The pictures in Screens show the app before this look.


---

## Consuming this system (generated — do not edit)

Every path named below is under `project/` in this design system: read `project/api/tokens.md`, not `api/tokens.md`.

`components/bundle.js` defines `window.Jarvis` (35 components); `components/bundle.css` is its stylesheet; `tokens.css` is every token as a CSS variable plus `@font-face` for the fonts. `components/bundle.css` reads its variables from `tokens.css`. The bundle needs react 18 (not packed in this system: bring your own copy) (`window.React`), react-dom 18 (not packed in this system: bring your own copy) (`window.ReactDOM`), loaded before it. Build any UI by mounting these components; never hand-build a control or draw an icon the system provides.

- **Standalone page:** inline `tokens.css` and `components/bundle.css` in a `<style>`, then the library files and `components/bundle.js` as classic scripts (a file containing `</style`, `</script` or `<!--` breaks an inline element: write the sequence `<\/style`, `<\/script` or `\x3C!--` in your copy, or load that file by URL).
- **Design canvas:** bring `tokens.css`, `components/bundle.css`, `components/bundle.js` and `components/index.d.ts` (for the editor’s props panel) onto the canvas in full, as the canvas type’s design-system components reference says (a server-side copy first where it offers one); in each artboard that uses this system, right after the `support.js` line, load `tokens.css` first, then the stylesheet, then the script; skip the library files (the artboard supplies React); mount with `<x-import component-from-global-scope="Jarvis.<Comp>" …>`.
- **Slides deck, or any surface that cannot run the bundle:** tokens only — the values are on `api/tokens.md`; the deck takes `tokens.json` by file path for its colour pickers.

**Read, per thing:** a component’s props, parts and examples: `api/components/<Comp>.md`; token values: `api/tokens.md`; stored assets and their paths: `api/assets/<Group>.md`. After this README, fetch the cards and fonts you need in ONE message as parallel calls — none depends on another.

**Two rules.** Before you use a thing — a component, a token group, an icon, an asset — read its card from the index below; a value you did not read from a card is a guess. `tokens.json`, `manifest.json`, `components/index.d.ts` and `design-system.json` are sources for tools: hand them over. `components/<Comp>/README.md` and `assets/<Group>/README.md` are the long-form second read a card links to; `SKILL.md` and `artifact-type/` beside them are authoring guidance, not needed to consume the system.

## Index (generated — do not edit)

**Tokens**

- `api/tokens.md` — Every token: text, fill, border, palette, type, spacing, radius. (12.4k)

**Icons and assets**

- `api/assets/Logos.md` — 3 files, by asset id. (1.1k)
- `api/assets/Screens.md` — 9 files, by asset id. (1.7k)
- `api/assets/Icons.md` — 55 files, by asset id. (5.3k)

**Components** (`api/components/<Comp>.md`, 35)

- **Content**: `Icon` — The app's own line icons, drawn on 24px with a 1.7 to 2px round stroke · `Card` — A surface for one subject outside the side panels: panel, border, radius-lg, 16px padding, 12px between parts · `Badge` — A state in one or two words beside a name · `SectionHeader` — Title and one line of explanation over a group, with room for one control on the right · `EmptyState` — What a panel shows when it has nothing: what is missing, and the way to change it · `Spinner` — Something in this panel is loading and its length is not known · `Toast` — A short message at the upper right that goes by itself: after 4 seconds, 5 for a warning, 6 for an error · `SettingsSection` — A titled group of settings
- **Centrepiece**: `Sphere` — The wireframe sphere, alone · `StatusChip` — The state of JARVIS in one word, in capitals, with a glowing dot in the same colour · `SoundBars` — 36 bars that show the real sound level: the microphone while listening, the voice while speaking · `Hud` — The centrepiece: falling digits, the sphere, the name, the state chip and the sound bars on one panel card with radius-canvas · `MiniOrb` — JARVIS as a small bar that floats above other programs when the window is out of the way
- **Controls**: `Button` — The standard button, 34px high, for actions in cards, dialogs and settings · `CompactButton` — The small button of side panels and toolbars, with 5px corners. selected fills it with pri-gho and outlines it in pri · `IconButton` — A button that is only a picture: panel switches in the header, and the row under the composer · `Input` — One line of text on panel2 with 5px corners · `Select` — One choice from a list that is too long to show · `Tabs` — Switches what a panel shows · `Menu` — A list of actions or choices that opens from a button, on panel with a border-b outline
- **Conversation**: `Composer` — Where the person types to JARVIS: one line, an add button and a send button, in a radius-lg frame · `ChatTurn` — One request and its answer · `ActivityList` — What happened, newest first · `ConsoleLog` — The raw log for debugging, in monospace · `ConfirmBanner` — The question before an action that cannot be taken back · `CommandPalette` — Every action by keyboard, opened with Ctrl+K · `FileDrop` — A place to drop a file, with a dashed outline
- **Frame**: `Header` — The top bar: the name on the left, panel switches and the clock on the right, on dark, 52px high · `Footer` — The bottom bar with the keys that always work, 30px high, on bg · `Panel` — A side panel: panel ground, border outline, radius-md, 9px padding · `ConnectionTag` — Says whether a session with the model is open: Online in green-text, Offline in acc2-text · `Workspace` — The whole window, put together from the components
- **Data**: `Gauge` — A round meter, 84px, for one share of a whole · `TrendChart` — Load over the last minute, two lines on one scale from 0 to 100 · `DetailRows` — Names and values in monospace, for facts that are read off

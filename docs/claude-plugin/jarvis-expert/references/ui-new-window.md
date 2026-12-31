# The new window (Rust)

Crates: `desktop/crates/app` (the window) and `desktop/crates/protocol` (messages, starting the core). Toolkit: GPUI Kit, named only in the app's Cargo file. No model logic and no permission decisions here: it shows state and sends what a person pressed.

## What it feels like

Voice first, quiet, never hidden (`docs/modernization/PRODUCT.md`). JARVIS is a small **drop of glass** floating over other programs, without taking the focus. Everything else is a separate small window that comes out of the drop and goes back into it. There is no big main window.

Judge a change by this: works without opening settings; one control per capability; ask only when the answer matters and say exactly what will happen; the window never waits for the AI; the person's hands come first.

## The drop

| State | Look (`desktop/crates/app/src/orb.rs`) |
|---|---|
| Listening | Eyes open, surface ripples with the voice |
| Thinking | Whirls, eyes a little narrowed |
| Speaking | Swings with its own voice, slight smile |
| Asleep, locked | Eyes closed, still |
| Microphone off | Almost grey, eyes half open |
| No core | Grey, dim, eyes closed |

The eyes follow the pointer and blink. Shape and a word carry the state, never colour alone. Drawn on the processor at 30 pictures a second and only while it moves (thinking and speaking always move): a test asserts that nothing is drawn at rest.

**Low-resource mode** (`look.low`, the same switch as in Qt): solid windows, nothing moves or is scheduled, and a small sign on the drop shows the state by shape. Every state must work as a still picture.

- Folded (a 72 px ball): one click = microphone off/on, or wake; two clicks = open. The click waits 260 ms for a second one.
- Open: a 440 px card with orb, status word, one input line and the buttons: trust shield (only while something is trusted), paper clip, microphone, stop (octagon), more, fold. "More" shows Chats and tasks, Plugins, Settings, Arrange, Hide.
- `Esc`: refuses a question → interrupts → clears the answer → folds.
- A quiet card appears where the drop is, takes no focus and does not unfold it. The call-up key opens the input line ready to type.
- The answer grows as it is written (`answer.writing`); the finished line replaces it.
- Folds by itself, if switched on, after 30 s, or 120 s with text shown.
- Drop a file on it, up to 20.

## Its windows

| Window | File | Content |
|---|---|---|
| Panels and texts | `desk.rs`, `sheet.rs`, `prose.rs` | Live meters, curves, rows; Markdown. Six texts at most, then the oldest unpinned closes |
| Lesson | `lesson.rs`, `drawing.rs` | Picture with source, marked parts, steps, quiz; left/right keys |
| Book | `book.rs` | Chats, tasks, open items, reminders, activity, "How I am doing"; one search |
| Settings | `settings.rs`, `shelves.rs` | Draws the list from the core; knows no setting by name |
| First start | `first.rs`, `intro.rs` | Greeting, model, terms, language, rights |
| Tour | `tour.rs` | Eight pages with examples that can be pressed |
| Copied text | `copied.rs` | Buttons at the pointer |
| Tray | `tray.rs` | State by shape and colour, menu |

(all in `desktop/crates/app/src/`)

Boards, video, pictures, camera and quiz are drawn by the **core** with Qt in `gui/stage.py`, dressed to match by `gui/stage_look.py`. A test compares its colours with the Rust ones.

Windows place themselves (`arrange.rs`, `places.rs`): first free place from the upper right; a window the person moved stays. The assistant and the tour are always on top; others have a pin. Known places are Windows only.

## Visual language

**The rules are the first half of `design/LOOK.md`; read it before changing a window.** The values are in `desktop/crates/app/src/look.rs` (`Colors`, `ACCENTS`, `text`, `round`, `space`) and `style.rs`: neutral surfaces, one accent that means JARVIS, six text sizes. A test refuses any other size.

The person chooses theme, accent, glass or solid, density (60, 72, 85%), tint, corners (round, soft, square), scale (90 to 150%), folding, sounds. That record is `look`: stored by the core, copied by the window so it opens right before the core answers.

Rules that are kept:
- Every length goes through `dp(...)`. Raw `px` breaks the size setting.
- Text needs 4.5:1; a test computes it for every theme and accent. No free colour choice for that reason.
- Red only for destructive actions and failures; a warning colour never stands without words.
- Respect reduced motion (`platform::wants_stillness`): then it changes at once.
- Glass needs Windows 11 22H2 or later (`platform::has_glass`; the code also allows macOS, where no build is shipped); opaque elsewhere.
- Every text in `words.rs` in English, Russian and Uzbek. Every control has an accessible name.
- Motion: a window grows from the drop in 0.5 s, returns in 0.4 s; it must end shown even if the animation cannot run.
- Sounds (`sound.rs`) are computed, one glass melody. They are heard only at the first start: later the microphone would hear them.
- Nothing is loaded from the network by a shown text; a link shows its address.

Graphite (`design/graphite/`) is the look of the previous window, not of this one.

## Questions

Title, all arguments, a red line when it may not be undoable, **Don't allow** and **Allow**; separately "Allow until I lock or quit" with what that covers. Allow does nothing for the first 700 ms. A question or a failure brings a hidden window back.

## Data-driven screens

- **Settings**: `jarvis_core/settings.py` builds pages → groups → settings of nine kinds (toggle, choice, text, long, secret, action, folder, squares, swatches). The window answers with id and value; the core looks the id up again and the setting's own `write` checks the value. A plugin's settings therefore appear without Rust work. Secrets leave the core only as stored or not.
- **Pages**: General, Assistant, AI Providers, Voice & Audio, Security & Permissions, Schedules, Memory, Plugins (shelves: Apps, Skills, Plugins, Add), About. Ids: `scan.py settings`.
- **Lists**: `jarvis_core/records.py`, same idea: a button is looked up again when pressed.
- **By voice**: `jarvis_core/own.py::OWN` is the closed list of settings JARVIS may change himself. Nothing about permissions, keys, whom he talks to, whether he can hear, or deletion may join it.

## Life cycle

`link.rs` starts and restarts the core (three attempts when it fails at once; also when it falls silent). `update.rs` updates the program, not the core, so a broken core can still be repaired. `once.rs` brings the running window forward. `home.rs` moves old data out of the program folder. Closing hides to the tray; Quit ends both.

## Tests

`cargo test` drives the real views without a screen; see the bottom of `assistant.rs` (`Bench`). `desktop/crates/app/src/assistant/tests/look.rs` opens every window in three languages and measures cut-off text, contrast and sizes. `design/look_sheet.py` draws them all on one sheet. `tests/test_rust_client.py` runs the Rust client against the real core.

# JARVIS command line

JARVIS exposes one cross-platform command named `jarvis`. The desktop application and CLI share the same runtime. In an installed JARVIS, `jarvis` without arguments opens the new window and `jarvis classic` the previous one; from source both open the previous one, and the new window is [started with Cargo](development.md#the-new-window). Commands are dispatched before the GUI and AI runtime are loaded.

## Installation and PATH

The first source installation runs `setup.py`, which creates a per-user command launcher and registers its directory in the current user's PATH. No administrator rights are required.

- **Windows:** `%LOCALAPPDATA%\\Programs\\JARVIS\\bin\\jarvis.cmd` and the current user's Environment Path.
- **macOS / Linux:** `~/.local/bin/jarvis` and a managed PATH block in the detected shell startup files (Bash, Zsh or Fish).

A packaged Windows build creates the same launcher on first launch. The launcher points to the installed application executable, so it does not depend on the current working directory or a separately installed Python interpreter. Existing users can repair or register the launcher at any time with `jarvis cli install`; before a launcher exists, use `python main.py cli install` from the repository (or the matching Python executable inside `.venv`).

Open a **new terminal** after the first installation so the updated PATH is loaded. The installer does not replace an unrelated existing `jarvis` command; it reports a conflict rather than overwriting it.

## General commands

```sh
# Open the desktop application.
jarvis

# Open the compact window with the Development preset, for this folder.
jarvis dev

# Open the previous window.
jarvis classic

# List commands and show the installed version.
jarvis --help
jarvis --version

# Repair or reinstall the per-user command launcher.
jarvis cli install

# Check dependencies, microphone access, CLI registration and platform limits.
jarvis doctor
jarvis doctor --json
```

`doctor` reports the local environment. It does not grant operating-system permissions or install missing system packages.

## Development preset

`jarvis dev` opens the compact window, or brings forward the one that runs, and switches on the Development preset. From source that window has to be built once: `cargo build --release --manifest-path desktop/Cargo.toml -p jarvis-desktop`.

- **The preset:** Low-resource mode, no folding away while an answer is on the screen, no interface sounds, no remarks of JARVIS's own, and typed requests answered in text only. Model, key, chats, reminders and approvals stay as they are.
- **The folder** of the terminal picks one of "Your projects" in the settings. If it belongs to none, the window asks: choose a project, or work without one. The model is told the project and the folder as context. No tool may read or change more because of it.
- **Leaving:** **Leave Development** in the window puts every setting back as it was, also after a crash or a restart. What you changed yourself meanwhile stays as you chose it. Until then the preset stays on, also at the next ordinary start of the compact window; opening the previous window ends it.
- **Microphone:** the window says what becomes of the sound, and offers push to talk. While the keys are not held, or the microphone is switched off in JARVIS, nothing is sent, but Windows still shows the microphone as in use, because the input stays open.

In the Development view:

- **Start card:** where you stopped in this project, and the next thing that is late or due, from your open items, today's reminders and the calendar as it was read last. It needs no network and asks no model.
- **Start focus · 25 min** starts the focus timer, **Cancel focus** ends it. It is the same timer as "start a 50 minute focus session" by voice. After a restart it goes on to the same end; a session whose end passed while JARVIS was closed or the computer slept is not counted.
- **Shortcut:** put a program or a folder into Settings, General, "Open beside a focus session", and the card gets a button for it. It asks for approval like any other action.
- **Demo board** opens a window with the orb, the microphone, and one real action: setting the volume, with what Windows reports afterwards. Closing it ends everything that moves.

An older launcher did not say where it was called. The installed JARVIS renews it at every start; from source, the first `jarvis dev` renews it and asks you to type the command once more.

## Double-clap listener lifecycle

```sh
# Start listening in the background. It survives terminal closure.
jarvis clap start

# Show status (human-readable or JSON).
jarvis clap status
jarvis clap status --json

# Stop, restart, or keep the listener attached to this terminal.
jarvis clap stop
jarvis clap restart
jarvis clap start --foreground

# Ctrl+C stops a foreground listener.
```

For troubleshooting, foreground mode prints detector decisions and microphone errors directly in the terminal. The persistent log is stored in the active JARVIS profile under `logs/clap_listener.log`; desktop startup and console output are mirrored to `logs/jarvis.log` with timestamps and severity levels. In a source checkout with `.env` set to `DEBUG=true`, this is `<repository>/logs/jarvis.log`. A valid boolean `DEBUG` process variable (`true` or `false`) takes precedence over `.env`; an invalid value such as `release` is ignored in favor of the `.env` setting. Packaged builds keep logs in the active user profile.

A deliberate double clap should be two sharp claps roughly 0.12–1.0 seconds apart, with quiet before, between and after them. If a device does not support 16 kHz input natively, JARVIS captures at its native input rate and resamples locally for detection.

## Sign-in startup

Autostart is opt-in and independent from the listener's current running state.

```sh
jarvis clap autostart status
jarvis clap autostart enable
jarvis clap autostart disable
```

Autostart uses the native per-user mechanism: Windows Run registry entry, macOS LaunchAgent, or Linux XDG desktop autostart entry.

## Listener configuration

```sh
jarvis clap config show
jarvis clap config set --claps 2 --sensitivity normal
jarvis clap config set --claps 2 --sensitivity high
jarvis clap config set --claps 1 --sensitivity high --no-greet
jarvis clap config set --notify-heard
jarvis clap config set --level 0.42
jarvis clap config set --reset-level
jarvis clap config reset
```

`--claps` accepts `1` or `2`. Sensitivity is `low`, `normal`, or `high`. `--level` accepts a learned microphone threshold from 0 to 1; `--reset-level` removes it.

## Help and version

```sh
jarvis --help
jarvis cli --help
jarvis doctor --help
jarvis clap --help
jarvis clap config --help
jarvis --version
```

## Platform notes

The CLI, listener lifecycle, profile storage and integration registry are designed to run on Windows, macOS and Linux. Individual desktop-control integrations remain subject to native platform APIs and permissions:

- **macOS:** grant Accessibility for input control and Screen Recording for capture in System Settings → Privacy & Security.
- **Linux X11:** install the native utilities required by the feature being used (for example, `xdotool`, `wmctrl`, `xdg-utils`, `pactl` or `brightnessctl`).
- **Linux Wayland:** the compositor intentionally restricts global input synthesis, screen capture and cross-window control. JARVIS reports these capabilities as restricted rather than claiming the operation succeeded.

Connected apps and MCP servers also depend on their own transport, authentication scopes and provider availability. A platform-specific dependency or permission does not disable unrelated integrations.

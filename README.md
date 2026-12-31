<h1 align="center">J.A.R.V.I.S</h1>

<p align="center">
  <strong>My desktop assistant: talk to the computer, and it does the work.</strong>
</p>

<p align="center">
  <a href="https://github.com/Demonad112/Jarvis-2.0/releases/latest"><img src="https://img.shields.io/github/v/release/Demonad112/Jarvis-2.0?display_name=tag&sort=semver&label=Download" alt="Latest release"></a>
  <a href="https://github.com/Demonad112/Jarvis-2.0/actions/workflows/release.yml?query=branch%3Amain"><img src="https://github.com/Demonad112/Jarvis-2.0/actions/workflows/release.yml/badge.svg?branch=main" alt="Tests and release"></a>
  <img src="https://img.shields.io/badge/Windows-64--bit-0078D4" alt="Windows 64-bit">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-green.svg" alt="MIT License"></a>
</p>

<p align="center">
  <img src="docs/images/window.png" alt="The JARVIS window while listening: system gauges, a glowing wireframe sphere and the chat" width="100%">
</p>

<p align="center"><sub>The Graphite look, shown with sample data.</sub></p>

## What I use it for

| | For example |
|---|---|
| **Running the PC** | “Open the calculator.” · “Turn the sound down a little.” · “What is on my screen?” |
| **Live panels** | “Show how the computer is doing.” · “Show the weather.” · “What takes up space on the disk?” |
| **Explaining** | “Explain with drawings how a car engine works.” |
| **Reminders and background work** | “Remind me in 10 minutes to take a break.” · “Tell me the weather every morning at 9.” |
| **Messages and files** | “Write to Anna on Telegram: I will be there at six.” |

More in the [user guide](docs/user-guide.md), plus 39 optional [plugins](docs/plugins.md).

## Safety

- **Computer control:** *Off*, *Ask first* or *Allow everything* (ends by itself after an hour at most).
- **Risky actions need a button press:** deleting, sending, running code, shutting down.
- **Stop everything:** `Ctrl+Alt+F9`, the octagon button, or say it.
- **Local data:** settings, chats and memory stay on the computer. With a cloud model, what you say and show goes to that service. [Details](docs/user-guide.md#security-and-privacy)

## Install

1. Download `JARVIS-stable-Setup.exe` from the [latest release](https://github.com/Demonad112/Jarvis-2.0/releases/latest).
2. Run it. It is unsigned, so if SmartScreen appears: **More info → Run anyway**.
3. Pick a model. I use **Google Gemini** ([get a key](https://aistudio.google.com/apikey)). Other cloud models and local ones (Ollama, LM Studio) also work.

The installer opens the compact window, a small drop of glass. The HUD above runs from source.

## Run from source

Needs Python 3.12–3.14.

```powershell
git clone https://github.com/Demonad112/Jarvis-2.0.git
cd Jarvis-2.0
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe setup.py
.\.venv\Scripts\python.exe main.py
```

I test on Windows only. The macOS and Linux code is still here, but untested.

## Android

A standalone phone assistant with its own Gemini key; it works with the PC off. It is not in the releases: the APK comes from the [Android APK workflow](https://github.com/Demonad112/Jarvis-2.0/actions/workflows/android.yml), or build it yourself. See [its page](android/README.md).

## Docs

[User guide](docs/user-guide.md) · [Gemini](docs/gemini.md) · [Local models](docs/local-llm.md) · [Plugins](docs/plugins.md) · [Connected apps](docs/connected_apps.md) · [CLI](docs/CLI.md) · [Architecture](docs/ARCHITECTURE.md) · [Development](docs/development.md) · [Android](android/README.md) · [Claude Code plugin](docs/claude-plugin/jarvis-expert/README.md)

## Licence

[MIT License](LICENSE).

# The Android app

`android/`: a **standalone** phone assistant in Kotlin and Compose. It shares no code, protocol, settings, chats or memory with the Windows program, and works with the PC off. The rules about `UiPort`, the tool gateway and `core.gemini` do not reach it; it has its own versions of them, below. Live facts (version, models, tools and which of them ask): `scan.py android`.

## Parts

All in `android/app/src/main/java/com/demonad112/jarvis/`.

| File | Holds |
|---|---|
| `JarvisModel.kt` | One turn from question to answer, approvals, preferences, key check |
| `Gemini.kt` | The only client: chat, grounded web search, speech. `MODELS` is a closed list, 45 s limit, no redirects, key only in the header |
| `PhoneTools.kt` | Declarations, strict parsing into a typed `Action`, `requiresApproval` for each |
| `Tier1Services.kt` | Weather (Open-Meteo), countdowns, device report, flashlight, volume, do not disturb, brightness, opening apps, media keys |
| `Reminders.kt` | AlarmManager and the receiver; schedules again after a reboot |
| `DeviceStore.kt` | Room database `jarvis.db` (chats, lines, reminders, list items, countdowns) and `KeyVault` |
| `VoiceSession.kt`, `VoiceCatalog.kt` | Android speech recognition; playback by Gemini speech or the phone's own voice; 30 voices and 5 presets |
| `HudScreen.kt`, `HudArt.kt`, `DetailScreens.kt`, `MainActivity.kt` | The orb-first HUD, its sphere and three backgrounds, chat, system, settings |

## One turn

Text or recognised speech → `streamGenerateContent` with the tools (`Turns.draft` holds the text as it is written) → at most three calls → each runs or waits for the approval card → results back to the model without tools → one answer, stored, read aloud if switched on. This is request and answer, not Gemini Live: no background listening, no wake word.

## Safety, the phone's own

- `PhoneTools.parse` refuses unknown names, extra keys and values out of range. Never loosen it to accept what a model happens to send.
- Reading runs at once; whatever changes the phone, opens an app or stores something asks, for 90 seconds. Grouped tools decide per operation.
- Messages, mail and calls are **drafts**: Android's own app opens and the person sends.
- The key is encrypted with Android Keystore. Backup and cleartext traffic are off in the manifest.

## Changing it

- **New tool**: `Action` with `requiresApproval`, declaration and parser in `PhoneTools.kt`; the work in `Tier1Services.kt`; reading in `executeReadOnly`, the rest in `approve` (both `JarvisModel.kt`); then `PhoneToolsTest.kt`. An app it opens may need a `<queries>` entry in the manifest.
- **New table or column**: raise the version in `DeviceStore.kt` and add a `Migration`. Without one an update crashes for people who have data.
- **Voices and presets** exist twice: `VoiceCatalog.kt` and `memory/config_manager.py` (`AVAILABLE_VOICES`, `VOICE_PRESETS`). Change both.
- **Texts on the HUD** are read by `android/smoke.sh`: renaming "Connect Gemini", "Chat" or "System" breaks the emulator run.

## Build and release

JDK 17, SDK Platform 36, Build Tools 36.0.0; from `android/`:

```
./gradlew :app:lintDebug :app:testDebugUnitTest :app:assembleDebug
```

`.github/workflows/android.yml` does the same on pull requests that touch `android/`, then installs the APK in an emulator and takes pictures. The APK is the artifact `jarvis-android-debug` of that run.

- **It is not in the GitHub releases**, which hold only the Windows installer, and the app does not update itself.
- It is a debug build. An update installs over the old one only with the same signing key, and CI may sign each run with another.
- **A merge that touches only `android/` still publishes a Windows release**, because `.github/workflows/release.yml` ignores only documents. Check with `scan.py impact`.
- Unit tests and an emulator without a key do not prove speech, exact alarms, do not disturb or a real conversation. `android/README.md` has the list to try on a phone.

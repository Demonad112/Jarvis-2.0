# JARVIS Android

JARVIS Android is a standalone phone assistant. It uses your Gemini API key for chat and Android APIs for speech, reminders, battery status and supported phone actions. The Windows app is independent.

## Install and connect

1. Download the `jarvis-android-debug` artifact from the Android APK workflow and extract `app-debug.apk`, or build the APK below.
2. Install the APK on Android 12 or newer. If prompted, allow installs from the app you used to open the file. With Android debugging enabled, you can also use `adb install -r app-debug.apk`.
3. Open JARVIS, tap **Connect Gemini** on the HUD, and paste a key from [Google AI Studio](https://aistudio.google.com/apikey). Leave the suggested Flash-Lite model selected and tap **Test and save** to return to the HUD.
4. Tap **Start voice** on the HUD to send the recognized question; the HUD shows it with the reply. For editable dictation, open **Chat**, tap the microphone, review the text and tap Send. Use **Read aloud** on a reply or turn on automatic playback under **System → Settings**.

The app stores the key using Android Keystore and sends it to Google only in the HTTPS API header. Gemini receives recent turns from the open chat and the tool details needed to answer your request. Chat history and reminders live on your phone. API access and cost depend on your Gemini project. Check [Gemini API terms](https://ai.google.dev/gemini-api/terms) before sending sensitive information.

## Phone actions

| Runs at once | Asks first |
|---|---|
| Battery and device status, network check, web search, weather | Reminders, alarms, timers and notification alerts |
| Reading lists and countdowns | Changing lists and countdowns |
| | Flashlight, volume, do not disturb, brightness |
| | Opening apps, Maps and Settings; media search and keys |
| | Drafts for SMS, WhatsApp, email, a call or the share sheet |
| | Starting a call and replying to a message, always |

- These work without internet and without a Gemini key, in English and as one whole sentence: flashlight on or off, volume and brightness up, down or to a number, battery level, a timer in minutes or seconds, "remind me to … in … minutes", the time, and "what's on my Wi-Fi" or "how is my connection". Actions ask first as usual.
- Without a key, **Local actions** on the HUD offers four of these and shows the answer in Chat.
- When Gemini can't be reached, JARVIS also accepts everyday wording for these, such as "can you turn on the flashlight", "lights on", "turn it up", "set a five minute timer for pasta" or "how much charge is left". It does nothing when a sentence holds two commands or a "don't", and then says what it heard with two phrases that work. In airplane mode it doesn't wait for the network.
- One request can take a few steps, such as "Find Mum's number and text her I'm late": at most 3 rounds and 5 actions. If you decline a question or it expires, the remaining actions are skipped. Later rounds can only look up contacts, calendar, notifications, weather and battery, open a draft, start a call, send a reply, or set a reminder. Once JARVIS has read text from outside (web, notifications, notes, documents, calendar, contacts, device names or Home Assistant), every further action in that request asks first.
- A question expires after 90 seconds. Drafts open in the other app and you send them yourself.
- Weather comes from Open-Meteo, which receives the place you name. Web search uses Google Search through your Gemini key.
- Say "tell me if John messages" or "let me know if WhatsApp mentions the meeting" to be alerted when such a notification arrives. Say "list my alerts", "stop alerts for John" or "clear my alerts" to manage them. This needs notification listener access under **System → Settings**. Matching happens on the phone. With JARVIS open and quiet it says a short line in a voice on the phone; otherwise you get a notification. Neither holds the message's text.
- Open **System → Reminders → Notification access** before testing delivery. Exact timing is optional and uses Android's special **Alarms & reminders** access. Approximate delivery can be delayed by the OS.
- On-device speech recognition and offline playback depend on the device's language packs and installed services. System speech recognition is opt-in and may use the installed provider's network service. The mic is used in the foreground. The HUD waveform uses microphone levels when the recognition service supplies them. The orb follows Android’s animation setting.
- **Stop** cancels capture, the current model request or pending approval, and playback. An action you approved does not start any more once you tap Stop. One that had already started runs to its end, and JARVIS shows what came of it and keeps it in the chat. A reminder already scheduled can be cancelled on the Reminders screen.

## Replies while they are written

Typed or spoken, a request is on the screen at once, and Gemini's reply grows in one place while it is written, on the HUD and in Chat. The state says what is going on: **Thinking**, **Writing**, **Approval needed**, **Running an action** or **Interrupted**.

- A finished reply is saved in the chat once and then has **Read aloud**. It is spoken by itself only with **Read replies aloud** on, or when you ask for a briefing or a network check by voice.
- A reply that breaks off, because you tapped **Stop** or the connection was lost, stays on the screen marked as interrupted until your next request. It is not saved, not spoken, and Gemini does not see it later.
- An action runs only when Gemini's whole message has arrived. If Gemini fails after an action, JARVIS answers with what the action gave back and does not listen again by itself.
- A reply that reaches the length limit is saved and says at its end that it was cut off.

## Network check

Ask "what's on my Wi-Fi" or "how is my connection", or open **System → Network**. JARVIS says the kind of connection, the Wi-Fi signal, how fast the router and the internet answer, and which other devices it found. Asked by voice, it answers by voice. The list with addresses is under **System → Network**.

- It looks only at the phone's own Wi-Fi or wired network, at most the 256 addresses around the phone, for a few seconds. The internet time is measured to Google's Gemini server.
- A device that is asleep or ignores pings is missing. Names come from the router and the devices, and many give none. A VPN or a guest Wi-Fi can hide devices.

## Briefing

Say or type "brief me" or "give me my briefing". In under a minute JARVIS tells what is left of today: calendar events, the weather, reminders and countdowns due today, and how many notifications came in from which apps. Asked by voice, it answers by voice. It works without a Gemini key, only reads, and never runs by itself.

- It names at most three of each and counts the rest. Of notifications it says only the number and the app, never the sender or the text.
- The weather is for the last place you asked about, so ask "what's the weather in Calgary" once. It is the only part that needs internet; without it, the briefing says so and gives the rest.
- Calendar and notifications need the access you can allow under **System → Settings**; without it that part is left out. Notifications are counted from when Android last started JARVIS, without the ones you cleared.

## Calls and replies

Both need **Notification access** for JARVIS (System → Settings → Open Notification Listener access).

- **Incoming call:** while JARVIS is on screen, it says who is calling, asks "Answer or decline?" and listens once. Say it or tap it; without a choice nothing happens. It works for the phone app and for apps such as WhatsApp that show answer and decline buttons. If the phone app's notification has no such buttons, JARVIS needs **Answer calls** under Phone access.
- **Starting a call:** "Call Mum" shows the name and number and asks first. With **Make calls** under Phone access the call starts when you approve; otherwise the dialer opens. WhatsApp lets no other app start a call, so JARVIS opens the chat and you tap the call button.
- **Replying:** "Reply to Mum that I'm on my way" works while her message is still in the notifications and its app offers a reply field there. JARVIS shows the conversation, the app and the text, and sends when you approve. For a new message it opens a draft.
- No approval setting covers calls and replies.

## Offline voice

Under **System → Settings**, pick a voice preset, tap **Download** next to **Offline Piper** (about 75 MB, once per voice) and choose the engine **Offline Neural**. It then speaks without internet and starts with the first sentence while the rest is still being made.

A reply that the phone made by itself, such as the battery level, a timer or a briefing, is always spoken by a voice on the phone, whichever engine is chosen: the downloaded Piper voice, else an installed Android voice. The engine **System Offline** turns that order around. Its text is never sent to Gemini or ElevenLabs to be spoken, also not by **Read aloud** later. Without any voice on the phone it stays on the screen as text.

The voices are Piper models converted for [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) from Hugging Face, and the shared pronunciation data comes from the sherpa-onnx releases on GitHub.

## Hey JARVIS

Turn on **Hey JARVIS** under **System → Settings**. While the app is open on the HUD, saying "Hey JARVIS" then does the same as **Start voice**: wait for the short vibration, then speak. It pauses while JARVIS listens, thinks or speaks, on other screens, and when the app is not in front. The phrase is found on the phone by a small sherpa-onnx model inside the app; that sound is never saved or sent. It uses more battery, so it is off by default. `app/src/main/assets/kws/keywords.txt` holds the phrase and its threshold (`#0.15`): a higher value means fewer false alarms and more misses.

## Keep listening after a reply

Turn on **Keep listening after a reply** under **System → Settings**. After JARVIS answers a request that you spoke on the HUD, it listens again as soon as it has finished speaking (or when the answer arrives, with **Read aloud** off). The HUD then says "Listening again". It ends by itself when nobody starts speaking for about 6 seconds, on **Stop**, or when the whole sentence is a closing phrase such as "that's all", "stop listening" or "thank you", which is not sent to Gemini.

It does not listen again after an error, while an approval or a call question is open, on other screens, or when the app is not in front. Leaving the app cancels it, also when the answer arrives while you are away. After 10 follow-ups in a row it waits for you to start again. It is off by default: anything said near the phone in those seconds counts as your next request.

## Look to talk

Turn on **Look to talk** at the top of the HUD, or under **System → Settings**, and allow the camera. While the HUD is open and the screen is on, look away from the phone and then at it for about a second: that does the same as **Start voice**. JARVIS has to see you look away first, so it does not listen again while you read an answer. The switch on the HUD turns green and says "Camera on" while the camera runs. The camera stops while JARVIS listens, thinks or speaks, while a call rings, on other screens, and when the app is not in front.

It checks where a head points, not the eyes and not whose face it is. This happens on the phone with [ML Kit face detection](https://developers.google.com/ml-kit/vision/face-detection), whose model is part of the app; no picture is saved or sent. ML Kit does collect [usage data for Google](https://developers.google.com/ml-kit/android-data-disclosure), such as the phone model, speed and errors, not pictures. This app leaves out the part that uploads it (`TransportBackendDiscovery` in `AndroidManifest.xml`), but some may still go through Google Play services. It uses more battery, so it is off by default.

## Build

Open this directory in Android Studio with Android SDK Platform 36 and Build Tools 36.0.0 installed. Use JDK 17 or a compatible newer JDK.

Before the first build, fetch the speech library for the offline voices and the "Hey JARVIS" model (70 MB, checked against their checksums). Run it again after an update of the script; it skips what is already there. In Git Bash on Windows, run the same command:

```sh
bash scripts/fetch_sherpa_onnx.sh
```

Then build:

```sh
./gradlew :app:lintDebug :app:testDebugUnitTest :app:assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
apksigner verify --verbose --print-certs app/build/outputs/apk/debug/app-debug.apk
```

With a device or emulator connected, `./gradlew :app:assembleDebug :app:assembleDebugAndroidTest && bash voice_check.sh` downloads a voice, speaks with it, checks that "Hey Jarvis" is recognised and saves a WAV in `app/build/reports/emulator/`. It also checks that the face finder works, that a camera delivers pictures to it, that an update keeps the saved chats, and that commands and Stop work in airplane mode; that last test is skipped if a Gemini key is saved.

On Windows, run `.\gradlew.bat`. Use the SDK Build Tools directory's `apksigner` if it is outside PATH. Debug signing keys can differ by machine or CI run. Installing an update over an existing APK requires the same signing key. For ongoing sideload updates, generate a personal release signing key and keep it outside the repo.

## Phone validation

With the PC off, use a personal test key to send two messages. Try both typing and dictation. Ask for the phone's battery status. Enable notifications and exact alarms, then ask JARVIS to remind you in two minutes. Confirm the time and lock the phone. Check the notification, reopen the app, and verify the saved chat. Repeat with mic permission denied and exact alarms disabled to confirm the fallback flows.

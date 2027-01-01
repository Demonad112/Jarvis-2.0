# Android: a smarter phone assistant

Design only, written 2026-12-31. Nothing here is built.

## 1. Several steps in one request

**Now.** `JarvisModel.send()` asks the model once with tools, runs up to three calls, and asks again with tools off. "Find Mum's number and text her" stops after the lookup.

**Change.** A loop: ask with tools, run the calls, add the results, ask again.

- At most 4 rounds and 6 actions in a turn. The last round has tools off, so there is always a reply.
- Every action goes through the same `perform()`, so approvals work as they do now. A declined or expired question ends the loop.
- Stop ends the loop at any point.
- If a later request to Gemini fails, show the outcomes of what already ran.

**Untrusted content (needed before the loop ships).** Today only web search turns off auto-approval. With a loop, text written by others can lead to a further action, so one flag for the whole turn is set by: web search, notifications, vault notes, attached documents, calendar events (invitations come from others), contacts and Home Assistant states. Once set:

- no action is approved automatically for the rest of the turn;
- the approval card says which source was read.

The flag covers one turn. Replies saved in the chat can carry such text into the next turn; auto-approval stays off by default for that reason.

**Tests.** The loop with a fake provider: two chained calls, the round limit, a declined question, a failure after an action, and no auto-approval after a notification read.

## 2. Ways in from outside the app

| Step | What it does | Size |
|---|---|---|
| Share to JARVIS | Text, link or image from another app lands in the Chat draft or attachment. Never sent by itself. Counts as untrusted. | Small |
| Quick Settings tile | Opens JARVIS and starts listening, after unlock. | Small |
| Digital assistant app | Long-press of the power button opens JARVIS listening. | Medium |

- These entry points only open the app and start the microphone. They take no action, prompt or setting from the caller.
- The tile needs a `TileService`. On Android 14 and later it must start the activity with a `PendingIntent`.
- For the assistant role, try an activity for `android.intent.action.ASSIST` first. Whether the phone then offers JARVIS, or needs a full `VoiceInteractionService`, has to be checked on the device.

## Order

1. Untrusted flag for all outside content, then the loop.
2. Share to JARVIS.
3. Tile.
4. Assistant role.

Each is its own pull request. A merge under `android/` also publishes a Windows release (see `CLAUDE.md`).

## Not in this design

- A wake word, long-term memory and a morning briefing.
- The Windows bridge (PR 50), which is not on `main`.
- Offline Piper. The app downloads only the `.onnx` and `.json` files, and sherpa-onnx needs its own converted models with `tokens.txt` and `espeak-ng-data`. Adding the library alone would not make it speak.

# Models and voice

## Two engines, one shape

| | Gemini Live (default) | Pipeline |
|---|---|---|
| Code | `core/live_session.py` | `providers/engine_pipeline.py::PipelineEngine` |
| What | One socket: sound in, sound out, transcripts, tool calls | Speech recognition → chat model → voice, chosen one by one |
| Reply time in the code's own notes | about 0.3 to 0.6 s | about 1.5 to 4 s; each tool call costs another request |
| Strength | Speed, natural voice | Any model, offline, no Google quota |

**The pipeline speaks Gemini Live's dialect, never the reverse** (`providers/base.py`). It emits the same events, so avatar, echo guard, push to talk, confirmations and tools need no change. Keep it that way: adapt the new thing to the old.

`core/engine_choice.py::EngineChoice` decides before each connection. `caps is None` means Gemini Live; otherwise a dict says what the engine can do (`vision`, `tools`), and tools it cannot serve are withheld. An explicit **Offline** choice never falls back to the cloud: it raises instead. **Auto** checks which side is reachable.

Trap in the pipeline: `send_tool_response` is called from inside the loop that reads `receive()`. Anything that waits for generation there deadlocks. Every send records, starts a task and returns.

## Models

- Conversation: `core/gemini.py::LIVE_MODELS`, a short list because Live models are not interchangeable. `gemini-live-1` stands first there but is **tried last** unless "Use Gemini Live 1 (experimental)" is on (`core/gemini.py::_live_models_ordered`). It takes a thinking *level* where older ones take a budget, and has no proactive-audio field.
- One-shot calls: `core/gemini.py` `text`, `as_json`, `call` with tiers `FAST`, `SMART`, `SEARCH`, `VISION_FAST`. Each tier is a ladder; the first rung of FAST and SMART is a throwaway Live session, because a free key's text quota runs out first; with "My Gemini key is a paid one" it comes last. At most three side sessions at once.
- **Never build an own client in a plugin or action.** The wrapper adds a timeout, the ladder, cooldowns and the person's chosen provider.
- Model names change often. Read them from the code, and check Google's list before changing them.

Other services all go through one file, `providers/llm_openai.py`. Differences are learned from refusals by `providers/dialects.py` and remembered while JARVIS runs; do not add per-model exception lists.

The choices offered at the first start, with their steps, are in `jarvis_core/model_guides.py`: Gemini, ChatGPT, Claude, Grok, DeepSeek, Groq, OpenRouter, Mistral, a custom address, Ollama, LM Studio, another local program.

Tools for small models: `providers/schema.py` converts the declarations and applies a budget. `tier: "core"` and a short `brief` in a tool decide what survives. Gemini gets everything unchanged.

## Hearing and speaking

| Part | Code |
|---|---|
| Recognition | `providers/stt_whisper.py`: faster-whisper here, or a transcription service |
| Voices | `providers/tts_piper.py` (local, neural), `providers/tts_system.py`, `providers/tts_elevenlabs.py`; Gemini's 30 voices are `memory/config_manager.py::AVAILABLE_VOICES`; `VOICE_PRESETS` there pairs five with a Piper voice. Both exist again in the Android app |
| Devices | `core/audio_devices.py`; `core/mic_check.py` notices a mute outside JARVIS |
| Only speech is sent | `core/speech_gate.py`: a local detector drops silence and keyboard noise. On by default; on any failure everything passes. First suspect when first words get lost |
| Music from this PC | `core/system/audio_loopback.py` records what the speakers play, `core/echo.py` drops microphone sound that matches it. On by default on Windows. `core/system/audio_ducking.py` lowers other programs while listening, off by default |
| Only my voice | `core/voice_id.py`: checks the first 0.7 s against a stored voiceprint, inside the speech gate. Off by default; `jarvis voice enroll`, `test`, `clear`. The model is downloaded at enrolment |
| Wake word | `core/wake_word.py`, "Hey Jarvis", on this computer; imported only when on |
| Push to talk | `core/hotkey.py` |
| Double clap | `core/clap.py`, `cli/commands/clap_listener.py` |
| Not hearing itself | Nothing is streamed while JARVIS speaks, so he cannot be interrupted by voice (`core/barge_in.py` is built and tested, but nothing uses it). For a moment after, the microphone is open and `core/echo.py` drops only his own echo |
| Heard or only read | `core/answer.py`: typed gets a silent answer, spoken a voice; setting "Read answers aloud". Live models still answer in audio, it is just not played. Lessons and reminders are always heard |
| Mouth shapes | `core/viseme.py` with the sound actually playing |

JARVIS sleeps after 120 s without speech only in wake-word mode (`main.py::WAKE_SLEEP_TIMEOUT`).

## Staying connected

`LiveSession._recover` maps each failure to one answer: resume with the saved handle, start fresh, next model on quota, drop tuning options then proactive audio when the server refuses them, wait for a key, or back off on network loss. Each chat has its own resumption handle. Text typed while connecting is queued for its chat. The 30 s answer clock stands while a tool call is unanswered.

Optional knobs (turn silence, sensitivity, media resolution, thinking) are kept in `_tuning_config` so a preview API that rejects one cannot stop JARVIS from starting.

## Character

`core/promt.txt` `[VOICE]`: a calm, exact, dryly polite butler who objects once and then does it. ADR-031: own words, never film lines. The four personalities shade this voice; they do not replace it. Every task: one short sentence, then the tool call in the same turn, then one short result. The reply language is that of the latest message, nothing else.

## First start

`jarvis_core/setup.py`: offer → check (a real request) → finish. The model kept must be the one checked last. The key goes one way only, is never logged or sent back.

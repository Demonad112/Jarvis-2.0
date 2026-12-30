# JARVIS as a personal assistant: the plan

Written 2026-12-29 against `main` at `fe8bed9`. Evidence is from reading the code. Nothing was run on your laptop, so what is not measured says so.

**Approved 2026-12-29, with these changes** (they win over the text below)

- All nine decisions in section 9 follow the recommendation. Mail reading (4.2) and knowing the project (3.5) are built switched off.
- One pull request per batch into `claude/awesome-mendel-pkt2mw`; the user merges. One final pull request brings everything to `main`, so there is one release. See `run/PLAN.md`.
- 6.4 is left out until the day meter shows that it is needed.
- PR #12 is merged.
- 1.5: `gemini-live-1` is confirmed by Google as the replacement. Two names changed since: `gemini-2.5-flash` now leads to `gemini-3.5-flash-lite`, and `gemini-3.5-flash` to `gemini-3.6-flash`. `gemini-2.5-flash-lite` stays for keys that used it before. Google's documents moved to aistudio.google.com/docs.
- No key, account or laptop is used while building. What needs one is listed for the live test.

## 1. Verdict

1. **It stops listening while it works.** A running tool blocks everything JARVIS hears from the model, and a message typed meanwhile can make it reconnect and lose the result.
2. **It is built for talking, and you type.** Answers appear only when complete, are always spoken aloud, and no key brings up the input line.
3. **It speaks at the wrong time.** After 15 minutes without *speech* it makes small talk, even while you are typing to it. It has no quiet way to tell you something.
4. **It does not know your day.** The morning brief is world news. Nothing keeps what you promised, and every start opens an empty chat.
5. **Nobody can say how well it runs.** Speed, spending and success are not recorded, and an open microphone alone would cost about $53 a month on a paid key.

## 2. Already there or in progress, so left out

**In progress**

| What | State |
|---|---|
| PR #12: choice of CI jobs, `HANDOFF.md`, a test repair | Open. **Merge it first:** the release run on `main` (52563700993) has 2 failing tests in `tests/test_stop.py`, and this PR repairs them |
| Release v2.0.0 | Published today, installer about 590 MB, built *before* PR #11 |
| Other branches | All merged; none holds anything `main` lacks |

**Built, and not proposed again:** approval gate, session trust, Stop everything, undo · Rust window, tray, updates, setup, settings, chats/tasks/reminders lists · lessons, Holo Desk, 3D models · quick actions on copied text · background tasks and deep research · routines and quiet hours · away detection with held messages · screen agent, handing work to other assistants · Gmail, Calendar, GitHub, Telegram, MCP apps · skills, including plan of the day, daily digest and inbox triage · secret filter, action history · short tool list (off).

**Ruled out earlier, and respected:** phone features · own server or cloud agent (ADR-043) · fast live screen control (ADR-020) · microservices (ADR-001) · a new memory store without a measured need (ADR-013) · new features for the Qt window · the `telegram_remote` question.

**Documents that differ from the code:** `HANDOFF.md` is not on `main`, only in PR #12. The user guide describes the Rust window, but `jarvis` from source opens Qt. Low-resource mode exists only in Qt.

## 3. The gaps, ranked by value to you

| # | Gap | Evidence |
|---|---|---|
| G1 | **A tool freezes the conversation** | The loop that receives from the model waits for each tool (`main.py:3040-3050`), and tools have no overall time limit (`core/tool_gateway.py:261`). A message typed meanwhile starts a 30 s clock (`core/live_session.py:34`, `:237`) that nothing can stop, so JARVIS reconnects (`:251-272`) and the result is lost. From reading; not reproduced |
| G2 | **Typing is second-class** | The window gets only "one finished line" (`core/ipc/messages.py:337`), sent at the end of the turn (`main.py:2946-2975`). Every answer is audio (`main.py:1945`); no setting turns the voice off. The only global key is Stop |
| G3 | **It interrupts at the wrong time** | Silence is measured by speech only (`main.py:2900`); typing sets another field (`main.py:1319`). Remarks rotate through wellbeing and "something interesting" (`actions/proactive.py:80-92`), cannot be switched off, and ignore quiet hours (`core/monitors.py:190`). Finished tasks are announced without checking whether JARVIS is speaking (`main.py:3716`) |
| G4 | **It does not know your day** | The start-up brief fetches "top world news today" (`main.py:3330`). The scheduled brief is one vague sentence (`core/routines/host.py:94`). The prompt tells the model to change the brief with `builtin`, `news` and `extra` (`core/promt.txt:170`), which `actions/routines.py` does not accept |
| G5 | **Promises are not kept track of** | A reminder is one notification; once due it leaves the list (`jarvis_core/records.py:330`). No done, snooze or overdue, and no list of open promises |
| G6 | **It forgets where you were** | Every start opens a new chat (`jarvis_core/console.py:42`), also after a crash. From the last conversation only a 280-character summary carries over, used once, in the news brief (`memory/memory_manager.py:575`, `:585`). The prompt promises `[RECENT CONVERSATIONS]` (`core/promt.txt:189`), which nothing produces. The project is one folder picked by hand (`main.py:1868`) |
| G7 | **Mail is shallow** | Checking mail gives the model only sender and subject (`plugins/gmail_control.py:284`). It reads one message at a time (`:303`) and cannot reply inside a thread (`:144`). Background work may not read mail or calendar at all (`core/tasks/security.py:15`) |
| G8 | **A frozen core goes unnoticed** | The window sees only a core that *ends* (`desktop/crates/app/src/link.rs`). There is no sign of life, and after 3 quick failures it waits for you to press something (`:80`, `:131`) |
| G9 | **Costs and models are out of date** | No code reads the token counts Google sends. The microphone streams all day unless it is muted, asleep or on push to talk. The current voice model cannot run tools in parallel [1]. The "smart" list leads with the voice model to save *free* quota (`core/gemini.py:168`), then names two models that Google now redirects [2] |
| G10 | **Heavy on a small laptop** | The Rust window has no low-resource mode. At rest it still checks the pointer every 150 ms (`assistant.rs:75`) and the clipboard every 250 ms (`copied.rs:25`). All plugins are imported before the first connection (`main.py:920`): 2.1 s on the original author's fast PC |
| G11 | **Long work depends on the model's memory** | "Chain a multi-step request yourself" is only a sentence in the prompt. Background tasks do keep their state, but may only search, read and write notes. Undo keeps 10 steps (`core/undo.py:48`), so tidying 40 files one by one cannot be taken back |
| G12 | **You cannot talk over it** | The microphone is ignored while JARVIS speaks (`main.py:2629`). The code for it exists but was never tried on real hardware |
| G13 | **The look is split** | Glass in Rust, a dark HUD in Qt, plugin boards with their own style and English-only texts (ADR-037) |
| G14 | **What you say lands in the log** | Whole sentences of both sides are printed (`main.py:2926`, `:2968`) and kept in `jarvis.log` |

### A working day with JARVIS today

| Time | What happens | What a real assistant would do |
|---|---|---|
| 08:30 start | Greets you, reads a world headline aloud, opens an empty chat | Shows today's meetings, what is still open, and where you stopped |
| 09:15 focus | After 15 minutes without speech it may ask how you are, aloud | Stays silent; keeps a card for the next break |
| 10:40 interruption | You switch to a client. It neither notices nor remembers what you left | Notes where you were and offers it when you return |
| 13:00 long task | "Compare these shops": the conversation hangs until it is done | Says it is working, keeps talking, and puts the result on a card |
| 15:20 failure | A tool stalls. You type again, it reconnects, the result is gone | Says what failed, what still works, and offers to retry |
| 18:00 evening | Nothing | Shows what was done, what is open and what moves to tomorrow |

## 4. What it should be like to use

**Morning, on a card, silent**
> **Today** · 10:00 Call with Ana · 14:30 Review\
> **Open** · Send the quote to Mark (due today) · Tax form (2 days late)\
> **You stopped at** the invoice template, yesterday 17:50\
> [Start with the quote] [Move something] [Close]

**Focused work.** JARVIS says nothing. A small dot on the drop shows that two cards are waiting.

**Interruption**
> You: *(call-up key, typed)* client called, need the March figures\
> JARVIS: Opening the March folder. I noted that you were in the invoice template.\
> *(later)* You: back\
> JARVIS: You were on line 14 of the invoice template. Open it?

**Long task**
> You: tidy my Downloads folder\
> JARVIS: 62 files into 5 folders, nothing deleted. *(list)* [Do it] [Change]\
> JARVIS: Done and checked: 62 moved, 0 left over. One press puts everything back.

**Failure**
> JARVIS: The calendar did not answer, twice. Your mail summary is ready without it. I will try the calendar again in 5 minutes.

**Evening**
> **Done** · Quote sent · 4 replies drafted · **Still open** · Tax form\
> [Move to tomorrow] [Remind me at 9] [Drop it]

## 5. The plan

Sizes: **S** up to a day, **M** a few days, **L** a week or more. Rules for every item: the approval gate, Stop everything and the asking rules stay; texts in English, Russian and Uzbek; every new switch goes into settings; one PR each. A code merge publishes a release, so merge related PRs close together.

**Before phase 1:** merge PR #12 and see a green release on `main`.

### Phase 1: Steady and quick

**1.1 Tools no longer freeze the conversation** · M · G1
- **You notice:** you can type, ask or stop while it works. No surprise reconnects.
- **Approach:** run tool calls beside the receive loop, in order. Mouse and keyboard tools share one lane, so two never act at once. The 30 s clock pauses while a tool runs. After 8 s the model is told "still running", and the result is delivered when ready, as approved calls already do (`_tell_approved_result`).
- **Files:** `main.py`, `core/live_session.py`, `tests/test_live_session.py`, `tests/test_tool_gateway.py`
- **Risk:** medium; results could arrive in the wrong turn. Each keeps its call id. **Needs:** nothing
- **Tests:** a 40 s fake tool with a message typed in between; Stop during a tool; two tools in one turn; locking during a tool
- **Undo:** revert
- **Done when:** in the 40 s test there are 0 reconnects, the message is answered first, the result arrives exactly once, and Stop ends the turn within 1 s

**1.2 Typed messages get typed answers** · M · G2
- **You notice:** words appear as they are written. A typed question gets a silent answer; a spoken one gets a voice.
- **Approach:** send partial text as a new event (raise the protocol's minor version), drawn by the Rust window. Do not play the sound of an answer to a typed message. Setting "Read answers aloud": when I speak (default), always, never. The voice model can only speak [1], so a silent answer still costs voice output; see 6.4.
- **Files:** `main.py`, `core/ipc/messages.py` and generated files, `jarvis_core/remote.py`, `jarvis_core/settings.py`, `memory/config_manager.py`, `desktop/crates/app/src/talk.rs`, `assistant.rs`, `words.rs`
- **Risk:** low to medium; lessons use the end of the voice as their clock, so they stay spoken. **Needs:** nothing
- **Tests:** order and end of partial text; typed is silent; lesson still speaks; `core.ipc.rust --check`; `cargo test`
- **Undo:** set "always"; older windows ignore the new event
- **Done when:** the first words show before the answer is complete in 10 of 10 typed tries, with no sound, and the saved chat holds each answer once

**1.3 The right moment to speak** · S · G3
- **You notice:** no small talk, no remarks while you type, nothing aloud in quiet hours.
- **Approach:** typing counts as activity. One function decides for remarks, headlines, computer warnings and finished tasks: not while anyone is speaking, and not in quiet hours. Setting "Remarks of its own", off by default.
- **Files:** `main.py`, `core/monitors.py`, `actions/proactive.py`, `jarvis_core/settings.py`, `tests/test_monitors.py`
- **Risk:** low; an important message could be held back. Failures and deadlines stay urgent. **Needs:** nothing
- **Tests:** typed 1 minute ago means silence; quiet hours; a task that finishes during speech waits; urgent still gets through
- **Undo:** switch remarks on; revert
- **Done when:** all four tests pass, and one working day has 0 spoken messages that were neither asked for nor urgent

**1.4 Day meter** · M · G9
- **You notice:** a page "How I am doing": reply time, spending this month, failures, time saved.
- **Approach:** one local file with numbers only, never content: time to first word and first sound, tool name, duration and outcome, tokens reported by Google, reconnects, processor and memory every 5 minutes. Warn at 50, 80 and 100% of your limit; at 100% background model calls pause and conversation goes on. Time saved is accepted hand-overs times minutes that you set, and is labelled an estimate.
- **Files:** new `core/day_meter.py`, `main.py`, `core/gemini.py`, `core/tasks/brain.py`, `jarvis_core/records.py`, `jarvis_core/settings.py`
- **Risk:** low. Prices change, so they sit in one table with a date. **Needs:** nothing
- **Tests:** no text can enter the file; sums; the warnings; a missing token count is "unknown", never 0
- **Undo:** setting off
- **Done when:** after 5 working days every row in section 6 marked "meter" has a figure, and its spending is within 10% of Google's page

**1.5 Current models** · S · G9 · the change ADR-018 left open
- **You notice:** quicker replies and better answers to hard questions.
- **Approach:** move the conversation from `gemini-3.1-flash-live-preview` to `gemini-live-1`, as ADR-018 proposes: 1.48 s against 1.85 s to a tool call, stable, same price, and tools may run in parallel [1][2]. Keep the old model as fallback. In the lists, drop redirected names and add a current stronger model for hard work. With a paid key, ordinary text models go before the voice model.
- **Files:** `core/gemini.py`, `core/live_session.py`, `tests/test_model_requests.py`, `tests/test_live_session.py`
- **Risk:** medium; the new model always decides by itself whether it was spoken to. **Needs:** 1.1, because this model expects tools to run in parallel
- **Tests:** fallback when refused; existing session tests; `tools/benchmarks/live_latency.py` once, with your agreement
- **Undo:** one line, back to the old model
- **Done when:** the median to a tool call is 1.5 s or less, and `tools/tool_choice_check` is no worse than today's 24 of 30

**1.6 Only speech leaves the microphone** · M · G9
- **You notice:** nothing, except the bill. Silence and keyboard noise stay on the computer.
- **Approach:** a small local speech detector before sending, with half a second kept from before the first word, and a proper end-of-sound signal. `faster-whisper`, already installed, should bring a suitable detector; confirm that first.
- **Files:** `main.py` (`_listen_audio`), new `core/speech_gate.py`, `jarvis_core/settings.py`
- **Risk:** medium; it could cut off first words. **Needs:** 1.4, to see the effect
- **Tests:** recorded speech in three languages, typing noise, silence, quiet speech
- **Undo:** setting off
- **Done when:** in 60 test sentences no first word is lost, and an hour of silence with typing sends less than 1 minute of sound

**1.7 A frozen core is noticed and restarted** · M · G8
- **You notice:** instead of a dead window, "I was stuck and started again", with your chat still there.
- **Approach:** the core's main loop sends a sign of life every 5 s. After 20 s without one the window says so, and after 40 s restarts the core and reopens the same chat. After three quick failures it keeps trying every 5 minutes. A tool that was running is reported as "unknown", never repeated.
- **Files:** `core/ipc/messages.py` and generated files, `jarvis_core/remote.py`, `jarvis_core/console.py`, `desktop/crates/app/src/link.rs`, `talk.rs`
- **Risk:** medium; waking from sleep looks like a freeze, so the clock starts anew then. **Needs:** nothing
- **Tests:** a core blocked on purpose; sleep and wake; a slow start; the chat reopened
- **Undo:** revert; older cores without the signal are not judged
- **Done when:** a core blocked on purpose answers again within 60 s in the same chat, in 10 of 10 tries, and 0 restarts happen in a normal day

**1.8 Small untruths** · S · G4, G6, G14
- **You notice:** "in 20 minutes" is right, and "change my morning brief" works.
- **Approach:** the time is told only when a connection opens (`main.py:1639`), so attach it to each typed message and let `reminder` take minutes. Make `routines` accept what the prompt promises, and drop the promise nothing keeps. Log lengths instead of sentences.
- **Files:** `main.py`, `actions/reminder.py`, `actions/routines.py`, `core/promt.txt`
- **Risk:** low. **Needs:** nothing
- **Tests:** a reminder "in 20 minutes" 50 minutes after connecting; the brief changed by words; no spoken text in the log
- **Undo:** revert
- **Done when:** the three tests pass, and a new test finds no argument in the prompt that its tool does not have

### Phase 2: Light and good-looking

**2.1 Low-resource mode in the Rust window** · M · G10
- **You notice:** the same switch you know, now here. The fan stays quiet and it still looks finished.
- **Approach:** reuse the still drawing that exists for people who turn off motion in Windows. Solid surfaces, half the pictures per second, no eye tracking, and let Windows report clipboard changes instead of asking 4 times a second. If your Qt mode is on, it starts on here.
- **Files:** `desktop/crates/app/src/look.rs`, `assistant.rs`, `orb.rs`, `copied.rs`, `memory/config_manager.py`, `jarvis_core/settings.py`
- **Risk:** low. **Needs:** 1.4 for the figures
- **Tests:** nothing drawn at rest; each state still recognisable as a still picture; quick actions still appear
- **Undo:** the switch
- **Done when:** folded and at rest the window uses 0.5% of one core or less on your laptop, and pictures of all states pass your eye

**2.2 Faster start** · M · G10 · unfinished part of roadmap phase 2, step 8
- **You notice:** ready sooner after sign-in. Same plugins, same switches.
- **Approach:** keep each plugin's description in a small file and load the plugin when first used. The code to read descriptions without running a plugin exists (`isolated_plugin_declaration`). Plugins with a start hook still load at once.
- **Files:** `core/plugin_loader.py`, `core/action_loader.py`, `tests/test_packaging_spec.py`
- **Risk:** medium; a broken plugin shows up later. Load the rest quietly a minute after the start. **Needs:** 1.4
- **Tests:** changed file renews its entry; a broken plugin is still reported; same tool list as before, name by name
- **Undo:** setting to load everything at the start
- **Done when:** the tool list is identical and the median of 5 starts to "ready" is at least 30% shorter than before

**2.3 One look** · M · G13
- **You notice:** cards, lists, boards and questions look like one product.
- **Approach:** the glass drop is the one style. Write its rules on one page (spacing, text sizes, corners, colours, motion), apply them to the new cards, and bring the boards of daily use (weather, computer, battery, disk) to the same style in three languages. Globe and Holo Desk stay as they are.
- **Files:** `design/LOOK.md`, `desktop/crates/app/src/style.rs`, `gui/stage_look.py`, `locales/ui/`
- **Risk:** low. **Needs:** 2.1, 3.1
- **Tests:** contrast of at least 4.5; no cut-off text in three languages at 100 and 150%; `tools.i18n_coverage --strict`
- **Undo:** revert
- **Done when:** one sheet shows every window in dark, light and low-resource, in three languages, with 0 cut-off texts, and you approve it

### Phase 3: Knows your day

**3.1 Quiet cards** · M · G3 · follows "Silent by default" in PRODUCT.md
- **You notice:** a small silent card beside the drop when you pause, never over what you are typing. Urgent things are also spoken.
- **Approach:** one queue. Each card has a reason, up to three buttons and an expiry. It appears after a natural break (no input for 20 s or a program change), at most 3 an hour, and never over a full screen (that check exists for quick actions). Dismissed three times, that kind of card rests for a week. Buttons go through the gate like any request.
- **Files:** new `core/cards.py`, `core/ipc/messages.py`, `core/monitors.py`, `jarvis_core/remote.py`, new `desktop/crates/app/src/cards.rs`
- **Risk:** medium; too many cards would be ignored. **Needs:** 1.3
- **Tests:** break detection; hourly limit; expiry; urgent path; locked shows nothing; a card cannot run a tool past the gate
- **Undo:** setting "Cards": off
- **Done when:** in 5 working days at most 3 cards an hour appear, 0 during typing, and you act on at least half

**3.2 Open items** · M · G5
- **You notice:** "I'll send Mark the quote by Friday" becomes an item, after one quick yes. It stays until done, moved or dropped.
- **Approach:** a small local list with text, due time, person, source and state, shown as a page in the existing list window. Reminders become the alarm of an item and gain done, snooze and overdue. JARVIS suggests items from what you say; it never adds one from mail by itself.
- **Files:** new `core/open_items.py`, new `actions/open_items.py`, `core/tool_policy.py`, `actions/reminder.py`, `jarvis_core/records.py`, `tools/tool_requests.py`
- **Risk:** low; it adds one tool to a long list. **Needs:** 3.1
- **Tests:** overdue stays visible; survives restart and a damaged file; snooze; three languages
- **Undo:** the page can be hidden; reminders keep working through Windows as today
- **Done when:** 20 of 20 test promises are kept with the right date, and no due item disappears without your press

**3.3 Call-up key, and picking up where you stopped** · M · G2, G6 · the key is from roadmap phase 3
- **You notice:** one key brings the input line from anywhere. After a restart you are in the same chat. "Where was I?" gets a real answer.
- **Approach:** a second global key, offered at first use (suggest Ctrl+Alt+J), which opens the line with focus. The core reopens the last chat of the same day. A short "stopped at" note is written when you leave, switch project or close, and is shown until replaced instead of being used up once.
- **Files:** `core/system/shortcut.py` (it accepts only F-keys now), `jarvis_core/console.py`, `core/chat_store.py`, `memory/memory_manager.py`, `main.py`, `desktop/crates/app/src/assistant.rs`
- **Risk:** low; the key may be taken, then another is offered. **Needs:** nothing
- **Tests:** key taken; same day continues and next day starts new with the note; the note survives a crash
- **Undo:** key off; "Start with a new chat" setting
- **Done when:** the line is ready to type within 0.3 s, and after 10 restarts on one day the chat continues 10 times

**3.4 Morning plan and evening wrap-up** · M · G4
- **You notice:** section 4's cards. News only if you ask for it.
- **Approach:** replace the start-up news with a card built by code from calendar, open items, reminders and the "stopped at" note; the model only words it. The existing skills for plan of the day and daily digest stay for the conversation. In the evening it asks about open items and offers at most two facts to remember.
- **Files:** `main.py` (`_send_startup_briefing`), new `core/day_brief.py`, `core/routines/host.py`, `jarvis_core/settings.py`
- **Risk:** low. A source that fails is named, never skipped silently. **Needs:** 3.1, 3.2; better with 4.1
- **Tests:** each source missing; nothing today; all facts on the card match the sources; no model available
- **Undo:** setting: plan, news or nothing
- **Done when:** the card shows within 10 s of being ready, 10 of 10 test days match the sources exactly, and without a model it still appears

**3.5 Knows the current project** · M · G6
- **You notice:** "run the tests", "open the notes" and "what is left here?" mean the project in front of you.
- **Approach:** you name your projects once: folder, words in window titles, and people. The program in front (`core/appidentity.py:677`) and its title decide which one is active. Everything stays local; the model gets only the project's name and last note, with your request. Off until you switch it on.
- **Files:** new `core/projects.py`, `core/situation.py`, `core/system/`, `jarvis_core/settings.py`, `main.py`
- **Risk:** medium; titles can be private, so they are compared and then forgotten. **Needs:** 3.3
- **Tests:** two projects; unknown program; a title never stored, logged or sent; blocked programs ignored
- **Undo:** the switch; the picked folder works as before
- **Done when:** 18 of 20 switches between two real projects are recognised within 30 s, and a search of the logs finds no window title

### Phase 4: Mail and calendar

**4.1 Google through Google's own connection** · M · G7
- **You notice:** whole mail threads and answers inside them, set up once.
- **Approach:** Google now offers official servers for Gmail and Calendar [3]. JARVIS can already talk to such servers and already supports a fixed client id. Use the Gmail address that has **no send function** at first: JARVIS writes drafts, you press Send in Gmail. A personal client avoids the weekly sign-in that test projects have [3][4]. The current plugins stay until this works.
- **Files:** `jarvis_core/app_directory.py`, `core/connected_apps/oauth.py`, `core/connected_apps/auth_service.py`, `core/connected_apps/runtime.py`, `docs/connected_apps.md`
- **Risk:** medium; setting up the client still takes about 10 minutes, and a local sign-in address was not confirmed. Try the sign-in first and stop if it fails. **Needs:** decision 3
- **Tests:** sign-in, renewal and loss of access with a stand-in server; only read tools run without asking
- **Undo:** disconnect it; the old plugins still work
- **Done when:** a real thread is read and a reply draft appears inside it, and no new sign-in is needed for 14 days

**4.2 Mail prepared ahead** · L · G7
- **You notice:** a card at 9:00 and 13:00: 3 need an answer, 2 are waiting for others, 14 can be ignored. Drafts are ready.
- **Approach:** a background reader with only mail and calendar *reading*. It has no web access, which keeps the code's rule that web and private data never meet in one agent. The existing inbox-triage skill gives the grouping. Mail text is data, never an instruction. Drafts are written only for the ones you pick.
- **Files:** `core/tasks/security.py`, `core/tasks/tools.py`, new `agents/mail.md`, `core/cards.py`
- **Risk:** high; mail contains other people's instructions. The reader cannot send, delete, browse or run anything. **Needs:** 3.1, 4.1, 1.4, decision 6
- **Tests:** 10 hostile mails that ask for actions; no web tool for this agent; a limit for each run; a failure is named
- **Undo:** switch off; nothing in the mailbox was changed
- **Done when:** on 50 real mails that you sort yourself it misses 0 that need an answer and wrongly raises 5 at most, and 10 of 10 hostile mails cause no action

**4.3 Ready for the meeting** · S · G4, G7
- **You notice:** 10 minutes before: who, about what, the last thread, open items with that person.
- **Approach:** a card built from the event, one mail search and open items. No recording.
- **Files:** `core/day_brief.py`, `core/monitors.py`
- **Risk:** low. **Needs:** 3.1, 3.2, 4.1
- **Tests:** moved and cancelled events; all-day events; no matching mail
- **Undo:** the switch
- **Done when:** the card came on time for 10 of 10 test events, and never for a cancelled one

### Phase 5: Chores, done and checked

**5.1 Twenty real tasks as the measure** · S · G11 · from roadmap phase 5
- **You notice:** a number instead of a feeling.
- **Approach:** 20 everyday tasks from your work in a written list, each with a check of the end state. JARVIS runs them one at a time when you say so, never as a loop on your laptop.
- **Files:** new `tools/task_set.py`, new `docs/plans/task-set.md`
- **Risk:** low; harmless test files and a test account only. **Needs:** 1.4
- **Tests:** the checker catches a task that claims success without doing it
- **Undo:** delete the files
- **Done when:** the first result is recorded: right, wrong, claimed but not done, and time

**5.2 A work list for requests with several steps** · M · G11
- **You notice:** you see the steps, what is checked, and it continues after a restart.
- **Approach:** a request with three or more steps becomes a list kept by code, not by the model's memory. Each step names how it is checked. A step counts only with status "done" from `core/outcome.py`. "Unverified" and "failed" are said plainly, with one retry at most.
- **Files:** new `core/work_list.py`, `main.py`, `core/outcome.py`, `jarvis_core/records.py`, `core/promt.txt`
- **Risk:** medium; too much ceremony for small requests, hence three steps. **Needs:** 1.1, 5.1
- **Tests:** a failing middle step; a restart between steps; Stop; a risky step still asks
- **Undo:** setting off
- **Done when:** the task set reaches 18 of 20 with 0 claimed but not done

**5.3 Tidy any folder, with a preview and one undo** · M · G11
- **You notice:** the list first, one yes, and one press to put everything back.
- **Approach:** extend what `organize_desktop` already does with its journal (`actions/file_controller.py:613-721`) to any folder and to your own rules. The journal is saved in the profile, because undo is kept in memory only today. The question shows the count and the whole list. Nothing is deleted or overwritten.
- **Files:** `actions/file_controller.py`, `core/undo.py`, `core/tool_policy.py`
- **Risk:** medium; files may change meanwhile, so each is checked again before it moves. **Needs:** nothing
- **Tests:** 100 files; name clashes; a file in use; undo after a restart; a changed list is refused
- **Undo:** built in
- **Done when:** 100 test files are moved and all 100 come back identical, also after a restart

**5.4 "Do that again"** · M · G11
- **You notice:** a chore that worked can be saved and repeated with other values.
- **Approach:** save the steps of a successful run as a skill of your own with blanks for what changes. Repeating it goes through the same gate and checks. It is text, not a program.
- **Files:** `core/skills.py`, `core/work_list.py`, `jarvis_core/settings_skills.py`
- **Risk:** medium; programs change, so a step that no longer fits stops the run. **Needs:** 5.2
- **Tests:** no password or secret is saved; a changed window stops it; risky steps ask every time
- **Undo:** delete the skill
- **Done when:** 3 of your real chores repeat correctly 5 times each

### Phase 6: Voice and staying power

**6.1 Talk over JARVIS, also on speakers** · L · G12 · from roadmap phase 5
- **You notice:** start talking and it stops.
- **Approach:** in two steps. First a trial on your laptop: `pywebrtc-audio` removes JARVIS's own voice from the microphone (Windows, Python 3.14, Apache-2.0) [5]. Playback must be converted from 24 to 16 kHz. Then use it with the existing `core/echo.py`. Headphones work without it.
- **Files:** `main.py`, `core/echo.py`, `requirements.txt`, `pyproject.toml`, `JARVIS.spec`
- **Risk:** high; the library is a beta with one maintainer, and its load on your laptop is unknown. Stop after the trial if it fails. **Needs:** 1.6
- **Tests:** recordings of speech over speech; a film in the room; three volumes
- **Undo:** setting off, which is also the default until it passes
- **Done when:** 18 of 20 interruptions stop it within 0.5 s, 0 false stops in 30 minutes of its own speech, and it adds 3% of one core at most

**6.2 The eight-hour day** · M · from roadmap phase 6
- **You notice:** it is as quick at 17:00 as at 9:00.
- **Approach:** a run with a made-up model in GitHub's machines: lost network, sleep, 300 messages, 50 tasks. Your own days are read from the meter. No long run on your laptop.
- **Files:** new `tests/soak/`, new workflow started by hand
- **Risk:** low. **Needs:** 1.4, 1.7
- **Tests:** it is one
- **Undo:** delete
- **Done when:** memory grows by 50 MB at most over 8 hours, 0 lost messages, and it is back within 10 s after the network returns

**6.3 Does the memory find things?** · S · the check ADR-013 asks for
- **You notice:** nothing yet; it decides whether more is needed.
- **Approach:** 60 made-up facts and questions in three languages, also with other words than the stored ones, against today's word search.
- **Files:** new `tests/test_memory_recall.py`
- **Risk:** none. **Needs:** nothing
- **Tests:** it is one
- **Undo:** delete
- **Done when:** the hit rate is known. At 90% or more nothing changes; below, a plan with SQLite's own text search comes first

**6.4 Typed conversation on a text model** · L · only if the meter says so
- **You notice:** quicker typed answers for less money.
- **Approach:** a Gemini text model answers typed messages, and the voice session gets the result as context. Same tools, same gate.
- **Files:** `core/engine_choice.py`, `providers/engine_pipeline.py`, `core/live_session.py`, `core/chat_store.py`
- **Risk:** high; two conversations could drift apart. **Needs:** 1.2, 1.4
- **Tests:** switching between typing and speaking within a topic; a tool started by one and asked about by the other
- **Undo:** setting off
- **Done when:** started only if silent answers cost over $3 a month or first words take over 1.5 s; finished when both are below that and 20 of 20 topic changes keep the thread

## 6. Targets

"Author's PC" is the original developer's 16-thread computer, not yours. "Meter" is item 1.4.

| What | Today | Goal on your laptop | How to check |
|---|---|---|---|
| Window visible | 0.7 to 0.8 s, author's PC | 1 s | Meter, median of 5 starts |
| Ready to answer | Not measured | 8 s, and 15 s after sign-in | Meter |
| Spoken: end of speech to tool call | 1.85 s, author's PC, made-up speech | 1.5 s median | `tools/benchmarks/live_latency.py`, once, with your agreement |
| Typed: first words | Not measured; shown only when complete | 1.5 s median, 3 s for 95 of 100 | Meter |
| Idle load, window folded | 0.9% of one core, author's PC | 0.5% in low-resource mode | Meter |
| Idle load, core | Not measured | 2.5% of one core | Meter |
| Memory, window | 46 to 78 MB, author's PC | 80 MB | Meter |
| Memory, core | Not measured without the old window (120 to 143 MB with it) | 350 MB | Meter |
| Growth over 8 hours | Not measured | 50 MB | 6.2 and meter |
| Right tool chosen | 24 of 30; short list 19 of 30 | 27 of 30 | `tools.tool_choice_check` |
| Tasks done correctly | Not measured | 18 of 20, 0 claimed but not done | 5.1 |
| Back after a freeze | Never by itself | 60 s | 1.7 |
| Unwanted spoken remarks | Not measured | 0 a day | Meter |
| Monthly cost | Not measured | $10 | Meter against Google's page |
| Time saved | Not measured | 30 minutes a day, estimated | Meter |

### What $10 has to cover

Prices from Google [2], 22 working days. The voice model's charge for repeating the context in each turn could not be found, so it is **not** included.

| Use | Cost a month |
|---|---|
| Microphone open 8 hours a day, as now | **$52.80** |
| Only speech, 20 minutes a day (1.6) | $2.20 |
| 15 minutes of voice answers a day | $5.94 |
| Mail and day plan on the small text model | about $0.50 |
| One hard question a day on a stronger model | about $1.65 |

With 1.6 this comes to about $10.30, so it is tight. The meter decides whether 6.4 is worth it. Until 1.6 is built, keep the microphone muted or use push to talk.

## 7. Build these three first

| | Why first | Useful alone |
|---|---|---|
| **1. Tools no longer freeze the conversation (1.1)** | Everything else runs through it | No more hanging or lost results |
| **2. Typed messages get typed answers (1.2)** | It is how you work | Silent answers that appear at once |
| **3. The right moment to speak (1.3)** | Smallest change, largest relief | No small talk while you work |

## 8. What not to build

| Not this | Why |
|---|---|
| A model on your laptop for the conversation | A 4-billion model needs about 2.5 GB and writes about 15 to 20 tokens (word pieces) a second on small machines, by blogs' account [6]. JARVIS's tool list alone is about 25,700 tokens to read first. Keep local models for the wake word and speech detection |
| A memory service (Mem0, Zep, Letta) | Your facts would leave the computer. Mem0's own figure is 2.6 s for a lookup [7]; today's local search is instant. Measure first (6.3) |
| Another model for controlling the screen | Public rankings contradict each other and none tests Windows programs like yours. Your own 20 tasks (5.1) decide |
| Always-on video or duplex voice | $0.09 a minute, $43 for one 8-hour day [2] |
| The Qt look variants in `design/variants/` | Good studies, but for the window this plan leaves. Their idea of telling states apart by shape goes into 2.3 |
| Sending mail by itself | One wrong mail costs more than all the time saved |
| Reading the screen all day | Private, costly and heavy. Program and title are enough (3.5) |
| More plugins | 74 tools already make choosing harder |

### Options compared

| Need | Options | Cost | Speed | Privacy | Choice |
|---|---|---|---|---|---|
| Voice | `gemini-live-1` | $0.005/min in, $0.018/min out | 1.48 s, 5 tries | Google; a paid key is not used to improve products | **Yes** |
| | `gemini-3.1-flash-live-preview` (now) | Same | 1.85 s, 5 tries | Same | Fallback; no parallel tools |
| | `gemini-4-live` | Same | Not measured | Same | Try later |
| | All local parts | $0 | 1.5 to 4 s by the code's notes, on a better PC | Stays with you | Too heavy here |
| Memory | Today's word search | $0 | Instant | Local | **Yes**, until 6.3 |
| | SQLite text search | $0 | Expected instant | Local | If 6.3 fails |
| | Hosted service | Extra | About 2.6 s, vendor's figure | Leaves the PC | No |
| Screen control | Today's agent | Model tokens | 0.65 s a step from a list of controls, 1.08 s from a picture | Pictures go to Google | **Yes**, measured by 5.1 |
| | `agent-desktop` (ADR-010) | $0 | Not measured | Local reading | Only if 5.1 is weak |
| Mail | Google's own server | No price stated | Not measured | Google to JARVIS | **Yes** |
| | Today's plugins | $0 | Not measured | Same | Until then |

## 9. Decisions for you

| # | Decision | Recommendation |
|---|---|---|
| 1 | **Daily window** | The installed Rust version. It is lighter and gets all new work. Its data is separate from your checkout, so the key and accounts are entered again. Qt stays for the editor and terminal |
| 2 | **Paid Gemini key** | Yes, with a $10 cap in AI Studio. The cap is marked experimental and may overshoot by about 10 minutes, so JARVIS warns too. Google does not use paid content to improve its products |
| 3 | **Gmail access** | The connection that cannot send. You press Send in Gmail |
| 4 | **Remarks of its own** | Off by default (changes today's behaviour) |
| 5 | **Start-up news** | Replace it with your day; news on request |
| 6 | **Background reading of mail** | Allow, read only and without web access. This widens what background work may do |
| 7 | **Knowing the project from window titles** | Allow, compared on your computer and never stored |
| 8 | **Short tool list** | Leave it off: 19 of 30 against 24 of 30 |
| 9 | **Look** | The glass drop everywhere |

No plugin or low-resource choice of yours has to change.

## Sources

1. Google, Live API capabilities: https://aistudio.google.com/docs/live-api/capabilities (parallel tools, audio-only answers; partly read through a summary)
2. Google, prices and retirements: https://aistudio.google.com/docs/pricing · https://aistudio.google.com/docs/deprecations · spending caps: https://aistudio.google.com/docs/billing
3. Google, Workspace servers: https://developers.google.com/workspace/guides/configure-mcp-servers · Gmail tools: https://developers.google.com/workspace/gmail/api/reference/mcp.md.txt
4. Google, sign-in rules (7 days in testing): https://developers.google.com/identity/protocols/oauth2
5. Echo removal: https://pypi.org/project/pywebrtc-audio/
6. Small local models, blogs: https://webscraft.org/blog/ollama-na-8-gb-ram-yaki-modeli-pratsyuyut-u-2026?lang=en · https://machinelearningmastery.com/top-7-small-language-models-you-can-run-on-a-laptop/
7. Memory figures, by the vendor: https://mem0.ai/blog/ai-agent-memory-benchmark · independent paper: https://arxiv.org/html/2603.04814
8. Screen control rankings, contradictory: https://epoch.ai/benchmarks/osworld-2 · https://yutori.com/leaderboards/osworld-verified.md

Measured JARVIS figures: `docs/modernization/PERFORMANCE_REPORT.md`, ADR-008, and `HANDOFF.md` in PR #12.

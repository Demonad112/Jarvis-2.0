# User guide

[Main page](../README.md)

The installed program opens the previous window. This guide describes the new window, which the installer also holds and which is [started with Cargo](development.md#the-new-window) from source.

- [The first start](#the-first-start)
- [Everyday use](#everyday-use)
- [Settings](#settings)
- [What JARVIS may do](#what-jarvis-may-do)
- [Updates](#updates)
- [Your data](#your-data)
- [Security and privacy](#security-and-privacy)
- [When something does not work](#when-something-does-not-work)

## The first start

JARVIS greets you and leads through a few steps:

1. **Who answers.** Gemini is recommended. For every choice you see how to get a key or start a program on your computer. JARVIS tries the model for real and keeps it only when it answered.
2. **Terms and language.** English, Russian or Uzbek.
3. **What JARVIS may do on the computer.** A table shows for each choice what is allowed, asked about and refused.
4. **What I can do.** A short tour with examples that work when you press them. You can open it again from the icon beside the clock.

Nothing is final: all of it can be changed in the settings.

## Everyday use

### The drop

Its face shows what it is doing.

| It looks | It is |
|---|---|
| Awake; the surface follows your voice | Listening |
| Up and from side to side, whirling | Thinking |
| At you, swinging with its voice | Speaking |
| Eyes closed | Sleeping |
| Grey | Without the microphone, or not connected |

- **Press it** once to turn the microphone off and on, or to wake it. **Press it twice** to open the window.
- **Drop a file on it**, or press the paper clip in the window. Then say what to do with the file.
- **Pull it** to any place on the screen. It stays there.
- **`Esc`** stops an answer, then clears it, then folds the window into the drop.
- **The icon beside the clock** calls JARVIS back, silences it, stops everything, opens the settings or the tour, and closes it.

### Ways to talk

Speak or type. Under **Settings → Voice & Audio** you can switch on a wake word (“Hey JARVIS”) or a key for push to talk. With **Send only speech** (on by default) silence and keyboard noise stay on your computer. Under **Settings → General** JARVIS can also open with a double clap, even while it is closed; [more about the clap](CLI.md#double-clap-listener-lifecycle).

What you type is answered in writing only, and what you say is answered aloud; change this with **Settings → Voice & Audio → Read answers aloud**.

### Panels

Ask to see something, and a window with live figures, a map or a text comes out of the drop. Move it, stretch it, pin it above the others. Say “arrange the windows” or “close all windows” when there are too many.

### Holo Desk and 3D models

Say “open the holo desk”: panels float over the picture of your camera, and you move them with your hands. The window of JARVIS goes into the drop at the top and comes back when the desk closes.

Say “build a robot in 3D”, or name anything else. Turn the model with a pinch or the mouse inside it, come closer with the mouse wheel, press a part to choose it. Then say what to change: “make this red”, “give it wings”, “take that back”. “Save the model as a file” puts an `.obj` file on the desktop for 3D programs and printers. The models are made of simple shapes, so they are recognisable, not lifelike.

Say “show my project on the holo desk” to hold your code in your hands. Each dot is a file, each cluster a folder; folders that use each other often hang together.

- **Turn it:** pinch beside the dots and move. Two hands inside the panel, or the mouse wheel, pull it apart.
- **Open a folder:** pull it out of the shape.
- **See what a file is tied to:** pull it out. Blue is what it needs, green is what needs it. The names under the picture lead on to those files. Or ask: “show projects.py of my project on the holo desk”.
- **Go back:** a quick pinch on the top line, or beside the dots.

Amber files have changed: bright ones are not committed yet, darker ones are in the last ten commits. Red files had failing tests when you last ran pytest; JARVIS runs none itself and says so when there is no result. The project is the one you are working on, else the project folder in the settings; to name another, write it under **Your projects** first. Links are read from import lines in Python, JavaScript, TypeScript and Rust; other files are shown without links.

### Lessons

Ask how something works, and JARVIS draws it step by step while it explains. You can stop it, go back, or ask for it simpler or in more detail. The drawings are its own and simplified. Under a picture that it found stands where it is from.

### Tasks, reminders and chats

Longer work runs in the background while you do yours. Everything is in the list behind the button with ticks: running tasks, reminders, repeated jobs and earlier chats.

### The cards of your day

They are silent and appear beside the drop in the new window. Only the mail card needs a model, and a source that cannot be read is named.

| Card | When | What is on it |
|---|---|---|
| **Today** | At the start, and on each new day | Appointments, what is due or late, reminders, where you stopped |
| **A meeting** | Ten minutes before | Who, about what, the last mail with them, what is open with them. It goes when the meeting is moved or cancelled |
| **Mail** (off at first) | At 9:00 and 13:00 | How many mails need an answer, wait for others and can be ignored, and from whom |
| **Evening** | At 18:00 | What was done, then one open item after the other: move it to tomorrow, be reminded at 9, or drop it |

After the evening card JARVIS may offer up to two facts to remember. For that, what you said today goes to the model once, without lines that held a key or a password; nothing is kept unless you press **Remember**.

**Mail** is off until you switch on **Sort my mail at 9 and 13**. It needs Gmail through [Google's connection](google.md), with reading allowed without a question. The text of new mail, without keys and codes, then goes to the model twice a day. That model can only sort: it has no tools, and nothing in a mail can make JARVIS do something. **Show them** goes through the mails that need an answer. **Write a draft** writes one for that mail, to the address on the card, and asks before it is saved. You send it in Gmail. It pauses when the month's limit is reached.

Everything has its switch under **Settings → General**. The news comes only when you choose **Plan and news** or say "add the news to my morning brief". For appointments and mail, connect [Google](google.md). In the previous window the plan opens as a text, and there are no cards for meetings or the evening.

### Copied text

Copy a text in any program, and buttons appear beside the pointer: fix, shorten, translate, explain, reply. Until you press one, the text goes nowhere. Switch it off under **Settings → General**, or say “turn off quick actions”.

**Low-resource mode**, under **Settings → General**, is for a small computer. The windows are solid, nothing moves, the eyes do not follow the pointer, and a small sign on the orb shows the state: microphone (listening), dots (thinking), bars (speaking), Z (asleep), lock (locked), struck microphone (muted), cross (no core). It is the same switch as in the previous window.

### Tidying a folder

Say "tidy my Downloads folder". JARVIS looks first and changes nothing, then asks with the number of files and the whole list of where each would go. Only the files at the top of the folder are taken, unless you ask for the subfolders too. Folders, shortcuts and links, hidden and system files and unfinished downloads stay where they are. Nothing is deleted or replaced: a name that is taken gets a number. A file that is in use is left and named. If the folder changed while you were reading, nothing moves.

You can give your own rules ("invoices to Finance") and ask JARVIS to remember them; other files are sorted by type. Say "undo" to put all of them back, also after a restart. A file whose old name has meanwhile been taken by another one is not put back, and is named. One run takes up to 2000 files, or fewer when their names are long; the question says how many are left.

## Settings

| Page | What is there |
|---|---|
| **General** | Language, country, theme, accent colour, glass, size, sounds, morning brief, evening wrap-up, cards, double clap, start at sign-in |
| **Assistant** | Names, voice, character, length of answers, your own instructions, camera |
| **AI Providers** | The model, its key, and **Choose another model step by step** |
| **Voice & Audio** | Microphone, speaker, wake word, push to talk |
| **Security & Permissions** | Computer control, hiding secrets from the model, connecting a phone, rules for single programs |
| **Schedules** | What repeats, and quiet hours |
| **Memory** | Saved facts and stored conversations; look at them and delete them |
| **Connected Apps** | GitHub, Google Calendar, Telegram and MCP servers; [more](connected_apps.md) |
| **Plugins** | Switch plugins on and set them up; [the list](plugins.md) |
| **About JARVIS** | Version, updates, logs, reporting a problem |

## What JARVIS may do

**Settings → Security & Permissions → Computer control**

| Choice | Meaning |
|---|---|
| **Off** | JARVIS answers and reads, and changes nothing on the computer |
| **Ask first** | It asks before it uses the mouse and the keyboard, and names the program. One answer holds until your next request |
| **Allow everything** | It does not ask for those, for an hour at most. Then it asks first again |

Whatever you choose:

- Risky, deleting and privileged actions are confirmed in the JARVIS window on this computer. No phone or Telegram chat can do it for you.
- An approval covers one run with exactly the arguments that were shown, unless you allow it until you lock or quit.
- Permissions are looked at again at the moment when an approved action begins.

**Requests with several steps.** Ask for three or more things in one go, and JARVIS makes a list of them. You see it under **Tasks**, with how each step is checked. A step counts as done only when its tool has checked that it is; JARVIS tells you which steps failed or are not confirmed, and tries a failed one once more at most. Steps that need your yes still ask. If JARVIS ends in the middle, it offers the rest the next time and does nothing until you press **Continue** or say so. The switch is **Work list for several steps** in the settings.

**Do that again.** When such a list has worked, say “keep that for next time” and what changes, for example the month. JARVIS shows the whole text before it saves it as a skill of yours; later say “do the monthly report again, for April”. Passwords, and everything that was typed into a program, are not saved; JARVIS asks for them each time. Steps that need your yes ask every time, whatever you have allowed before. When something is not as it was, such as another program in front, it stops and tells you. A list with clicks at a fixed place on the screen cannot be saved, and after a restart a chore has to be started anew. You can change or remove it under **Settings → Plugins → Skills**.

**Stop everything** ends all that JARVIS is doing: `Ctrl+Alt+F9` on Windows, the octagon button, or the words “stop everything”.

**Call JARVIS up** from any program with `Ctrl+Alt+J` (Windows): the input line opens, ready to type. Another key is used when that one is taken; change it or switch it off under Settings, General. The last chat of the same day is continued at the next start (setting **Start with a new chat**), and "Where was I?" is answered from a short note kept on your computer.

**Current project** (off until you switch it on, Windows): under Settings write one project per line, `name | folder | words in window titles | people`. While a matching window is in front, "run the tests" or "open the notes" mean that project's folder. The title is compared on your computer and never stored or sent; the model gets only the project's name and last note, with your request. Password managers and programs your application rules block are ignored.

You can type or talk while a tool is running. A tool that takes longer than a few seconds goes on in the background, and JARVIS tells you the result when it is there. Stopping throws that result away; a step that is already under way may still finish.

### What it has done

Ask “what did you just do?”, “did that work?” or “what went wrong in the last hour?”. JARVIS answers from its record of tool calls, `logs/tool_calls.jsonl`. The record holds the time, the tool and the outcome, never contents, recipients or files, so it can say that a mail was sent and not what was in it.

## Updates

An installed JARVIS looks for a new version a minute after it starts and every four hours. It downloads it in the background, usually only the difference, and says when it is ready. It is put in place by **Restart now** or at the next start. Keys, chats and memory are not touched.

**Settings → About JARVIS → Automatic updates** offers *Install by itself*, *Only tell me* and *Off*.

A copy that runs from source tells you about a new version but cannot install it: use `git pull`.

**From a version before 2.0:** your data used to lie inside the program's own folder. It is moved out by itself when 2.0 is installed or an update arrives.

## Your data

| System | Folder |
|---|---|
| Windows | `%LOCALAPPDATA%\JARVIS-data\` |
| macOS | `~/Library/Application Support/JARVIS/` |
| Linux | `$XDG_DATA_HOME/JARVIS/` or `~/.local/share/JARVIS/` |

On Windows the program itself is in `%LOCALAPPDATA%\JARVIS\`. Uninstalling deletes that folder and leaves your data.

| Inside | |
|---|---|
| `config/` | Settings and credentials |
| `memory/` | Saved memory and conversations |
| `databases/`, `tasks/` | Reminders, tasks and their results |
| `plugins/` | Plugins that you added, and their data |
| `lectures/` | Lectures recorded on this computer |
| `logs/`, `cache/` | Diagnostics, and models or browsers that were downloaded |

Copy the folder to back it up, and keep the copy private. The keys of the models are protected and open only for the same user on the same computer, so enter them again on another one. Keys and tokens that you enter for **plugins** are not protected in this way yet: whoever can read `config/` can read them. Chats and long-term memory are kept apart: deleting one does not delete the other.

### Separate profiles

| Variable | Meaning |
|---|---|
| `JARVIS_PROFILE=<name>` | A separate profile with that name |
| `JARVIS_PROFILE_DIR=<path>` | A separate profile in that folder. `JARVIS_DATA_DIR` is an older name for it |
| `JARVIS_PROFILE=shared` | The shared folder for data |
| `DEBUG=true` | From source only: data is kept in the checkout |

A separate profile starts empty. JARVIS copies nothing into it: no keys, accounts, chats, memory, reminders or browser logins. It also ignores keys in the `.env` of the checkout.

## Security and privacy

### What leaves the computer

With a cloud model, what you say, type and show can be sent to that service: text, sound, pictures, the screen when you ask about it, files, and results of tools. The wake word is recognised on your computer.

With a model on your computer, local speech recognition and a local voice, these three stay with you. Searching the web, connected apps, remote access and some plugins still use the network.

**Secrets are hidden first.** When the result of a tool holds a key, a password, a card number or a code for signing in, the model gets `[hidden by JARVIS]` in its place. You still see the real text in the window. JARVIS then cannot read such a code to you from a mail, and it refuses to write the marker into a file. The switch is **Settings → Security & Permissions → Hide secrets from the AI model**.

This works by patterns, so an unusual secret can slip through. It does not cover pictures of the screen or the camera, what you say or type yourself, files that are uploaded whole, and requests that plugins and background tasks send to a model on their own.

### Plugins, skills and apps

Gmail and Google Calendar can also be connected to Google's own servers, under *Apps*; [set it up in about ten minutes](google.md). JARVIS reads and writes drafts there, and cannot send or delete.

They are together under **Settings → Plugins**, or behind the three dots of the window. *Apps* are your accounts, *Skills* are instructions that JARVIS follows for a kind of work, *Plugins* are programs. Press **Add** for a skill of your own, a folder with a `SKILL.md`, an MCP server or a plugin.

### Plugins and MCP servers

Plugins that come with JARVIS run inside it. Plugins that you add run in a process of their own, with a time limit, and ask before they run. This is **not** a complete sandbox: they still run as your user and can reach your files and the network. MCP servers are programs of others. Before you switch one on, look at its source or publisher, at the rights it asks for, and at what it reads, stores and sends. [How it works](ARCHITECTURE.md#plugins-in-a-process-of-their-own)

### Phone

The dashboard for a phone starts only when you connect one, under **Settings → Security & Permissions → Phone**. The phone must be in the same network and is paired with a code. The connection uses HTTPS with a certificate made on your computer, so the phone warns once; compare the SHA-256 with the one in the JARVIS log before you accept it. Without HTTPS, commands and access tokens travel unencrypted. Do not open the dashboard to the internet.

### Telegram

Telegram Remote is a plugin that answers only to chats on your list. Protect the token of the bot and keep the list short. A chat can approve only low and medium risk actions that it asked for itself, with `/approve CODE`. Everything above that waits for someone at the computer. `/deny` cancels the waiting action, whatever its risk.

## When something does not work

If JARVIS stops answering, the window says so after 20 seconds and after 40 starts it again with the same chat ("I was stuck and started again"). A tool that was running is reported as unknown and not repeated.

| What you see | What helps |
|---|---|
| Windows warns about the installer | It is not signed yet. **More info → Run anyway**, if you downloaded it from the [releases of this project](https://github.com/Demonad112/Jarvis-2.0/releases) |
| JARVIS does not hear you | See whether the drop is grey. Check the microphone under **Voice & Audio** and the permission in Windows |
| “Quota” or error 429 | The free limit of the model is used up. Wait, or choose another model; see [Gemini](gemini.md#common-errors) |
| It talks but does nothing | See **Computer control**. Some models cannot use tools; JARVIS says so |
| A model on the computer does not answer | See [other and local models](local-llm.md#troubleshooting) |
| A plugin is missing or fails | Its description in the [list](plugins.md) says what it needs |
| The browser cannot be controlled | From source: `python -m playwright install chromium firefox` |
| Something else | `jarvis doctor` checks the parts. The logs are under **About JARVIS** |

Report a problem in the [Issues](https://github.com/Demonad112/Jarvis-2.0/issues). Everybody can read what is written there, so take out keys, codes and private things first.

JARVIS does not speak unasked while someone is talking or you are typing, nor in quiet hours (failures still get through); what waited is told later. Small talk of its own is off unless you switch on "Remarks of its own".
## How I am doing

The lists window shows reply times, spending against your monthly limit, failures and time saved (an estimate). Only numbers are kept, on this computer.

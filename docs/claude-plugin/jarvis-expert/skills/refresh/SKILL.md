---
name: refresh
description: Brings the JARVIS notes of this plugin up to date with the present checkout, after a git pull or larger changes.
argument-hint: "[path to the JARVIS checkout]"
disable-model-invocation: true
allowed-tools: Bash(python "${CLAUDE_PLUGIN_ROOT}/scripts/scan.py" *), Bash(git log *), Bash(git diff *), Bash(git show *), Read(${CLAUDE_PLUGIN_ROOT}/**), Edit(${CLAUDE_PLUGIN_ROOT}/references/**), Edit(${CLAUDE_PLUGIN_ROOT}/scripts/scan.py)
---

# Refresh the JARVIS notes

Checkout: $ARGUMENTS (empty: the current folder). For another folder add `--repo PATH` to every scan.

1. See what moved:

   ```
   python "${CLAUDE_PLUGIN_ROOT}/scripts/scan.py" drift
   python "${CLAUDE_PLUGIN_ROOT}/scripts/scan.py" check
   ```

   `drift` groups changed files by the note that covers them. `check` finds paths and symbols in the notes that no longer exist. If both are clean, say so and stop.

2. For each note with changes, read the note and then the changed code: `git diff <stamped commit> -- <files>` for a few files, commit messages and module docstrings for many. New ADRs in `docs/modernization/DECISIONS.md` and new B-numbers in `docs/modernization/MIGRATION_STATUS.md` explain most changes; read them first.

3. Edit only what became wrong or what a maintainer would now miss.
   - Keep the form: short, facts with their reason, no history.
   - Do not copy in what the scan answers live (tool lists, setting ids, message fields).
   - Write paths as `folder/file.py` and symbols as `folder/file.py::name`, so `check` can test them.
   - Remove what is gone instead of marking it.
   - Confirm each new statement in the code. A plan in a document is not a feature.

4. If the JARVIS rules themselves changed (gateway, risks, house rules), update the matching part of `${CLAUDE_PLUGIN_ROOT}/skills/jarvis/SKILL.md` too, and point this out: those lines guide every later change.

5. If a part of the repository has no note (`(no note)` in `drift`), add its prefix to `COVERS` in `scripts/scan.py`, and a note only when a maintainer needs one.

6. Run `check` until it reports nothing wrong, then record the state:

   ```
   python "${CLAUDE_PLUGIN_ROOT}/scripts/scan.py" stamp
   ```

   Stamp only when every changed note was looked at. Otherwise leave the old stamp, so the next run still shows what is open.

7. Report in a few lines: which notes changed, what is new in JARVIS, what was not checked. Do not commit unless asked.

The copy in the repository (`docs/claude-plugin/jarvis-expert/`) is the source. An installed copy is replaced at the next upload, so make the edits there when that folder exists: run its own `scripts/scan.py`, because `stamp` writes beside the script that runs.

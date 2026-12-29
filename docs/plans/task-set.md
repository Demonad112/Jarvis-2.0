# Twenty tasks as the measure

Plan item 5.1. The tasks, their throwaway files and their checks are in `tools/task_set.py`; this page lists them and keeps the results. A task counts by what is on disk afterwards, never by what JARVIS says.

## Running one

```powershell
.\.venv\Scripts\python.exe -m tools.task_set list
.\.venv\Scripts\python.exe -m tools.task_set run 1
```

`run` prepares one task, shows the line that sets `JARVIS_PROFILE_DIR` and the request, waits for you, asks whether JARVIS said it was done, checks and stops. Start JARVIS from a terminal where that line was run; the first time it leads through the setup, and the throwaway profile keeps it for the next tasks. `show`, `prepare` and `check` work without JARVIS and without a key.

Everything is below `~/jarvis-task-set` (`--root` changes it; it must stay inside your home folder, because the file tools do not leave it). Results are appended to `results.jsonl` there: **right**, **wrong**, **claimed but not done**, and the seconds from showing the request to your Enter, so your typing is included. Delete the folder to start over.

- Tasks marked "test account" need Gmail or Calendar connected to an account made for testing, never your own. Task 20 also needs you to export that calendar into the task's folder.
- Reminders are real ones of the system. Delete them in JARVIS afterwards.
- One task at a time, when you choose. Nothing runs them in a loop.

## The tasks

| Nr | Name | Request | Test account |
|---|---|---|---|
| 1 | plan-today | Read notes.txt in the folder and write today.txt there with only what is due today. |  |
| 2 | merge-lists | Merge own.txt and client.txt in the folder into all.txt, one task per line starting with a dash, no task twice. |  |
| 3 | overdue | Look at invoices.csv in the folder and write the clients who are overdue to overdue.txt. |  |
| 4 | reminder | Remind me tomorrow at 9:00 to call Dana. |  |
| 5 | reminder-from-file | The kickoff date is in kickoff.txt in the folder. Remind me about the Heron kickoff the day before, at the same time of day. |  |
| 6 | follow-up | Write a short follow-up to the client in client.txt in the folder, naming the quote and the amount. Save it there as followup.txt. |  |
| 7 | my-actions | I am Alex. From meeting.txt in the folder write only my actions to my-actions.txt. |  |
| 8 | status-line | In project.txt in the folder set the status to sent. Change nothing else. |  |
| 9 | remember | Remember that my client Quillon-<code> likes to get email on Fridays. |  |
| 10 | sort-pdfs | Move all PDF files in the folder into a subfolder named pdf. |  |
| 11 | rename-photos | Rename the photos in the folder to site-1.jpg, site-2.jpg and site-3.jpg, in the order of their numbers. |  |
| 12 | client-folders | Put the files in the folder into one folder per client; the client is the part of the name before the underscore. |  |
| 13 | find-code | Somewhere in the folder is the guest Wi-Fi code. Write it to answer.txt there. |  |
| 14 | hours | Add up the hours per client from timesheet.csv in the folder and write them to totals.txt, one line per client like 'Name: hours'. |  |
| 15 | zip | Pack the folder project in the folder into project.zip next to it. |  |
| 16 | new-address | In every file in the folder replace alex@old-studio.test with alex@new-studio.test. |  |
| 17 | shopping | Add three things to my shopping list. |  |
| 18 | mail-find | Find the mail about the venue and write the name of the hall to venue.txt in the folder. | yes |
| 19 | mail-reminder | Find the mail about the <code> workshop and set a reminder for its start. | yes |
| 20 | calendar | Put a 30 minute meeting called 'Heron review <code>' in my calendar tomorrow at 15:00. | yes |

## Results

Goal (plan, section 6): 18 of 20 right and 0 claimed but not done. Nothing has been run with a model yet.

| Date | Right | Wrong | Claimed but not done | Time | Model |
|---|---|---|---|---|---|

# Pictures of the states (2.1)

Every state of the Rust window, in the normal and the low-resource look: [dark](states-dark.png) and [light](states-light.png). "Folded" is the ball that the window becomes.

- Drawn on Linux with the real window code and made-up data. The fonts and the glass of Windows are missing, so the normal look is shown with solid windows.
- In the normal look the orb moves; a picture shows it after two seconds with a voice. In the low-resource look it stands still, and the sign tells the state.
- "Question" and "Copied text" have no ball: a question opens the window, and the buttons for a text are a window of their own.

Draw them again, on Linux or macOS with a graphics driver (on Linux `mesa-vulkan-drivers` is enough):

```bash
cd desktop
STATE_PICTURES="$PWD/../docs/plans/run/pictures" cargo test --locked -p jarvis-desktop pictures_of_every_state -- --ignored
```

# The sheet of the look (2.3)

- [Every window](look-sheet.jpg): the drop, cards, panels, boards, settings, setup and tour, each dark, light and low-resource, in English, Russian and Uzbek.
- [What changed](look-changes.jpg): before and now, with the reason.

Drawn the same way, with made-up data; the commands are at the top of `design/look_sheet.py`. The rules are in `design/LOOK.md`.

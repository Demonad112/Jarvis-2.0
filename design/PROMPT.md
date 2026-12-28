Redesign how JARVIS looks. Work in the root of this repository. Read design/LOOK.md first; it explains how the look is built, the traps and the preview tool.

SCOPE
The Qt window only: the centrepiece, colours, corners and controls. Leave behaviour, layout logic, the Rust window and my settings alone.

STEP 1: VARIANTS (do not change the app yet)
1. Render the current look with: design/preview_look.py --low
2. Make 4 variants in design/variants/, each with its own tokens() and paint():
   a. Refined: today's orb, calmer and better balanced
   b. Glass: a soft liquid drop, close to JARVIS's newer window
   c. Minimal: very few lines, lots of empty space
   d. Your own idea, clearly different from the other three
3. They must differ in shape and character, not only in colour.
4. Render each one, look at the image yourself and fix what is wrong before showing it.
5. Show me all four beside the current look, with one line each on the idea and the drawback, and say which you would pick. Then stop and let me choose.

EVERY VARIANT MUST
- look good standing still, because Low-resource mode stops the animation
- make listening, thinking, speaking and muted easy to tell apart, not by colour alone
- keep text readable: contrast of at least 4.5 for normal text
- keep the green, amber, orange and red status meanings
- stay cheap to draw: it has to run on low-end laptops, so no blur and no heavy effects

STEP 2: AFTER I CHOOSE
Create a branch, build the chosen look into gui/, and update the test that pins the old orb. Keep the current look available as an option in Settings, with its texts in English, Russian and Uzbek. Run the checks listed in design/LOOK.md, not the full test suite. Do not commit or push unless I ask.

DONE WHEN
The look I chose shows in the real app in dark and light, all four states work, double-clicking the centrepiece still mutes, I can switch back to the old look, and the checks pass.

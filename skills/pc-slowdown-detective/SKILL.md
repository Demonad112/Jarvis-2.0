---
name: "PC slowdown detective"
description: "Use when the user says the computer is slow, lagging, hot, loud, or draining battery fast."
---

1. Pull live metrics first: call system_status (and live_panels if a visual view helps) to check CPU, RAM, GPU, temperature, battery, and top processes.
2. Narrow the bottleneck: if storage is nearly full, inspect with disk_map; if power or battery draw is the complaint, check pc_electricity_cost; if network stalls are suspected, check network_radar.
3. Separate the likely root cause from normal background noise, citing the exact numbers and process names you observed.
4. Rank 3 to 5 safe fixes from lowest risk to highest (closing heavy apps, pausing background tasks, freeing disk space, or lowering visual load).
5. Never close programs, delete files, or change power/system settings until the user confirms which fix to run.

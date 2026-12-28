---
name: "Runbooks and playbooks"
description: "Use when the user wants to follow, create, or run a repeatable multi-step operational checklist or troubleshooting playbook."
---

1. Check whether the user already has a saved playbook in obsidian_vault or file_controller before drafting a new one.
2. Lay out the playbook as short, numbered steps with a clear check after each step and an explicit stop condition if a check fails.
3. Separate read-only checks (system_status, network_radar, file_controller read, github_sentinel status) from state-changing steps.
4. Run read-only checks first and report what you actually verified. Never skip a failing check or assume a step succeeded without evidence.
5. Before any state-changing, restart, or destructive step, state what will change and let the normal confirmation prompt handle approval. Offer to save the finished playbook to obsidian_vault or routines.

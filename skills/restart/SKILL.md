---
name: restart
description: >-
  Close the currently running Antigravity CLI (`agy`) TUI and relaunch it
  in-place continuing the active conversation. Activate ONLY when the user
  explicitly invokes `/restart` or asks to restart `agy` with the current
  session. Do NOT trigger for restarting unrelated app servers, Android/Unity
  apps, emulators, Docker containers, or OS services.
---

# Restart Current `agy` CLI Session (`/restart`)

When the user runs `/restart` or asks to restart `agy` while keeping the current conversation:

1. Execute `~/.local/bin/agy-restart --schedule` once via `run_command`:
   ```bash
   ~/.local/bin/agy-restart --schedule
   ```
2. **CRITICAL**: Immediately after `agy-restart --schedule` returns `0`, reply with **one short sentence** confirming the restart and **end your turn without calling any further tools**. The detached supervisor polls `ConversationService/GetConversation` until this turn reaches `RUN_STATE_IDLE` before sending `SIGTERM` to `agy` and relaunching `agy --conversation=<current_id>` in the same terminal tab.

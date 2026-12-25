---
name: clean_cache
description: Recursively finds and purges all __pycache__ directories and compiled Python bytecode files (.pyc, .pyo) across the entire repository. Use when the user asks to clean cache, purge __pycache__, or runs /clean_cache.
---

# Repository Cache Cleanup

### Trigger Parameters:
- **Event:** Text command processing, slash command `/clean_cache`, or post-test compilation.
- **Activation Keyword:** The user explicitly types `clean_cache` (case-insensitive, e.g., "clean_cache", "clean cache", "run clean_cache", "/clean_cache") inside the agent prompt chat box.
- **Automated Trigger (Compiling Tests):** Agents must automatically run clean cache or delete all `__pycache__` folders and compiled bytecode files (.pyc, .pyo) immediately after compiling tests or executing test suites.

### Agent Execution Pipeline:
1. Upon matching the activation keyword, or immediately after compiling/running tests, execute the cache cleanup helper script ([clean_cache.py](./scripts/clean_cache.py)):
   ```powershell
   python .agents/skills/clean_cache/scripts/clean_cache.py
   ```
   *(If the script cannot run, purge all `__pycache__` directories and compiled bytecode files across the workspace by hand.)*
2. While the script runs, reply to the user in chat acknowledging the start of the cleanup (e.g., "Cleaning all `__pycache__` folders from repository...").

### Terminal Logging and Output Controls:
- If the execution completes with exit status code `0`, reply directly in the chat panel with a successful summary: `[+] Repository Cache Cleaned Successfully.`
- If the exit status code is non-zero, surface the standard `traceback` runtime error stack inside a highlighted debug panel for troubleshooting.

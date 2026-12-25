---
name: fusion_command_templates
description: Starter command templates (standard command dialog, HTML palette show, and palette send) for Autodesk Fusion 360 add-ins. Use when scaffolding a new command under commands/<functionName>/.
---

# Fusion Command Templates

This skill provides the starter command templates for building new Autodesk Fusion 360 add-in commands.

## Available Templates

Located in `templates/` inside this skill folder:

- **`templates/commandDialog/`**: Standard Fusion command dialog (`CommandCreatedEventHandler`, inputs, execute, preview, destroy). Use for native Fusion dialog-based commands.
- **`templates/paletteShow/`**: HTML palette command (`Palette`, `resources/html/index.html`, `static/palette.js`, Python-to-HTML bridge). Use for custom HTML palette UIs (also see `fusion_palette_theme` and `.agents/rules/palette-conventions.md`).
- **`templates/paletteSend/`**: Command that sends data/events to an existing HTML palette.

## How to Scaffold a New Command

1. **Choose a functional name**: Name the target folder under `commands/` according to what the command does (e.g., `commands/createBracket/`, `commands/exportBom/`, `commands/generalSettings/`). Never keep generic template names like `commandDialog` or `paletteShow` in `commands/`.
2. **Copy the template**: Copy the chosen folder from `.agents/skills/fusion_command_templates/templates/<templateName>/` to `commands/<functionName>/`.
3. **Configure the command**: Update `CMD_ID`, `CMD_NAME`, `CMD_Description`, ribbon panel placement, icons (`resources/`), and handlers in `commands/<functionName>/entry.py`.
4. **Register the command**: Import `entry` with an alias in `commands/__init__.py` and add it to the `commands` list so `start()` and `stop()` manage its lifecycle.

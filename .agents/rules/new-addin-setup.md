# New Add-In Setup Rules

Follow these steps whenever beginning a new Autodesk Fusion add-in from this template:

## 1. Rename `FusionTemplate` to the Add-In Name
- When an add-in name is specified, rename the root entry files from `FusionTemplate` to match the add-in name:
  - `FusionTemplate.py` -> `<AddInName>.py`
  - `FusionTemplate.manifest` -> `<AddInName>.manifest`
- Ensure the root folder name, `<AddInName>.py`, and `<AddInName>.manifest` all share the exact same name, as Autodesk Fusion requires the entry `.py` and `.manifest` filenames to match the add-in's folder name.
- Update `<AddInName>.manifest` metadata (`author`, `description`, `version`) and `COMPANY_NAME` in `config.py` when specified.

## 2. Name Command Folders According to Function
- Every command under `commands/` MUST be placed in a folder named after its specific function or purpose (e.g., `commands/createBracket/`, `commands/exportBom/`, `commands/generalSettings/`).
- Never use generic template names (such as `commandDialog`, `paletteShow`, or `paletteSend`) for actual add-in commands.
- Starter command templates live in `.agents/skills/fusion_command_templates/`. Copy the appropriate starter template into `commands/<functionName>/`, adapt its `CMD_ID`, `CMD_NAME`, and logic to the command's function, and register it in `commands/__init__.py`.

"""General Settings: add-in-wide options for every palette.

Edits the fields of ``lib.palette.general`` (stored in ``general.jsonc``).
Every change is applied to all open palettes at once
(``registry.general_changed``).
"""
from ... import config
from ...lib.palette import PaletteCommand, make_id, general, registry


class GeneralSettings(PaletteCommand):
    CMD_ID = make_id('generalSettings')
    CMD_NAME = 'LazyTasks Settings'
    CMD_DESCRIPTION = 'Options shared by every palette of this add-in'
    PANEL_ID = config.PANEL_ID        # the add-in's own ribbon tab (lib/ribbon.py)
    IS_PROMOTED = True
    WIDTH, HEIGHT = 360, 600
    SETTINGS_NAME = general.STORE_NAME
    SETTINGS_OPTIONS = general.CATEGORIES
    CREATES = False
    LIST_IN_GENERAL = False

    def on_change(self, key: str) -> None:
        registry.general_changed()

    def on_general_changed(self) -> None:
        # This page gets its new state as the reply of the change itself.
        p = self.host
        if p:
            self._apply_docking(p)

    def on_action(self, name: str, data: dict) -> bool:
        if name == 'keepOpen':
            chosen = list(self.value('keep_open_commands') or [])
            cmd_id = data.get('id')
            if data.get('on') and cmd_id not in chosen:
                chosen.append(cmd_id)
            elif not data.get('on') and cmd_id in chosen:
                chosen.remove(cmd_id)
            self.set_value('keep_open_commands', chosen)
            return True
        return False

    def field_enabled(self, key: str) -> bool:
        if key == 'fraction_precision':
            return bool(self.value('fractions'))
        return True

    def page_data(self) -> dict:
        chosen = self.value('keep_open_commands') or []
        return {
            'commands': [
                {'id': c.CMD_ID, 'name': c.CMD_NAME, 'checked': c.CMD_ID in chosen}
                for c in registry.commands() if c.CREATES and c.LIST_IN_GENERAL
            ],
        }


command = GeneralSettings()
CMD_ID = command.CMD_ID
CMD_NAME = command.CMD_NAME


def start():
    command.start()


def stop():
    command.stop()

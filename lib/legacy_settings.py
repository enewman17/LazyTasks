"""One-time import of the settings written before the shared palette framework.

Old files: ``%APPDATA%\\Fusion_Add-in_Settings\\LazyTasks\\*.jsonc`` (flat, lengths in cm / inches).
New files: ``lib.palette.settings.settings_folder()`` (grouped by category, lengths in mm).

On Windows both are the same folder. An old flat ``general.jsonc`` has the name
of the new file, so it is renamed to ``general.jsonc.old`` first.

Runs before the palettes are created (they load their settings when they are
constructed). A new file that already exists is never touched, and the old
files are kept.
"""
import os
from typing import Any, Callable, Dict, Tuple

from .palette import make_id, settings

_MASTER = 'masterPalette'


def _same(v: Any) -> Any:
    return v


def _cm_to_mm(v: Any) -> float:
    return round(float(v) * 10.0, 6)


# old key -> (category, new key, conversion)
_Map = Dict[str, Tuple[str, str, Callable[[Any], Any]]]

_GENERAL: _Map = {
    'units_override': ('Units', 'length_units', _same),
    'architectural_units': ('Units', 'architectural', _same),
    'step_metric': ('Measurement steps', 'step_metric', _same),
    'step_imperial': ('Measurement steps', 'step_imperial', lambda v: round(float(v) * 25.4, 6)),
    'selection_shortcut': ('Keyboard', 'selection_shortcut', _same),
    'enter_creates': ('Keyboard', 'enter_creates', _same),
    'keep_open': ('Palettes', 'keep_open', _same),
    'make_dockable': ('Palettes', 'dockable', _same),
}

_MASTER_PALETTE: _Map = {
    'window_width': ('Palette window', 'win_width', _same),
    'window_height': ('Palette window', 'win_height', _same),
    'select_when_opened': ('Selection', 'sel_on_open', _same),
    'key_to_select': ('Selection', 'sel_key', _same),
    'esc_clears_selection': ('Selection', 'sel_esc', _same),
    'active_tab': (settings.LAST_USED, 'active_tab', _same),
    'last_placement_mode': (settings.LAST_USED, 'placement_mode', _same),
    'last_nut_system': (settings.LAST_USED, 'nut_system', _same),
    'last_nut_size': (settings.LAST_USED, 'nut_size', _same),
    'last_clearance': (settings.LAST_USED, 'clearance', _cm_to_mm),
    'last_extra_depth': (settings.LAST_USED, 'extra_depth', _cm_to_mm),
    'last_angle_deg': (settings.LAST_USED, 'angle_deg', _same),
}


def _import(old_path: str, name: str, mapping: _Map) -> None:
    if not os.path.isfile(old_path):
        return
    if os.path.isfile(os.path.join(settings.settings_folder(), f'{name}.jsonc')):
        return
    with open(old_path, 'r', encoding='utf-8') as fh:
        old = settings.loads(fh.read())
    new = settings.Store(name, [])
    for old_key, (category, key, convert) in mapping.items():
        if old.get(old_key) is not None:
            new.set(category, key, convert(old[old_key]), save=False)
    if name == 'general' and old.get('keep_open'):
        # "Keep palettes open" is now a list of palettes
        new.set('Palettes', 'keep_open_commands', [make_id(_MASTER)], save=False)
    new.save()


def _set_aside_flat(path: str, mapping: _Map) -> None:
    """Rename ``path`` to ``<path>.old`` if it has the old flat layout."""
    if not os.path.isfile(path):
        return
    try:
        with open(path, 'r', encoding='utf-8') as fh:
            data = settings.loads(fh.read())
    except ValueError:
        return  # unreadable: the settings store repairs it
    if isinstance(data, dict) and any(k in mapping and not isinstance(v, dict) for k, v in data.items()):
        os.replace(path, path + '.old')


def import_old_settings() -> None:
    appdata = os.environ.get('APPDATA') or os.path.expanduser('~')
    folder = os.path.join(appdata, 'Fusion_Add-in_Settings', 'LazyTasks')
    general = os.path.join(folder, 'general.jsonc')
    _set_aside_flat(general, _GENERAL)
    # Settings already in the new layout win over the old flat files.
    settings.move_old_folder()
    _import(general + '.old', 'general', _GENERAL)
    _import(os.path.join(folder, 'master_palette.jsonc'), _MASTER, _MASTER_PALETTE)

"""General Settings: options shared by every palette of the add-in.

Stored in ``general.jsonc``. Read a value with ``general.get('<key>')``.
The General Settings palette (``commands/generalSettings``) edits these
fields; after a change it calls ``registry.general_changed()`` so every open
palette applies it at once.
"""
from typing import Any, Dict, List

from .fields import Field, LENGTH, NUMBER, BOOL, CHOICE, TEXT, LIST
from . import settings

STORE_NAME = 'general'

CATEGORIES: Dict[str, List[Field]] = {
    # ---- Units ----
    'Units': [
        Field('length_units', CHOICE, 'document', label='Length units',
              hint='Units shown in length boxes. Document units follow the active design',
              options=(('document', 'Document units'), ('mm', 'Millimeters'),
                       ('cm', 'Centimeters'), ('m', 'Meters'), ('in', 'Inches'),
                       ('ft', 'Feet and inches'))),
        Field('decimals', NUMBER, 3, label='Decimal places', integer=True, minimum=0, maximum=8,
              hint='Decimal places shown for decimal lengths'),
        Field('fractions', BOOL, True, label='Inch fractions',
              hint='Show inch values that fall on the fraction grid as fractions (3 1/2")'),
        Field('fraction_precision', CHOICE, '16', label='Fraction precision',
              hint='Smallest fraction shown for inch values',
              options=(('2', '1/2'), ('4', '1/4'), ('8', '1/8'), ('16', '1/16'),
                       ('32', '1/32'), ('64', '1/64'))),
        Field('architectural', BOOL, True, label='Allow architectural units',
              hint='Show inch and foot marks (3.5", 5\' - 3") instead of the words in / ft'),
    ],
    # ---- Measurement steps ----
    'Measurement steps': [
        Field('step_metric', LENGTH, 0.5, label='Increase measurements by (metric)', unit='mm',
              minimum=0.0, hint='Step of the up / down arrows of length boxes in metric units'),
        Field('step_imperial', LENGTH, 25.4 / 16, label='Increase measurements by (imperial)',
              unit='in', minimum=0.0,
              hint='Step of the up / down arrows of length boxes in inches or feet'),
    ],
    # ---- Keyboard ----
    'Keyboard': [
        Field('selection_shortcut', TEXT, '`', label='Selection shortcut', max_length=1,
              hint='Key that starts selecting in the canvas for the palette used last'),
        Field('enter_creates', BOOL, True, label='Enter key creates',
              hint='Enter with no box active presses Create'),
    ],
    # ---- Palettes ----
    'Palettes': [
        Field('keep_open', BOOL, False, label='Keep palettes open',
              hint='Keep the palettes checked below open after Create'),
        Field('keep_open_commands', LIST, [], label='Palettes kept open'),
        Field('dockable', BOOL, False, label='Make palettes dockable',
              hint='Allow palettes to dock to the sides of the Fusion window'),
        Field('auto_hide_sketch', BOOL, True, label='Auto hide sketch',
              hint='Hide the sketches a command creates once it has built its features'),
    ],
}

for _title, _fields in CATEGORIES.items():
    for _f in _fields:
        _f.category = _title

FIELDS: Dict[str, Field] = {f.key: f for fs in CATEGORIES.values() for f in fs}


def store() -> settings.Store:
    return settings.store(STORE_NAME, list(CATEGORIES.items()))


def get(key: str) -> Any:
    f = FIELDS[key]
    return store().get(f.category, key, f.default)


def set(key: str, value: Any) -> None:  # noqa: A001 - module level API name
    f = FIELDS[key]
    store().set(f.category, key, value)


def keeps_open(cmd_id: str) -> bool:
    return bool(get('keep_open')) and cmd_id in (get('keep_open_commands') or [])

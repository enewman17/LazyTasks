"""Field schema shared by palettes, settings files and the page bridge.

A ``Field`` describes one value a palette edits: an input on the main view
(``category=None``, persisted under "Last used") or an option on the
settings page (``category='<title>'``, persisted under that category).
"""
from dataclasses import dataclass
from typing import Any, List, Optional, Sequence, Tuple

# Field kinds understood by the framework and by palette.js.
LENGTH = 'length'        # float, millimetres; shown/parsed by LengthFormat
NUMBER = 'number'        # float (or int with integer=True)
BOOL = 'bool'
CHOICE = 'choice'        # one of options[i][0]
TEXT = 'text'
SELECTION = 'selection'  # canvas selection; entities live in PaletteCommand.selections
LIST = 'list'            # JSON value without a dedicated control (e.g. a checkbox grid)

NUMERIC_KINDS = (LENGTH, NUMBER)


@dataclass
class Field:
    key: str
    kind: str = LENGTH
    default: Any = None
    label: str = ''
    hint: str = ''                       # tooltip text sent to the page
    minimum: Optional[float] = None      # numeric range, or min selection count
    maximum: Optional[float] = None      # numeric range, or max selection count
    integer: bool = False                # NUMBER only
    unit: Optional[str] = None           # LENGTH only: force 'mm', 'in', ... for this box
    step: Optional[float] = None         # own spin step (mm for lengths)
    step_setting: Optional[str] = None   # key of the "Input steps" option holding the step
    options: Sequence[Tuple[str, str]] = ()  # CHOICE: (value, label) pairs
    noun: Tuple[str, str] = ('item', 'items')  # SELECTION: singular / plural for the count text
    always_default: bool = False         # never persisted (flips, offsets)
    persist: bool = True
    category: Optional[str] = None       # None = palette input; else settings category title
    max_length: Optional[int] = None     # TEXT only

    @property
    def numeric(self) -> bool:
        return self.kind in NUMERIC_KINDS

    @property
    def is_option(self) -> bool:
        return self.category is not None


def step_fields(fields: List[Field]) -> List[Field]:
    """Option fields generated for inputs that declare ``step_setting``."""
    out = []
    for f in fields:
        if f.step_setting and f.numeric:
            out.append(Field(
                key=f.step_setting,
                kind=f.kind,
                default=f.step if f.step is not None else 1.0,
                label=f'{f.label or f.key}: increase by',
                hint=f'Step used by the up / down arrows of "{f.label or f.key}"',
                minimum=0.0,
                unit=f.unit,
                category='Input steps',
            ))
    return out


def slug(title: str) -> str:
    """Category title -> JSON key ("Palette window" -> "palette_window")."""
    out = []
    for ch in title.strip().lower():
        out.append(ch if ch.isalnum() else '_')
    s = ''.join(out)
    while '__' in s:
        s = s.replace('__', '_')
    return s.strip('_')


def unique_keys(fields: List[Field]) -> None:
    seen = set()
    for f in fields:
        if f.key in seen:
            raise ValueError(f'Duplicate palette field key: {f.key}')
        seen.add(f.key)


__all__ = ['Field', 'LENGTH', 'NUMBER', 'BOOL', 'CHOICE', 'TEXT', 'SELECTION', 'LIST',
           'NUMERIC_KINDS', 'step_fields', 'slug', 'unique_keys']

"""Shared palette framework.

Python side of every command palette (see ``.agents/rules/palette-conventions.md``):

    command.PaletteCommand   base class: window, fields, selection, create
    fields.Field             field schema (length, number, bool, choice, text, selection)
    units.LengthFormat       length display / parsing (document units, fractions, ft-in)
    settings                 per-palette JSONC files with category comments
    general                  General Settings values shared by every palette
    commit                   one undo step per job, collapsed timeline groups
    selection                canvas picking without a command dialog
    canvas_place             place anywhere in the canvas (hidden no-dialog command)
    keys                     Esc / selection shortcut routing (page + canvas watcher)
    registry                 open palettes, General Settings changes
    preview                  custom graphics previews

Page side: ``resources/palette/palette.css`` and ``palette.js``.
"""
from .core import make_id, is_dark, defer
from .fields import Field, LENGTH, NUMBER, BOOL, CHOICE, TEXT, SELECTION, LIST
from .units import LengthFormat
from .command import PaletteCommand
from .commit import CommitContext
from . import general, registry, selection, canvas_place, settings, units

__all__ = [
    'PaletteCommand', 'Field', 'LengthFormat', 'CommitContext', 'make_id', 'is_dark', 'defer',
    'LENGTH', 'NUMBER', 'BOOL', 'CHOICE', 'TEXT', 'SELECTION', 'LIST',
    'general', 'registry', 'selection', 'canvas_place', 'settings', 'units',
]

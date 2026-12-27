"""All palette commands of the add-in: shared services and key routing.

The first palette command that starts brings up the shared services
(selection hub, key watcher, commit events); the last one that stops takes
them down again.
"""
from typing import List, Optional

from .core import ui, futil, shutdown_defer
from . import general, keys, selection, commit, canvas_place

_commands: List[object] = []
_last: Optional[object] = None


def register(cmd) -> None:
    if not _commands:
        _start_services()
    if cmd not in _commands:
        _commands.append(cmd)


def unregister(cmd) -> None:
    global _last
    if cmd in _commands:
        _commands.remove(cmd)
    if _last is cmd:
        _last = None
    if not _commands:
        _stop_services()


def commands() -> List[object]:
    return list(_commands)


def open_commands() -> List[object]:
    return [c for c in _commands if c.is_open]


def touch(cmd) -> None:
    """Remember the palette used last (target of the selection shortcut)."""
    global _last
    _last = cmd
    update_watch()


def last_used():
    if _last is not None and _last.is_open:
        return _last
    opened = open_commands()
    return opened[-1] if opened else None


def update_watch() -> None:
    keys.set_enabled(any(c.is_open for c in _commands))


def general_changed() -> None:
    """Apply a General Settings change to every open palette at once."""
    keys.set_shortcut(general.get('selection_shortcut'))
    for c in open_commands():
        try:
            c.on_general_changed()
        except Exception:
            futil.handle_error(f'{c.CMD_NAME}: general_changed')


def dispatch_key(key: str, source: str) -> None:
    """Route Esc / the selection shortcut to the right palette (once per press)."""
    if not keys.claim(key):
        return
    opened = open_commands()
    if not opened:
        return
    if any(c.text_focus for c in opened):
        return  # typing in a palette box
    if key == 'Escape':
        if keys.foreign_command_recent():
            return  # Esc belonged to another Fusion command
        act = selection.active()
        target = act[0] if act else last_used()
        if target is not None:
            target.handle_escape()
    elif key == 'shortcut':
        try:
            if ui.activeCommand != 'SelectCommand':
                return
        except Exception:
            return
        target = last_used()
        if target is not None:
            target.shortcut_pick()


def _start_services() -> None:
    selection.start_hub()
    commit.start()
    keys.start(dispatch_key)
    keys.set_shortcut(general.get('selection_shortcut'))


def _stop_services() -> None:
    for fn in (keys.stop, commit.stop, selection.stop_hub, canvas_place.shutdown, shutdown_defer):
        try:
            fn()
        except Exception:
            futil.handle_error('palette services stop')

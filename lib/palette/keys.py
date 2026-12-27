"""Keyboard routing for palettes: Esc and the selection shortcut.

Keys reach the add-in two ways:
  * from a palette page (palette.js sends ``key`` while the page has focus);
  * from the canvas, through a watcher thread (Windows only) that polls Esc
    and the selection shortcut while Fusion is the foreground app and a
    palette is open, and hands each key press to the main thread through a
    custom event.

One key press counts once: both sources call ``claim()``, which accepts a
key only once per press window. Esc that ended another Fusion command is
ignored (``foreign_command_recent``).
"""
import ctypes
import json
import os
import sys
import threading
import time
from typing import Callable, Optional

import adsk.core

from .core import app, ui, futil, make_id, CustomEvent

WATCHER_AVAILABLE = sys.platform == 'win32'
EVENT_ID = make_id('palette_keys')
PRESS_WINDOW = 0.3      # seconds in which a second report of a key is the same press
FOREIGN_WINDOW = 0.5    # seconds after another command ended in which Esc is ignored

_VK_ESCAPE = 0x1B
_VK_CONTROL = 0x11
_VK_MENU = 0x12

_event: Optional[CustomEvent] = None
_thread: Optional[threading.Thread] = None
_stop = threading.Event()
_enabled = threading.Event()
_shortcut_vk: Optional[int] = None
_last_esc_down = 0.0           # written by the watcher thread
_claimed = {}
_foreign_end = 0.0
_dispatch: Optional[Callable[[str, str], None]] = None
_handlers = []


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------
def start(dispatch: Callable[[str, str], None]) -> None:
    global _event, _thread, _dispatch
    _dispatch = dispatch
    futil.add_handler(ui.commandTerminated, _on_command_terminated,
                      name='palette keys commandTerminated', local_handlers=_handlers)
    if not WATCHER_AVAILABLE:
        return
    _event = CustomEvent(EVENT_ID, _on_key_event)
    _stop.clear()
    _thread = threading.Thread(target=_watch, name='palette-key-watcher', daemon=True)
    _thread.start()


def stop() -> None:
    global _event, _thread, _dispatch
    _stop.set()
    _enabled.clear()
    if _thread is not None:
        _thread.join(0.5)
    _thread = None
    if _event is not None:
        _event.close()
    _event = None
    try:
        for h in _handlers:
            ui.commandTerminated.remove(h)
    except Exception:
        pass
    _handlers.clear()
    _dispatch = None


def set_enabled(on: bool) -> None:
    """Watch the keyboard only while a palette is open."""
    if on:
        _enabled.set()
    else:
        _enabled.clear()


def set_shortcut(char: Optional[str]) -> None:
    global _shortcut_vk
    _shortcut_vk = None
    if not WATCHER_AVAILABLE or not char:
        return
    try:
        res = ctypes.windll.user32.VkKeyScanW(ord(char[0]))
        vk = res & 0xFF
        _shortcut_vk = None if res == -1 or vk == 0xFF else vk
    except Exception:
        _shortcut_vk = None


# ---------------------------------------------------------------------------
# Press bookkeeping (main thread)
# ---------------------------------------------------------------------------
def claim(key: str) -> bool:
    """True the first time a press of ``key`` is reported, False for repeats."""
    now = time.monotonic()
    if now - _claimed.get(key, -10.0) < PRESS_WINDOW:
        return False
    _claimed[key] = now
    return True


def esc_recent(window: float = 0.6) -> bool:
    """True if Esc went down in the canvas within ``window`` seconds."""
    return time.monotonic() - _last_esc_down < window


def foreign_command_recent() -> bool:
    """True if a command other than selection is running or just ended."""
    try:
        if ui.activeCommand != 'SelectCommand':
            return True
    except Exception:
        return True
    return time.monotonic() - _foreign_end < FOREIGN_WINDOW


def _on_command_terminated(args: adsk.core.ApplicationCommandEventArgs) -> None:
    global _foreign_end
    try:
        if args.commandId != 'SelectCommand':
            _foreign_end = time.monotonic()
    except Exception:
        pass


def _on_key_event(args) -> None:
    if _dispatch is None:
        return
    try:
        key = json.loads(args.additionalInfo or '{}').get('key')
    except Exception:
        key = None
    if key:
        _dispatch(key, 'canvas')


# ---------------------------------------------------------------------------
# Watcher thread (Windows)
# ---------------------------------------------------------------------------
def _watch() -> None:
    global _last_esc_down
    user32 = ctypes.windll.user32
    pid = os.getpid()
    previous = {}
    while not _stop.wait(0.025):
        if not _enabled.is_set():
            previous.clear()
            continue
        try:
            hwnd = user32.GetForegroundWindow()
            owner = ctypes.c_ulong(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value != pid:
                previous.clear()
                continue
            watched = [('Escape', _VK_ESCAPE)]
            if _shortcut_vk:
                watched.append(('shortcut', _shortcut_vk))
            for name, vk in watched:
                down = bool(user32.GetAsyncKeyState(vk) & 0x8000)
                if down and not previous.get(name):
                    modifier = (user32.GetAsyncKeyState(_VK_CONTROL) & 0x8000
                                or user32.GetAsyncKeyState(_VK_MENU) & 0x8000)
                    if name == 'Escape':
                        _last_esc_down = time.monotonic()
                    if not (name == 'shortcut' and modifier):
                        app.fireCustomEvent(EVENT_ID, json.dumps({'key': name}))
                previous[name] = down
        except Exception:
            pass

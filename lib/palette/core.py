"""Shared Fusion handles and small helpers for the palette framework."""
import adsk.core

from .. import fusionAddInUtils as futil

try:
    from ... import config
    COMPANY_NAME = config.COMPANY_NAME
    ADDIN_NAME = config.ADDIN_NAME
except Exception:  # pragma: no cover - only outside the add-in package
    COMPANY_NAME, ADDIN_NAME = 'ACME', 'FusionAddIn'

app = adsk.core.Application.get()
ui = app.userInterface


def make_id(name: str) -> str:
    """Unique Fusion id for a command, palette or custom event of this add-in."""
    return f'{COMPANY_NAME}_{ADDIN_NAME}_{name}'


def is_dark() -> bool:
    """True while Fusion uses a dark UI theme."""
    try:
        gp = app.preferences.generalPreferences
        theme = getattr(gp, 'activeUserInterfaceTheme', getattr(gp, 'userInterfaceTheme', 1))
        themes = getattr(adsk.core, 'UserInterfaceThemes', None)
        if themes is not None:
            return theme in (
                getattr(themes, 'DarkBlueUserInterfaceTheme', 2),
                getattr(themes, 'DarkGrayUserInterfaceTheme', 3),
            )
        return theme in (2, 3)
    except Exception:
        return False


class CustomEvent:
    """A Fusion custom event with its handler, released by ``close()``."""

    def __init__(self, event_id: str, callback):
        self.id = event_id
        self._handlers = []
        try:
            app.unregisterCustomEvent(event_id)  # left over from a crashed run
        except Exception:
            pass
        self.event = app.registerCustomEvent(event_id)
        futil.add_handler(self.event, callback, name=event_id, local_handlers=self._handlers)

    def fire(self, data: str = '') -> None:
        app.fireCustomEvent(self.id, data)

    def close(self) -> None:
        try:
            for h in self._handlers:
                self.event.remove(h)
        except Exception:
            pass
        self._handlers.clear()
        try:
            app.unregisterCustomEvent(self.id)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Deferred calls
# ---------------------------------------------------------------------------
# Never change the command state (terminate / start commands, open palettes
# that start picking, ...) from inside a command's own event handler: e.g.
# terminating the running command from its execute event crashes Fusion.
# defer() runs the callback from a custom event, after the current event
# handler has returned.
DEFER_EVENT_ID = make_id('palette_defer')
_defer_event = None
_deferred = []


def _run_deferred(args) -> None:
    calls = list(_deferred)
    _deferred.clear()
    for fn in calls:
        try:
            fn()
        except Exception:
            futil.handle_error('deferred call')


def defer(fn) -> None:
    """Run ``fn`` on the main thread once the current event handler returns."""
    global _defer_event
    if _defer_event is None:
        _defer_event = CustomEvent(DEFER_EVENT_ID, _run_deferred)
    _deferred.append(fn)
    # Fire on every call: one event drains the whole queue and later ones find
    # it empty, so a lost event can never leave calls stuck in the queue.
    _defer_event.fire('')


def shutdown_defer() -> None:
    global _defer_event
    _deferred.clear()
    if _defer_event is not None:
        _defer_event.close()
    _defer_event = None


def refresh_viewport() -> None:
    try:
        app.activeViewport.refresh()
    except Exception:
        pass

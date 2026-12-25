"""Progress pop-up for long work: a small centred palette with a progress bar.

Copy to commands/<name>/progress.py together with progress.html. It is not a
command of its own: no ribbon button and no settings page. The command that
does the work owns it::

    self.popup = ProgressPopup(self.cancel_work, self.value)
    self.popup.start()                              # in start(); stop() in stop()

    self.popup.begin('Exporting', total=len(items)) # opens the pop-up
    self.popup.update(done, 'Bracket', 'Writing STEP')   # before each item
    self.popup.finish(errors)                       # Close (5) counts down without errors

The owner's settings page has a toggle and, shown only while the toggle is on
(``field_visible``), the auto close dropdown. Call ``begin()`` only while
``show_progress`` is on::

    Field('show_progress', BOOL, True, label='Show progress dialog box', hint=...),
    Field('auto_close', CHOICE, '5', label='Auto Close dialog box', hint=...,
          options=AUTO_CLOSE_CHOICES),

    def field_visible(self, key):
        return bool(self.value('show_progress')) if key == 'auto_close' else True

The page is only drawn while Fusion's main thread is free. Handle one item
per custom event and wait ``pause()`` seconds before firing the next one::

    def _next(self):                                # main thread
        timer = threading.Timer(self.popup.pause(), lambda: self.step_event.fire(''))
        timer.daemon = True
        timer.start()                               # cancel it in stop()
"""
from typing import Any, Callable, Sequence

from ...lib.palette import PaletteCommand, make_id, defer
from ...lib.palette import registry

PAINT_SECONDS = 0.15     # time for the page to draw a change before the next item
LOAD_SECONDS = 3.0       # wait for the page to load the first time

AUTO_CLOSE_CHOICES = (('manual', 'Manual'), ('2', '2 sec'), ('5', '5 sec'), ('10', '10 sec'))


class ProgressPopup(PaletteCommand):
    CMD_ID = make_id('myPaletteProgress')
    CMD_NAME = 'My Palette progress'
    HTML = 'progress.html'
    WIDTH, HEIGHT = 340, 260
    MIN_WIDTH, MIN_HEIGHT = 260, 180
    LOCATION = 'center'
    PANEL_ID = None
    CREATES = False
    LIST_IN_GENERAL = False

    def __init__(self, cancel: Callable[[], None], option: Callable[[str], Any]):
        super().__init__()
        self._cancel = cancel        # stops the work after the current item, then calls finish()
        self._option = option        # option(key) -> setting of the owner
        self._opening = False
        self._page_ready = False
        self.data = {}

    def start(self) -> None:
        registry.register(self)      # no command definition: only the owner opens it

    # ---- called by the owner (main thread) ----
    def begin(self, title: str, total: int) -> None:
        self.data = {'active': True, 'title': title, 'item': '', 'step': 'Preparing',
                     'done': 0, 'total': total, 'errors': [], 'cancelled': False}
        self._opening = True
        defer(self._show)            # may be called from a command or page event

    def update(self, done: int, item: str = '', step: str = '') -> None:
        self.data.update(done=done, item=item, step=step)
        self.push()

    def finish(self, errors: Sequence[str] = (), cancelled: bool = False) -> None:
        if not cancelled:
            self.data['done'] = self.data.get('total', 0)
        self.data.update(active=False, step='', errors=list(errors), cancelled=cancelled)
        self.push()

    def pause(self) -> float:
        """Seconds to wait before the next item, so the page can draw."""
        if not (self._opening or self.is_open):
            return 0.0
        return PAINT_SECONDS if self._page_ready else LOAD_SECONDS

    # ---- framework hooks ----
    def _show(self) -> None:
        try:
            self.open()
        finally:
            self._opening = False

    def _act_ready(self, data: dict) -> None:
        super()._act_ready(data)
        self._page_ready = True

    def on_action(self, name: str, data: dict) -> bool:
        if name == 'cancel':
            self._cancel()
        elif name == 'autoClose':
            if not self.data.get('active'):   # new work may have started meanwhile
                self.close()
        else:
            return False
        return True

    def page_data(self) -> dict:
        # 0: no countdown. Also while hidden: the reply to "close" must not start it again.
        seconds = self._option('auto_close')
        wait = 0 if seconds == 'manual' or not self.is_open else int(seconds or 0)
        return dict(self.data, autoClose=wait)

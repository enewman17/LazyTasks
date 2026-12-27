"""Place anywhere in the canvas: a hidden command without a dialog.

``begin(on_move, on_click, on_end)`` starts a command that has no inputs and
``isAutoExecute = False``, so it keeps running without showing a dialog and
reports mouse moves and clicks until the user presses Esc (or ``end()`` is
called). Each callback gets ``(point, args)``: ``point`` is the cursor ray
hit on the plane given to ``begin`` (default: the XY plane through the
origin), ``args`` the ``MouseEventArgs`` for anything else (snapping to
geometry, modifiers).

Usage from a palette (see commands/sampleBlock, "Place in canvas"):

  * start it with ``defer(lambda: begin(...))`` from ``on_action``: starting
    a command changes the command state, which must not happen inside an
    event;
  * keep your own "placing" flag, set when you start and cleared in
    ``on_end``. ``is_active()`` only turns true once Fusion has created the
    command, so it lags right after ``begin``. Send the flag to the page
    through ``page_data()``;
  * draw the cursor ghost and the placed items with custom graphics
    (``Preview``);
  * call ``end()`` before picking a selection field or committing.
"""
from typing import Callable, Optional

import adsk.core

from .core import ui, futil, make_id, defer

CMD_ID = make_id('palette_canvas_place')

_state: Optional[dict] = None
_in_handler = False
_def_handlers = []
_cmd_handlers = []


def begin(on_move: Callable, on_click: Callable, on_end: Optional[Callable] = None,
          plane_origin: Optional[adsk.core.Point3D] = None,
          plane_normal: Optional[adsk.core.Vector3D] = None) -> None:
    global _state
    end()
    _state = {
        'on_move': on_move, 'on_click': on_click, 'on_end': on_end,
        'origin': plane_origin or adsk.core.Point3D.create(0, 0, 0),
        'normal': plane_normal or adsk.core.Vector3D.create(0, 0, 1),
        'running': False,
    }
    _definition().execute()


def is_active() -> bool:
    return bool(_state and _state.get('running'))


def end() -> None:
    """Stop placing (same as Esc). Safe to call from on_move / on_click."""
    if _in_handler:
        defer(end)  # never terminate a command from inside its own event
        return
    try:
        if ui.activeCommand == CMD_ID:
            ui.terminateActiveCommand()
    except Exception:
        pass


def shutdown() -> None:
    global _state
    end()
    _state = None
    d = ui.commandDefinitions.itemById(CMD_ID)
    if d:
        d.deleteMe()
    _def_handlers.clear()
    _cmd_handlers.clear()


def ray_to_plane(args: adsk.core.MouseEventArgs, origin: adsk.core.Point3D,
                 normal: adsk.core.Vector3D) -> Optional[adsk.core.Point3D]:
    """Point where the cursor ray meets the plane (None if parallel)."""
    vp = args.viewport
    near = vp.viewToModelSpace(args.viewportPosition)
    cam = vp.camera
    if cam.cameraType == adsk.core.CameraTypes.OrthographicCameraType:
        direction = cam.eye.vectorTo(cam.target)
    else:
        direction = cam.eye.vectorTo(near)
        near = cam.eye
    denom = direction.dotProduct(normal)
    if abs(denom) < 1e-12:
        return None
    t = near.vectorTo(origin).dotProduct(normal) / denom
    direction.scaleBy(t)
    p = near.copy()
    p.translateBy(direction)
    return p


# ---------------------------------------------------------------------------
def _definition() -> adsk.core.CommandDefinition:
    d = ui.commandDefinitions.itemById(CMD_ID)
    if d and _def_handlers:
        return d
    if d:
        d.deleteMe()
    d = ui.commandDefinitions.addButtonDefinition(CMD_ID, 'Place', 'Place in the canvas')
    futil.add_handler(d.commandCreated, _on_created, name='canvas place created',
                      local_handlers=_def_handlers)
    return d


def _on_created(args: adsk.core.CommandCreatedEventArgs) -> None:
    cmd = args.command
    cmd.isAutoExecute = False          # no inputs + no auto execute = runs without a dialog
    cmd.isRepeatable = False
    cmd.isExecutedWhenPreEmpted = False
    _cmd_handlers.clear()
    futil.add_handler(cmd.mouseMove, _on_move, name='canvas place move', local_handlers=_cmd_handlers)
    futil.add_handler(cmd.mouseClick, _on_click, name='canvas place click', local_handlers=_cmd_handlers)
    futil.add_handler(cmd.destroy, _on_destroy, name='canvas place destroy', local_handlers=_cmd_handlers)
    if _state is not None:
        _state['running'] = True


def _point(args):
    return ray_to_plane(args, _state['origin'], _state['normal'])


def _call(name: str, args) -> None:
    global _in_handler
    if not _state:
        return
    _in_handler = True
    try:
        _state[name](_point(args), args)
    finally:
        _in_handler = False


def _on_move(args: adsk.core.MouseEventArgs) -> None:
    _call('on_move', args)


def _on_click(args: adsk.core.MouseEventArgs) -> None:
    _call('on_click', args)


def _on_destroy(args: adsk.core.CommandEventArgs) -> None:
    global _state
    s, _state = _state, None
    if s and s.get('on_end'):
        s['on_end']()

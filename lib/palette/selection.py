"""Canvas selection for palettes (no command dialog).

While a palette field is picking, every change of Fusion's active selection
(``ui.activeSelectionChanged``) is handed to the palette that owns the pick.
The palette's accept filter decides which entities the field takes (and may
convert them, e.g. face -> body); afterwards the canvas highlight is set to
exactly the field's items ("re-highlight"), so rejected picks disappear.

Only one field of one palette picks at a time.
"""
from typing import Iterable, List, Optional, Tuple

import adsk.core

from .core import ui, futil

_active: Optional[Tuple[object, str]] = None   # (palette command, field key)
_syncing = False
_handlers = []


def start_hub() -> None:
    futil.add_handler(ui.activeSelectionChanged, _on_changed,
                      name='palette activeSelectionChanged', local_handlers=_handlers)


def stop_hub() -> None:
    global _active
    _active = None
    try:
        for h in _handlers:
            ui.activeSelectionChanged.remove(h)
    except Exception:
        pass
    _handlers.clear()


def start(owner, key: str) -> None:
    """Make ``owner``'s field ``key`` the picking field."""
    global _active
    previous = _active
    _active = (owner, key)
    if previous and previous[0] is not owner:
        try:
            previous[0].picking_taken()
        except Exception:
            futil.handle_error('picking_taken')


def stop(owner=None) -> None:
    global _active
    if _active and (owner is None or _active[0] is owner):
        _active = None


def active() -> Optional[Tuple[object, str]]:
    return _active


def token(entity) -> str:
    """Stable identity of an entity for comparisons."""
    try:
        return entity.entityToken
    except Exception:
        return f'id:{id(entity)}'


def valid(entities: Iterable) -> List:
    out = []
    for e in entities or []:
        try:
            if e is not None and e.isValid:
                out.append(e)
        except Exception:
            pass
    return out


def current() -> List:
    sels = ui.activeSelections
    return [sels.item(i).entity for i in range(sels.count)]


def highlight(entities: Iterable) -> None:
    """Set the canvas selection to exactly ``entities``."""
    global _syncing
    _syncing = True
    try:
        sels = ui.activeSelections
        sels.clear()
        for e in valid(entities):
            try:
                sels.add(e)
            except Exception:
                pass
    except Exception:
        pass
    finally:
        _syncing = False


def _on_changed(args: adsk.core.ActiveSelectionEventArgs) -> None:
    if _active is None or _syncing:
        return
    try:
        if ui.activeCommand != 'SelectCommand':
            return
    except Exception:
        return
    owner, key = _active
    owner.selection_changed(key, current())


# ---------------------------------------------------------------------------
# Accept-filter helpers for PaletteCommand.accept()
# ---------------------------------------------------------------------------
def as_face(entity, planar: bool = False):
    import adsk.fusion
    face = adsk.fusion.BRepFace.cast(entity)
    if face is None:
        return None
    if planar and face.geometry.surfaceType != adsk.core.SurfaceTypes.PlaneSurfaceType:
        return None
    return face


def as_edge(entity, linear: bool = False):
    import adsk.fusion
    edge = adsk.fusion.BRepEdge.cast(entity)
    if edge is None:
        return None
    if linear and edge.geometry.curveType != adsk.core.Curve3DTypes.Line3DCurveType:
        return None
    return edge


def as_body(entity):
    """Body of a picked body, face, edge or vertex."""
    import adsk.fusion
    for cls in (adsk.fusion.BRepBody,):
        b = cls.cast(entity)
        if b:
            return b
    for cls in (adsk.fusion.BRepFace, adsk.fusion.BRepEdge, adsk.fusion.BRepVertex):
        x = cls.cast(entity)
        if x:
            return x.body
    return None

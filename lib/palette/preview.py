"""Palette previews: custom graphics only, never real features."""
from typing import Optional

import adsk.core
import adsk.fusion

from .core import app, refresh_viewport


class Preview:
    """One custom graphics group per palette, replaced on every redraw."""

    def __init__(self):
        self._group: Optional[adsk.fusion.CustomGraphicsGroup] = None

    def begin(self) -> Optional[adsk.fusion.CustomGraphicsGroup]:
        """Clear the old preview and return an empty group to draw in."""
        self.clear(refresh=False)
        design = adsk.fusion.Design.cast(app.activeProduct)
        if design is None:
            return None
        self._group = design.rootComponent.customGraphicsGroups.add()
        return self._group

    def end(self) -> None:
        refresh_viewport()

    def clear(self, refresh: bool = True) -> None:
        g, self._group = self._group, None
        if g is not None:
            try:
                if g.isValid:
                    g.deleteMe()
            except Exception:
                pass
            if refresh:
                refresh_viewport()

    @staticmethod
    def solid_color(r: int, g: int, b: int):
        """Solid colour effect for preview bodies / meshes (set opacity on the entity)."""
        return adsk.fusion.CustomGraphicsSolidColorEffect.create(adsk.core.Color.create(r, g, b, 255))

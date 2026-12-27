"""The add-in's own ribbon tab (ids and names in ``config.py``).

``create()`` must run before the commands start: ``PaletteCommand`` looks its
panel up by id. ``remove()`` runs after they have removed their buttons.
"""
import adsk.core

from .. import config


def _tabs() -> adsk.core.ToolbarTabs:
    ui = adsk.core.Application.get().userInterface
    return ui.workspaces.itemById(config.WORKSPACE_ID).toolbarTabs


def create() -> None:
    """Add the tab and its panel; anything left by an earlier run is reused."""
    tabs = _tabs()
    tab = tabs.itemById(config.TAB_ID) or tabs.add(config.TAB_ID, config.TAB_NAME)
    if not tab.toolbarPanels.itemById(config.PANEL_ID):
        tab.toolbarPanels.add(config.PANEL_ID, config.PANEL_NAME)


def remove() -> None:
    """Delete the panel and the tab."""
    tab = _tabs().itemById(config.TAB_ID)
    if not tab:
        return
    panel = tab.toolbarPanels.itemById(config.PANEL_ID)
    if panel:
        panel.deleteMe()
    tab.deleteMe()

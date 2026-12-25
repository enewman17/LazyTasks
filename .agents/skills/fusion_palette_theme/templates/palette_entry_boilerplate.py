"""
Autodesk Fusion 360 Palette Command Entry Boilerplate
Adapted from Caliper's production architecture.

Key features:
1. Palette creation with showCloseButton=False for custom branded header.
2. 1-pixel size nudge workaround to eliminate embedded Chromium blank layout bug.
3. Dual light/dark theme synchronization reading active user interface preferences.
4. Two-way event passing via palette.incomingFromHTML and palette.sendInfoToHTML.
5. Defensive handler tracking and complete cleanup upon termination.
"""

import os
import json
import adsk.core
import adsk.fusion
from ... import config
from ...lib.fusionAddInUtils import general_utils as futil

# Unique identifiers
CMD_ID = f'{config.COMPANY_NAME}_{config.ADDIN_NAME}_paletteCommand'
CMD_NAME = 'Palette Command'
CMD_DESCRIPTION = 'Show custom branded HTML palette'

PALETTE_ID = f'{config.COMPANY_NAME}_{config.ADDIN_NAME}_palette'
PALETTE_WIDTH = 389
PALETTE_TARGET_WIDTH = 390
PALETTE_HEIGHT = 650
PALETTE_MIN_SIZE = (320, 420)

_FOLDER = os.path.dirname(os.path.abspath(__file__))
PANEL_HTML = os.path.join(_FOLDER, 'resources', 'html', 'panel.html')

# Global references (cleaned up in stop)
app = adsk.core.Application.get()
ui = app.userInterface

cmd_handlers = []
palette_handlers = []
_current_state = {
    'view': 'main',
    'activeTab': 'measure',
    'dark': False,
    'message': None
}


def _html_file_path() -> str:
    """Return normalized file path for the palette HTML."""
    return os.path.abspath(PANEL_HTML).replace('\\', '/')


def _is_dark_theme() -> bool:
    """Check if Fusion is currently using a Dark UI theme."""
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


def _nudge_palette_size(palette: adsk.core.Palette):
    """
    Workaround for Autodesk Fusion's embedded Chromium renderer.
    Slightly adjusting width forces CEF to trigger an initial repaint/reflow.
    """
    if not palette:
        return
    try:
        if palette.width == PALETTE_WIDTH:
            palette.setSize(PALETTE_TARGET_WIDTH, palette.height)
    except Exception:
        pass


def start():
    """Register command definition and add UI button."""
    cmd_def = ui.commandDefinitions.addButtonDefinition(
        CMD_ID,
        CMD_NAME,
        CMD_DESCRIPTION,
        os.path.join(_FOLDER, 'resources', '')
    )
    futil.add_handler(cmd_def.commandCreated, _command_created, local_handlers=cmd_handlers)

    # Add button to TARGET panel (e.g., Solid Modify or Inspect panel)
    workspace = ui.workspaces.itemById('FusionSolidEnvironment')
    panel = workspace.toolbarPanels.itemById('InspectPanel')
    if panel and not panel.controls.itemById(CMD_ID):
        panel.controls.addCommand(cmd_def)


def stop():
    """Unregister UI controls, delete palette, and purge memory references."""
    global cmd_handlers, palette_handlers
    try:
        palette = ui.palettes.itemById(PALETTE_ID)
        if palette:
            palette.deleteMe()
    except Exception:
        pass

    palette_handlers.clear()
    cmd_handlers.clear()

    # Remove UI control & definition
    try:
        workspace = ui.workspaces.itemById('FusionSolidEnvironment')
        panel = workspace.toolbarPanels.itemById('InspectPanel')
        ctrl = panel.controls.itemById(CMD_ID) if panel else None
        if ctrl:
            ctrl.deleteMe()
        cmd_def = ui.commandDefinitions.itemById(CMD_ID)
        if cmd_def:
            cmd_def.deleteMe()
    except Exception:
        pass


def _command_created(args: adsk.core.CommandCreatedEventArgs):
    """Invoked when the user clicks the add-in toolbar button."""
    futil.add_handler(args.command.execute, _command_execute, local_handlers=cmd_handlers)


def _command_execute(args: adsk.core.CommandEventArgs):
    """Show or instantiate the HTML palette."""
    _open_palette()


def _open_palette():
    """Instantiate the palette if missing, or restore visibility."""
    global palette_handlers
    palette = ui.palettes.itemById(PALETTE_ID)
    html_file = _html_file_path()

    if palette is None:
        palette_handlers.clear()
        palette = ui.palettes.add(
            PALETTE_ID,
            CMD_NAME,
            html_file,
            True,   # isVisible
            False,  # showCloseButton=False (prevents native Fusion bottom OK bar)
            True,   # isResizable
            PALETTE_WIDTH,
            PALETTE_HEIGHT,
            True    # useNewWebBrowser (Chromium CEF)
        )
        palette.setMinimumSize(*PALETTE_MIN_SIZE)
        futil.add_handler(palette.incomingFromHTML, _on_html_event, local_handlers=palette_handlers)
        futil.add_handler(palette.closed, _on_palette_closed, local_handlers=palette_handlers)
    else:
        if not palette.htmlFileURL or not palette.htmlFileURL.endswith('panel.html'):
            palette.htmlFileURL = html_file
        palette.isVisible = True

    _nudge_palette_size(palette)
    _push_state()


def _push_state(palette: adsk.core.Palette = None):
    """Send current Python state to the HTML palette via JSON."""
    if palette is None:
        palette = ui.palettes.itemById(PALETTE_ID)
    if palette and palette.isValid:
        _current_state['dark'] = _is_dark_theme()
        palette.sendInfoToHTML('state', json.dumps(_current_state))


def _on_html_event(args: adsk.core.HTMLEventArgs):
    """
    Handle actions sent from HTML via adsk.fusionSendData(action, data).
    Assign JSON string to args.returnData to reply synchronously to JS.
    """
    action = args.action
    data = json.loads(args.data) if args.data else {}
    palette = ui.palettes.itemById(PALETTE_ID)

    if action == 'ready':
        _nudge_palette_size(palette)
        _current_state['dark'] = _is_dark_theme()
        args.returnData = json.dumps(_current_state)
        return

    if action == 'closePalette':
        if palette and palette.isValid:
            palette.isVisible = False
        return

    if action == 'toggleView':
        view = data.get('view', 'main')
        _current_state['view'] = 'main' if _current_state.get('view') == view else view
        args.returnData = json.dumps(_current_state)
        return

    if action == 'doneView':
        _current_state['view'] = 'main'
        args.returnData = json.dumps(_current_state)
        return

    if action == 'setTab':
        tab = data.get('tab', 'measure')
        _current_state['activeTab'] = tab
        args.returnData = json.dumps(_current_state)
        return

    if action == 'actionPrimary':
        # Execute business logic on the Fusion thread
        _current_state['message'] = 'Action executed successfully!'
        args.returnData = json.dumps(_current_state)
        return

    # Default fallback: return current state
    args.returnData = json.dumps(_current_state)


def _on_palette_closed(args: adsk.core.UserInterfaceGeneralEventArgs):
    """Clean up state when palette is closed."""
    pass

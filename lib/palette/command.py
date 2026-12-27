"""PaletteCommand: base class of every command palette.

Subclass it, declare the class attributes below and override the hooks you
need. The module of the command exposes ``CMD_ID``, ``CMD_NAME``,
``start()`` and ``stop()``::

    class MyPalette(PaletteCommand):
        CMD_ID = make_id('myPalette')
        CMD_NAME = 'My Palette'
        FIELDS = [Field('width', LENGTH, 50.0, label='Width', minimum=0.1)]
        def build(self, ctx): ...

    command = MyPalette()
    CMD_ID, CMD_NAME = command.CMD_ID, command.CMD_NAME
    def start(): command.start()
    def stop(): command.stop()

Page protocol (palette.js <-> Python): the page sends actions with
``adsk.fusionSendData(action, json)`` and gets the full state back as the
reply; Python pushes the state with ``sendInfoToHTML('state', json)`` after
changes that do not come from the page (selection, create finished).
"""
import dataclasses
import inspect
import json
import os
from typing import Any, Dict, List, Optional, Tuple

import adsk.core
import adsk.fusion

from .core import app, ui, futil, is_dark, defer
from .fields import (Field, LENGTH, NUMBER, BOOL, CHOICE, TEXT, SELECTION, LIST,
                     step_fields, unique_keys)
from . import units, settings, general, registry, selection, commit, keys
from .preview import Preview

PALETTE_WINDOW = 'Palette window'
INPUT_STEPS = 'Input steps'
SELECTION_SETTINGS = 'Selection'

LOCATIONS = (('top-left', 'Top-Left'), ('top-right', 'Top-Right'),
             ('bottom-right', 'Bottom-Right'), ('bottom-left', 'Bottom-Left'))
EDGE_MARGIN = 12                  # px between a palette and the edges of the canvas


class PaletteCommand:
    # ---- identity ----
    CMD_ID: str = ''
    CMD_NAME: str = ''
    CMD_DESCRIPTION: str = ''
    SHORT_NAME: str = ''              # tab text when CMD_NAME is too long

    # ---- page and window ----
    HTML: str = 'palette.html'        # relative to the command folder
    WIDTH: int = 360                  # measured default size (px)
    HEIGHT: int = 560
    MIN_WIDTH: int = 260
    MIN_HEIGHT: int = 220
    LOCATION: str = 'bottom-right'    # corner of the canvas (LOCATIONS, a setting) or 'center' (fixed)

    # ---- ribbon button (PANEL_ID None = no button) ----
    WORKSPACE_ID: str = 'FusionSolidEnvironment'
    PANEL_ID: Optional[str] = 'SolidScriptsAddinsPanel'
    COMMAND_BESIDE_ID: str = ''
    IS_PROMOTED: bool = False
    ICON_FOLDER: str = 'resources'

    # ---- schema ----
    SETTINGS_NAME: str = ''           # <name>.jsonc; default: last part of CMD_ID
    SETTINGS_OPTIONS: Dict[str, List[Field]] = {}   # own settings categories
    FIELDS: List[Field] = []          # main-view inputs
    PICK_KEY: Optional[str] = None    # main selection field

    # ---- create ----
    CREATES: bool = True              # has a Create button (and a commit)
    TIMELINE_LABEL: Optional[str] = None
    TIMELINE_GROUP_ALL: bool = False
    LIST_IN_GENERAL: bool = True      # listed in General Settings "keep open"

    # ------------------------------------------------------------------
    def __init__(self):
        if not self.CMD_ID or not self.CMD_NAME:
            raise ValueError(f'{type(self).__name__}: set CMD_ID and CMD_NAME')
        self.folder = os.path.dirname(os.path.abspath(inspect.getfile(type(self))))
        self.palette_id = self.CMD_ID + '_palette'

        self.inputs: List[Field] = [dataclasses.replace(f, category=None) for f in self.FIELDS]
        window = [
            Field('win_width', NUMBER, self.WIDTH, label='Default width (px)', integer=True,
                  minimum=self.MIN_WIDTH, maximum=4000, step=10, category=PALETTE_WINDOW,
                  hint='Width the palette opens with'),
            Field('win_height', NUMBER, self.HEIGHT, label='Default height (px)', integer=True,
                  minimum=self.MIN_HEIGHT, maximum=4000, step=10, category=PALETTE_WINDOW,
                  hint='Height the palette opens with'),
        ]
        if self.LOCATION in dict(LOCATIONS):
            window.append(Field('win_location', CHOICE, self.LOCATION, label='Open palette location',
                                options=LOCATIONS, category=PALETTE_WINDOW,
                                hint='Corner of the canvas the palette opens in'))
        own = []
        for title, fields in self.SETTINGS_OPTIONS.items():
            own.append((title, [dataclasses.replace(f, category=title) for f in fields]))
        steps = step_fields(self.inputs)
        picks = []
        if self.PICK_KEY:
            picks = [
                Field('sel_on_open', BOOL, True, label='Select when opened', category=SELECTION_SETTINGS,
                      hint='Start selecting in the canvas when the palette opens'),
                Field('sel_key', BOOL, True, label='Key to select', category=SELECTION_SETTINGS,
                      hint='The selection shortcut (General Settings) starts selecting when no box is active'),
                Field('sel_esc', BOOL, True, label='Esc clears selection', category=SELECTION_SETTINGS,
                      hint='Esc clears the current selection and keeps selecting; Esc again ends selecting. '
                           'Off: Esc ends selecting and keeps the selection'),
            ]
        all_fields = self.inputs + window + [f for _, fs in own for f in fs] + steps + picks
        unique_keys(all_fields)
        self.fields: Dict[str, Field] = {f.key: f for f in all_fields}
        self.step_keys = [f.key for f in steps]
        self.own_categories = [t for t, _ in own]

        categories: List[Tuple[str, Optional[List[Field]]]] = [(PALETTE_WINDOW, window)]
        categories += own
        if steps:
            categories.append((INPUT_STEPS, steps))
        if picks:
            categories.append((SELECTION_SETTINGS, picks))
        if any(f.persist and not f.always_default and f.kind != SELECTION for f in self.inputs):
            categories += [(settings.USER_DEFAULTS, None), (settings.LAST_USED, None)]
        name = self.SETTINGS_NAME or self.CMD_ID.split('_')[-1]
        self.store = settings.store(name, categories, value_fields=self.inputs)

        self.values: Dict[str, Any] = {}
        self.errors: Dict[str, dict] = {}
        self.selections: Dict[str, list] = {f.key: [] for f in all_fields if f.kind == SELECTION}
        self.picking: Optional[str] = None
        self._pick_full_key: Optional[str] = None
        self.text_focus = False
        self.busy: Optional[str] = None
        self.tab: Optional[str] = None
        self.preview = Preview()
        self._toast: Optional[dict] = None
        self._handlers = []
        self._cmd_handlers = []
        self._palette_handlers = []
        self._load_values()

    # ==================================================================
    # Hooks (override in subclasses)
    # ==================================================================
    def on_open(self) -> None: ...
    def on_close(self) -> None: ...
    def on_change(self, key: str) -> None: ...
    def on_tab(self, tab: str) -> None: ...

    def on_action(self, name: str, data: dict) -> bool:
        """``data-act`` buttons other than commit / close. Return True if handled."""
        return False

    def accept(self, key: str, entity):
        """Selection filter: return the entity to keep (may convert it) or None."""
        return entity

    def on_pick(self, key: str, items: list) -> None: ...

    def on_clear(self, key: str) -> None:
        self.selections[key] = []

    def pick_has_items(self, key: str) -> bool:
        return bool(selection.valid(self.selections.get(key)))

    def selection_text(self, key: str) -> str:
        f = self.fields[key]
        n = len(selection.valid(self.selections.get(key)))
        if n == 0:
            return 'None selected'
        return f'{n} {f.noun[0] if n == 1 else f.noun[1]}'

    def field_visible(self, key: str) -> bool:
        return True

    def field_enabled(self, key: str) -> bool:
        return True

    def can_create(self) -> Tuple[bool, str]:
        return True, ''

    def create_warnings(self) -> List[str]:
        """Problems that may spoil the build; asked "Build anyway?" before the commit."""
        return []

    def commit_jobs(self) -> list:
        """One callable(ctx) per undo step. Default: ``[self.build]``."""
        return [self.build]

    def build(self, ctx: commit.CommitContext):
        raise NotImplementedError(f'{type(self).__name__}.build')

    def combine_results(self, results: list) -> str:
        return f'{self.CMD_NAME}: created'

    def close_after_commit(self, results: list) -> bool:
        return True

    def after_commit(self, results: list) -> None:
        """Palette stays open after Create: drop entities the build replaced."""
        for key, items in self.selections.items():
            self.selections[key] = selection.valid(items)

    def update_preview(self) -> None:
        """Redraw the preview (custom graphics via ``self.preview``)."""

    def page_data(self) -> dict:
        """Extra command-specific data for the page (``state.extra``)."""
        return {}

    def on_general_changed(self) -> None:
        p = self.host
        if p:
            self._apply_docking(p)
        self.update_preview()
        self.push()

    # ==================================================================
    # Window
    # ==================================================================
    @property
    def host(self) -> Optional[adsk.core.Palette]:
        """The palette that shows this command's page (never store it)."""
        try:
            p = ui.palettes.itemById(self.palette_id)
            return p if p and p.isValid else None
        except Exception:
            return None

    @property
    def is_open(self) -> bool:
        p = self.host
        return bool(p and p.isVisible)

    def _apply_docking(self, p: adsk.core.Palette) -> None:
        try:
            if general.get('dockable'):
                p.dockingOption = adsk.core.PaletteDockingOptions.PaletteDockOptionsToVerticalAndHorizontal
            else:
                p.dockingOption = adsk.core.PaletteDockingOptions.PaletteDockOptionsNone
                if p.dockingState != adsk.core.PaletteDockingStates.PaletteDockStateFloating:
                    p.dockingState = adsk.core.PaletteDockingStates.PaletteDockStateFloating
        except Exception:
            futil.log(f'{self.CMD_NAME}: docking option not applied')

    # ==================================================================
    # Lifecycle
    # ==================================================================
    def start(self) -> None:
        registry.register(self)
        d = ui.commandDefinitions.itemById(self.CMD_ID)
        if d:
            d.deleteMe()
        icons = os.path.join(self.folder, self.ICON_FOLDER, '')
        d = ui.commandDefinitions.addButtonDefinition(
            self.CMD_ID, self.CMD_NAME, self.CMD_DESCRIPTION or self.CMD_NAME,
            icons if os.path.isdir(icons) else '')
        futil.add_handler(d.commandCreated, self._on_created, name=f'{self.CMD_ID} created',
                          local_handlers=self._handlers)
        panel = self._panel()
        if panel is not None and not panel.controls.itemById(self.CMD_ID):
            ctrl = panel.controls.addCommand(d, self.COMMAND_BESIDE_ID or '', False)
            ctrl.isPromoted = self.IS_PROMOTED

    def stop(self) -> None:
        try:
            self.stop_pick()
            self.preview.clear()
            p = self.host
            if p:
                p.deleteMe()
            panel = self._panel()
            ctrl = panel.controls.itemById(self.CMD_ID) if panel else None
            if ctrl:
                ctrl.deleteMe()
            d = ui.commandDefinitions.itemById(self.CMD_ID)
            if d:
                d.deleteMe()
            commit.forget(self)
        finally:
            self._handlers.clear()
            self._cmd_handlers.clear()
            self._palette_handlers.clear()
            registry.unregister(self)

    def _panel(self):
        if not self.PANEL_ID:
            return None
        ws = ui.workspaces.itemById(self.WORKSPACE_ID)
        return ws.toolbarPanels.itemById(self.PANEL_ID) if ws else None

    def _on_created(self, args: adsk.core.CommandCreatedEventArgs) -> None:
        self._cmd_handlers.clear()
        # Open after the button command has ended: opening starts picking and
        # changes the selection, which must not happen inside the command.
        futil.add_handler(args.command.execute, lambda a: defer(self.open),
                          name=f'{self.CMD_ID} execute', local_handlers=self._cmd_handlers)

    def open(self) -> None:
        width = int(self.values.get('win_width') or self.WIDTH)
        height = int(self.values.get('win_height') or self.HEIGHT)
        p = self.host
        if p is None:
            url = os.path.join(self.folder, self.HTML).replace('\\', '/')
            self._palette_handlers.clear()
            p = ui.palettes.add(self.palette_id, self.CMD_NAME, url, True, False, True,
                                width, height, True)
            p.setMinimumSize(self.MIN_WIDTH, self.MIN_HEIGHT)
            futil.add_handler(p.incomingFromHTML, self._on_html, name=f'{self.CMD_ID} html',
                              local_handlers=self._palette_handlers)
            futil.add_handler(p.closed, self._on_closed, name=f'{self.CMD_ID} closed',
                              local_handlers=self._palette_handlers)
        else:
            p.isVisible = True
        self._apply_docking(p)
        if p.dockingState == adsk.core.PaletteDockingStates.PaletteDockStateFloating:
            p.setSize(width, height)
            self._place(p, width, height)
        self._load_values()
        self.text_focus = False
        registry.touch(self)
        self.on_open()
        if self.PICK_KEY and self.values.get('sel_on_open'):
            self.pick(self.PICK_KEY)
        self.update_preview()
        self.push()

    def _place(self, p: adsk.core.Palette, width: int, height: int) -> None:
        """Move a floating palette to its corner (or the centre) of the canvas."""
        try:
            view = app.activeViewport
            if view is None:
                return                      # no document open: Fusion's own position
            a = view.viewToScreen(adsk.core.Point2D.create(0, 0))
            b = view.viewToScreen(adsk.core.Point2D.create(view.width, view.height))
            if a is None or b is None:
                return
            where = self.values.get('win_location') or self.LOCATION
            if where == 'center':
                left, top = (a.x + b.x - width) / 2, (a.y + b.y - height) / 2
            else:
                left = a.x + EDGE_MARGIN if where.endswith('left') else b.x - width - EDGE_MARGIN
                top = a.y + EDGE_MARGIN if where.startswith('top') else b.y - height - EDGE_MARGIN
            # Larger than the canvas: keep the header with the close button in view.
            p.setPosition(int(max(left, a.x)), int(max(top, a.y)))
        except Exception:
            futil.log(f'{self.CMD_NAME}: palette position not applied')

    def close(self) -> None:
        self._cleanup()
        p = self.host
        if p:
            p.isVisible = False
        registry.update_watch()

    def _on_closed(self, args) -> None:
        self._cleanup()
        registry.update_watch()

    def _cleanup(self) -> None:
        had_items = any(self.selections.values())
        self.stop_pick()
        self._pick_full_key = None
        self.preview.clear()
        for key in self.selections:
            self.selections[key] = []
        if had_items:
            selection.highlight([])
        self.text_focus = False
        try:
            self.on_close()
        except Exception:
            futil.handle_error(f'{self.CMD_NAME}: on_close')

    # ==================================================================
    # Values
    # ==================================================================
    def value(self, key: str) -> Any:
        return self.values.get(key)

    def _default_for(self, f: Field) -> Any:
        if not f.is_option and f.persist and not f.always_default:
            return self.store.get(settings.USER_DEFAULTS, f.key, f.default)
        return f.default

    def _load_values(self) -> None:
        self.errors.clear()
        for f in self.fields.values():
            if f.kind == SELECTION:
                continue
            if f.is_option:
                v = self.store.get(f.category, f.key, f.default)
            elif f.always_default or not f.persist:
                v = f.default
            elif self.store.has(settings.USER_DEFAULTS, f.key):
                v = self.store.get(settings.USER_DEFAULTS, f.key)
            else:
                v = self.store.get(settings.LAST_USED, f.key, f.default)
            self.values[f.key] = self._coerce(f, v)

    @staticmethod
    def _coerce(f: Field, v: Any) -> Any:
        try:
            if f.kind in (LENGTH, NUMBER):
                if v is None:
                    return f.default
                return int(round(float(v))) if f.integer else float(v)
            if f.kind == BOOL:
                return bool(v)
            if f.kind == CHOICE:
                allowed = [o[0] for o in f.options]
                return v if v in allowed else f.default
            if f.kind == TEXT:
                return '' if v is None else str(v)
            if f.kind == LIST:
                return list(v) if isinstance(v, (list, tuple)) else list(f.default or [])
        except (TypeError, ValueError):
            return f.default
        return v

    def length_format(self, f: Field) -> units.LengthFormat:
        return units.current_format(f.unit)

    def display(self, key: str) -> str:
        f = self.fields[key]
        v = self.values.get(key)
        if f.kind == LENGTH:
            return self.length_format(f).format(v)
        if f.kind == NUMBER:
            return units.format_number(v, f.integer)
        if f.kind == CHOICE:
            return dict(f.options).get(v, str(v))
        if f.kind == TEXT:
            return v or ''
        return ''

    def _format_limit(self, f: Field, v: float) -> str:
        if f.kind == LENGTH:
            return self.length_format(f).format(v)
        return units.format_number(v, f.integer)

    def set_value(self, key: str, raw: Any) -> bool:
        """Set a field from page input. Rejected input keeps its text, flags the box
        and blocks Create; it is never silently replaced."""
        f = self.fields.get(key)
        if f is None or f.kind == SELECTION:
            return False
        label = f.label or key
        if f.numeric:
            text = str(raw)
            try:
                if f.kind == LENGTH:
                    v = self.length_format(f).parse(text, evaluate=units.evaluate_expression)
                else:
                    v = units.parse_number(text, f.integer)
                if f.minimum is not None and v < f.minimum - 1e-9:
                    raise ValueError(f'must be at least {self._format_limit(f, f.minimum)}')
                if f.maximum is not None and v > f.maximum + 1e-9:
                    raise ValueError(f'must be at most {self._format_limit(f, f.maximum)}')
            except ValueError as exc:
                self.errors[key] = {'text': text, 'message': str(exc)}
                self.toast(f'{label}: {exc}', 'error')
                return False
        elif f.kind == TEXT:
            v = '' if raw is None else str(raw)
            if f.max_length:
                v = v[:f.max_length]
        else:
            v = self._coerce(f, raw)
        self._assign(f, v)
        return True

    def _assign(self, f: Field, v: Any) -> None:
        self.errors.pop(f.key, None)
        self.values[f.key] = v
        if f.is_option:
            self.store.set(f.category, f.key, v)
        elif f.persist and not f.always_default:
            self.store.set(settings.LAST_USED, f.key, v)
        self.on_change(f.key)
        self.update_preview()

    def reset(self, key: str) -> None:
        """Restore the default and forget the saved value."""
        f = self.fields.get(key)
        if f is None:
            return
        if f.kind == SELECTION:
            self.clear_selection(key)
            return
        self.errors.pop(key, None)
        self.values[key] = self._coerce(f, self._default_for(f))
        if f.is_option:
            self.store.remove(f.category, key)
        else:
            self.store.remove(settings.LAST_USED, key)
        self.on_change(key)
        self.update_preview()

    def step_for(self, f: Field) -> float:
        step = None
        if f.step_setting:
            step = self.values.get(f.step_setting)
        if not step and f.step:
            step = f.step
        if not step and f.kind == LENGTH:
            fmt = self.length_format(f)
            step = general.get('step_imperial' if fmt.is_imperial else 'step_metric')
        if not step or step <= 0:
            step = 1.0
        return float(step)

    def spin(self, key: str, direction: int) -> None:
        f = self.fields.get(key)
        if f is None or not f.numeric:
            return
        v = float(self.values.get(key) or 0.0) + (1 if direction > 0 else -1) * self.step_for(f)
        if f.minimum is not None:
            v = max(v, f.minimum)
        if f.maximum is not None:
            v = min(v, f.maximum)
        if f.integer:
            v = int(round(v))
        self._assign(f, v)

    # ==================================================================
    # Selection
    # ==================================================================
    def pick(self, key: str) -> None:
        f = self.fields.get(key)
        if f is None or f.kind != SELECTION:
            return
        # Never terminate the active command here (this may run inside a
        # command event). Picks are taken once Fusion is back in selection.
        self.picking = key
        self._pick_full_key = None
        selection.start(self, key)
        selection.highlight(self.selections.get(key, []))

    def stop_pick(self, full: bool = False) -> None:
        if self.picking:
            key = self.picking
            selection.stop(self)
            self.picking = None
            self._pick_full_key = key if full else None

    def picking_taken(self) -> None:
        """Another palette started picking."""
        self.picking = None
        self.push()

    def clear_selection(self, key: str) -> None:
        self.on_clear(key)
        if self._pick_full_key == key:
            self._pick_full_key = None
        selection.highlight(self.selections.get(key, []))
        self.update_preview()

    def selection_changed(self, key: str, current: list) -> None:
        """Called by the selection hub for the picking field."""
        items = selection.valid(self.selections.get(key, []))
        item_tokens = [selection.token(e) for e in items]
        cur_tokens = [selection.token(e) for e in current]
        if set(cur_tokens) == set(item_tokens):
            return
        if not current:
            if not keys.WATCHER_AVAILABLE:
                registry.dispatch_key('Escape', 'canvas')
            elif not keys.esc_recent():
                selection.highlight(items)  # click in empty space: keep the field
            return  # Esc is handled by handle_escape()
        f = self.fields[key]
        limit = int(f.maximum) if f.maximum else None
        added = [e for e, t in zip(current, cur_tokens) if t not in item_tokens]
        removed = set(item_tokens) - set(cur_tokens)
        changed = False
        if removed and not added:  # Ctrl / Shift click took items off
            items = [e for e, t in zip(items, item_tokens) if t not in removed]
            changed = True
        for e in added:
            conv = self.accept(key, e)
            if conv is None:
                continue
            t = selection.token(conv)
            if t in [selection.token(x) for x in items]:
                continue
            if limit == 1:
                items = [conv]
            elif limit and len(items) >= limit:
                break
            else:
                items.append(conv)
            changed = True
        self.selections[key] = items
        selection.highlight(items)
        if changed:
            self.on_pick(key, items)
            if limit and len(items) >= limit:
                self.stop_pick(full=True)
            self.update_preview()
        self.push()

    def handle_escape(self) -> None:
        """Esc: clear the current field and keep picking; Esc again ends picking.
        With "Esc clears selection" off: end picking, keep the selection."""
        key = self.picking or self._pick_full_key
        if not key:
            return
        if self.values.get('sel_esc', True):
            if self.picking is None:            # a full selection had ended picking
                self.clear_selection(key)
                self.pick(key)
            elif self.pick_has_items(key):
                self.clear_selection(key)
            else:
                self.stop_pick()
        else:
            self.stop_pick()
            self._pick_full_key = None
            selection.highlight(self.selections.get(key, []))
        self.push()

    def shortcut_pick(self) -> None:
        if self.PICK_KEY and self.values.get('sel_key', True) and not self.picking:
            self.pick(self.PICK_KEY)
            self.push()

    # ==================================================================
    # Create
    # ==================================================================
    def create_allowed(self) -> Tuple[bool, str]:
        if self.busy:
            return False, self.busy
        for key, err in self.errors.items():
            if self.field_visible(key):
                f = self.fields[key]
                return False, f'{f.label or key}: {err["message"]}'
        for f in self.fields.values():
            if f.kind == SELECTION and f.minimum and self.field_visible(f.key):
                if len(selection.valid(self.selections.get(f.key))) < f.minimum:
                    return False, f'Select {f.label.lower() if f.label else f.noun[1]}'
        return self.can_create()

    def confirm_build(self, problems: List[str], progress=None) -> bool:
        """Ask "Build anyway?" for problems that do not stop the build."""
        if not problems:
            return True
        if progress is not None:
            try:
                progress.hide()
            except Exception:
                pass
        text = '\n'.join(f'- {p}' for p in problems) + '\n\nBuild anyway?'
        answer = ui.messageBox(text, self.CMD_NAME,
                               adsk.core.MessageBoxButtonTypes.YesNoButtonType,
                               adsk.core.MessageBoxIconTypes.WarningIconType)
        return answer == adsk.core.DialogResults.DialogYes

    def commit(self) -> None:
        ok, reason = self.create_allowed()
        if not ok:
            self.toast(reason or 'Not ready to create', 'error')
            return
        warnings = self.create_warnings()
        if warnings and not self.confirm_build(warnings):
            return
        jobs = self.commit_jobs()
        if not jobs:
            return
        self.stop_pick()
        self._pick_full_key = None
        self.preview.clear()
        self.busy = 'Creating...'
        commit.run_as_command(self, jobs, self._commit_done)

    def _commit_done(self, results: list, error: Optional[str]) -> None:
        self.busy = None
        if error:
            self.toast(f'{self.CMD_NAME}: {error}', 'error')
            self.update_preview()
            self.push()
            return
        self.toast(self.combine_results(results), 'ok')
        if self.close_after_commit(results) and not general.keeps_open(self.CMD_ID):
            self.close()
            return
        self.after_commit(results)
        if self.PICK_KEY:
            selection.highlight(self.selections.get(self.PICK_KEY, []))
        self.update_preview()
        self.push()

    # ==================================================================
    # Page bridge
    # ==================================================================
    def toast(self, text: str, kind: str = 'ok') -> None:
        self._toast = {'text': text, 'kind': kind}

    def push(self) -> None:
        p = self.host
        if p and p.isVisible:
            try:
                p.sendInfoToHTML('state', json.dumps(self.state()))
            except Exception:
                futil.handle_error(f'{self.CMD_NAME}: push')

    def state(self) -> dict:
        fields = {}
        for key, f in self.fields.items():
            entry = {
                'kind': f.kind, 'label': f.label, 'hint': f.hint,
                'visible': bool(self.field_visible(key)), 'enabled': bool(self.field_enabled(key)),
            }
            if f.kind == SELECTION:
                n = len(selection.valid(self.selections.get(key)))
                entry.update(value=n, count=n, text=self.selection_text(key))
            else:
                err = self.errors.get(key)
                v = self.values.get(key)
                entry.update(
                    value=v,
                    text=err['text'] if err else self.display(key),
                    error=err['message'] if err else None,
                    spin=f.numeric,
                    isDefault=(v == self._coerce(f, self._default_for(f))),
                )
                if f.kind == CHOICE:
                    entry['options'] = [{'value': a, 'label': b} for a, b in f.options]
            fields[key] = entry
        ok, reason = self.create_allowed()
        p = self.host
        toast, self._toast = self._toast, None
        return {
            'id': self.CMD_ID,
            'name': self.CMD_NAME,
            'shortName': self.SHORT_NAME or self.CMD_NAME,
            'dark': is_dark(),
            'tab': self.tab,
            'mainPick': self.PICK_KEY,
            'picking': self.picking,
            'busy': bool(self.busy),
            'busyText': self.busy or '',
            'creates': self.CREATES,
            'canCreate': ok,
            'createBlocked': reason,
            'fields': fields,
            'sections': {
                'selection': bool(self.PICK_KEY),
                'steps': self.step_keys,
                'defaults': any(f.persist and not f.always_default and f.kind != SELECTION
                                for f in self.inputs),
            },
            'hasUserDefaults': bool(self.store.data.get('user_defaults')),
            'window': {
                'width': p.width if p else self.WIDTH,
                'height': p.height if p else self.HEIGHT,
                'measured': [self.WIDTH, self.HEIGHT],
            },
            'general': {
                'enterCreates': bool(general.get('enter_creates')),
                'shortcut': general.get('selection_shortcut') or '',
                'architectural': bool(general.get('architectural')),
            },
            'extra': self.page_data(),
            'toast': toast,
        }

    def _on_html(self, args: adsk.core.HTMLEventArgs) -> None:
        action = args.action
        if action == 'response':  # reply of the page to sendInfoToHTML
            return
        try:
            data = json.loads(args.data) if args.data else {}
        except ValueError:
            data = {}
        if action not in ('focus', 'key', 'ping'):
            registry.touch(self)
        try:
            handler = getattr(self, f'_act_{action}', None)
            if handler is not None:
                handler(data or {})
        except Exception as exc:
            futil.handle_error(f'{self.CMD_NAME}: {action}')
            self.toast(f'{self.CMD_NAME}: {exc}', 'error')
        args.returnData = json.dumps(self.state())

    # ---- page actions ----
    def _act_ready(self, data: dict) -> None:
        p = self.host
        if p and p.dockingState == adsk.core.PaletteDockingStates.PaletteDockStateFloating:
            try:  # Chromium first-paint nudge
                w, h = p.width, p.height
                p.setSize(w + 1, h)
                p.setSize(w, h)
            except Exception:
                pass

    def _act_ping(self, data: dict) -> None:
        pass

    def _act_set(self, data: dict) -> None:
        self.set_value(data.get('key'), data.get('value'))

    def _act_spin(self, data: dict) -> None:
        self.spin(data.get('key'), int(data.get('dir') or 1))

    def _act_reset(self, data: dict) -> None:
        self.reset(data.get('key'))

    def _act_pick(self, data: dict) -> None:
        key = data.get('key')
        if key == '@main':
            key = self.PICK_KEY
        if not key:
            return
        if self.picking == key:
            self.stop_pick()
        else:
            self.pick(key)

    def _act_clear(self, data: dict) -> None:
        key = data.get('key')
        if key in self.selections:
            self.clear_selection(key)

    def _act_act(self, data: dict) -> None:
        name = data.get('name')
        if name == 'commit':
            self.commit()
        elif name == 'close':
            self.close()
        elif not self.on_action(name, data.get('data') or {}):
            futil.log(f'{self.CMD_NAME}: unhandled action {name}')

    def _act_close(self, data: dict) -> None:
        self.close()

    def _act_tab(self, data: dict) -> None:
        self.tab = data.get('tab')
        self.on_tab(self.tab)

    def _act_focus(self, data: dict) -> None:
        self.text_focus = bool(data.get('text'))

    def _act_key(self, data: dict) -> None:
        key = data.get('key')
        if data.get('input'):
            keys.claim(key)  # the page box used it; count the press once
            return
        registry.touch(self)
        registry.dispatch_key(key, 'page')

    def _act_window(self, data: dict) -> None:
        op = data.get('op')
        if op == 'save':
            p = self.host
            if p:
                self._assign(self.fields['win_width'], int(p.width))
                self._assign(self.fields['win_height'], int(p.height))
                self.toast('Current size saved as default')
        elif op == 'reset':
            self.reset('win_width')
            self.reset('win_height')
            p = self.host
            if p and p.dockingState == adsk.core.PaletteDockingStates.PaletteDockStateFloating:
                p.setSize(self.WIDTH, self.HEIGHT)
        elif op == 'apply':
            p = self.host
            if p and p.dockingState == adsk.core.PaletteDockingStates.PaletteDockStateFloating:
                p.setSize(int(self.values['win_width']), int(self.values['win_height']))

    def _act_defaults(self, data: dict) -> None:
        op = data.get('op')
        if op == 'save':
            for f in self.inputs:
                if f.persist and not f.always_default and f.kind != SELECTION and f.key not in self.errors:
                    self.store.set(settings.USER_DEFAULTS, f.key, self.values.get(f.key), save=False)
            self.store.save()
            self.toast('Current values saved as your defaults')
        elif op == 'clear':
            self.store.clear(settings.USER_DEFAULTS)
            self.toast('Your defaults were cleared')

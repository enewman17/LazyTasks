"""LazyTasks master palette: tabbed 3D-printing tools (Fastener Cutout first).

Fastener Cutout places hexagon nut pockets on a planar face:

  * Single: pick a face, then the preview follows the cursor on that face
    (``canvas_place``), snaps to hole centers and sketch points, and a left
    click cuts. Esc goes back to picking a face.
  * Multiple: pick a face, then hole edges, sketch points or vertices on it;
    Create cuts them all as one feature.
  * Edit: pick a face of an existing cutout to load and update it.

Palette lengths are millimetres. The geometry code (``lib/fasteners``) and the
cutout records saved in the design use centimetres.
"""
import math
from typing import Any, Dict, List, Optional, Tuple

import adsk.core
import adsk.fusion

from ...lib import fusionAddInUtils as futil
from ...lib.fasteners import (
    CutoutPreview,
    NutSpec,
    SnapTarget,
    TargetPlacement,
    collect_snap_targets,
    create_nut_cutout,
    extract_center_on_plane,
    find_cutout_from_entities,
    get_nut_spec,
    list_nut_specs,
    resolve_target_info,
    snap_point_on_face,
    update_nut_cutout,
)
from ...lib.palette import (PaletteCommand, Field, CommitContext, make_id, selection, canvas_place,
                            defer, units, LENGTH, NUMBER, CHOICE, SELECTION)
from ...lib.palette import keys
from ... import config
from ...lib.palette.core import app, ui

Center = Tuple[float, float, float]

FASTENER_TAB = 'fastener_cutout'
TABS = ((FASTENER_TAB, 'Fastener Cutout'), ('heat_inserts', 'Heat Inserts'),
        ('project_box', 'Project Box'), ('parts_library', 'Library'))
CM_PER_MM = 0.1


def _active_design() -> Optional[adsk.fusion.Design]:
    return adsk.fusion.Design.cast(app.activeProduct)


class MasterPalette(PaletteCommand):
    CMD_ID = make_id('masterPalette')
    CMD_NAME = 'LazyTasks'
    CMD_DESCRIPTION = 'Open the LazyTasks 3D-printing toolkit palette.'
    PANEL_ID = config.PANEL_ID        # the add-in's own ribbon tab (lib/ribbon.py)
    IS_PROMOTED = True
    WIDTH, HEIGHT = 400, 660
    MIN_WIDTH, MIN_HEIGHT = 350, 480

    PICK_KEY = 'target_face'
    TIMELINE_LABEL = 'Nut Cutout'

    FIELDS = [
        Field('target_face', SELECTION, label='Target Face', noun=('item', 'items'),
              hint='Planar face (or a circular edge on one) to cut into'),
        Field('edit', SELECTION, label='Edit Existing', maximum=1, noun=('cutout', 'cutouts'),
              hint='Existing LazyTasks cutout to edit'),
        Field('active_tab', CHOICE, FASTENER_TAB, options=TABS),
        Field('placement_mode', CHOICE, 'single', label='Placement',
              options=(('single', 'Single'), ('multiple', 'Multiple'))),
        Field('nut_system', CHOICE, 'metric', label='System',
              options=(('metric', 'Metric'), ('imperial', 'Imperial'))),
        Field('nut_size', CHOICE, 'M3', label='Nut Size',
              options=tuple((s.id, s.label) for s in list_nut_specs())),
        Field('clearance', LENGTH, 0.2, label='Fit Clearance', minimum=0.0, maximum=5.0,
              hint='Across-flats clearance for 3D printing (e.g. 0.2 mm or 0.008 in)'),
        Field('extra_depth', LENGTH, 0.0, label='Depth Offset', minimum=-5.0, maximum=20.0,
              hint='Extra pocket depth beyond the nut height (e.g. 0.2 mm)'),
        Field('angle_deg', NUMBER, 0.0, label='Rotation', minimum=-180.0, maximum=180.0, step=15.0,
              hint='Rotation around the face normal in degrees (-180 to 180)'),
    ]

    def __init__(self):
        super().__init__()
        self.preview = CutoutPreview()
        self.placing = False                       # canvas_place started by this palette
        self._commit_on_end = False                # the click that ended placing cuts
        self._placement: Optional[TargetPlacement] = None
        self._before_drag: Optional[Tuple[Center, str, str]] = None
        self._snap_targets: List[SnapTarget] = []
        self._extra_centers: List[Center] = []     # Add All Holes / loaded cutout
        self._editing: Optional[Dict[str, Any]] = None
        self._undo_handlers: list = []

    # ==================================================================
    # Lifecycle
    # ==================================================================
    def start(self) -> None:
        super().start()
        futil.add_handler(ui.commandStarting, self._on_command_starting,
                          name=f'{self.CMD_ID} commandStarting', local_handlers=self._undo_handlers)

    def stop(self) -> None:
        for h in self._undo_handlers:
            try:
                ui.commandStarting.remove(h)
            except Exception:
                pass
        self._undo_handlers.clear()
        self._end_place()
        super().stop()

    def on_open(self) -> None:
        if self.tab is None:            # the page restores the tab on its first render only
            self.tab = self.value('active_tab')
        if self._editing is not None:   # reopened while editing: the values were reloaded
            self.on_clear('target_face')
        self._apply_pick_limit()

    def on_close(self) -> None:
        self._end_place()
        self._reset_target()

    def on_tab(self, tab: str) -> None:
        self._end_place()
        self.set_value('active_tab', tab)

    def _on_command_starting(self, args: adsk.core.ApplicationCommandEventArgs) -> None:
        """Undo / Redo can remove what the placement refers to: start over."""
        if args.commandId in ('UndoCommand', 'RedoCommand') and self.is_open:
            self._end_place()
            self.preview.clear()        # before the undo, so it adds nothing after it
            defer(self._after_undo)

    def _after_undo(self) -> None:
        if self.is_open and not self.busy:
            self.clear_selection('target_face')
            self.push()

    # ==================================================================
    # Values
    # ==================================================================
    def _is_multi(self) -> bool:
        return self.value('placement_mode') == 'multiple'

    def _apply_pick_limit(self) -> None:
        self.fields['target_face'].maximum = None if self._is_multi() else 1

    def on_change(self, key: str) -> None:
        if key == 'nut_system':
            system = self.value('nut_system')
            current = get_nut_spec(self.value('nut_size'))
            if current is None or current.system != system:
                self._assign(self.fields['nut_size'], list_nut_specs(system)[0].id)
        elif key == 'placement_mode':
            self._apply_pick_limit()
            if self._is_multi():
                self.pick('target_face')
            else:
                # Keep the picked points for a switch back to Multiple
                self._extra_centers = self._centers()
                self.selections['target_face'] = selection.valid(self.selections['target_face'])[:1]
                if self._placement is not None and self._editing is None:
                    self._start_drag()

    def _dimensions(self) -> Tuple[Optional[NutSpec], float, float]:
        """(nut, across flats, pocket depth) in cm."""
        spec = get_nut_spec(self.value('nut_size'))
        if spec is None:
            return None, 0.0, 0.0
        across_flats = spec.across_flats_cm + self.value('clearance') * CM_PER_MM
        depth = max(0.01, spec.thickness_cm + self.value('extra_depth') * CM_PER_MM)
        return spec, across_flats, depth

    # ==================================================================
    # Selection
    # ==================================================================
    def _center_of(self, entity) -> Optional[Center]:
        """Hole center / sketch point / vertex on the target plane."""
        if self._placement is None:
            return None
        found = extract_center_on_plane(entity, self._placement.center_point(),
                                        self._placement.normal_vec())
        return found[0] if found else None

    def _takes(self, key: str, entity) -> bool:
        if key == 'edit':
            return find_cutout_from_entities(_active_design(), [entity]) is not None
        if self._editing is not None:
            return self._center_of(entity) is not None    # an edited cutout stays on its face
        if self._is_multi() and self._center_of(entity) is not None:
            return True
        return resolve_target_info([entity]) is not None

    def accept(self, key: str, entity):
        if self._takes(key, entity):
            return entity
        if key == 'edit':
            self.toast('Selected face is not a LazyTasks cutout. Pick a pocket face.', 'error')
        return None

    def pick(self, key: str) -> None:
        self._end_place()               # picking needs Fusion back in selection
        before = [] if self.pick_has_items(key) else selection.current()
        super().pick(key)
        # Use what was selected in the canvas before picking started
        usable = [e for e in selection.valid(before) if self._takes(key, e)]
        if usable:
            self.selection_changed(key, usable)

    def on_pick(self, key: str, items: list) -> None:
        if key == 'edit':
            if items:
                record = find_cutout_from_entities(_active_design(), items)
                if record is not None:
                    self._load_cutout(record)
            return
        if not items:
            self.on_clear(key)
            return
        if self._editing is not None:
            if not self._is_multi():
                self._placement.center = self._center_of(items[-1])
            return
        if self._is_multi() and self._placement is not None:
            newest = selection.as_face(items[-1], planar=True)
            if newest is None:
                return                  # points: _centers() reads them from the selection
            if selection.token(newest) != self._placement.face_token:
                # Another face: start over on it
                self._extra_centers = []
                self.selections[key] = items = [newest]
                selection.highlight(items)
        self._placement = resolve_target_info(items[-1:]) or resolve_target_info(items)
        face = self._target_face()
        self._snap_targets = collect_snap_targets(face) if face else []
        if not self._is_multi() and self._placement is not None:
            self._start_drag()

    def on_clear(self, key: str) -> None:
        self._end_place()
        self._reset_target()
        for k in self.selections:
            self.selections[k] = []

    def _reset_target(self) -> None:
        self._placement = None
        self._before_drag = None
        self._snap_targets = []
        self._extra_centers = []
        self._editing = None
        self._pick_full_key = None      # Esc has nothing left to clear

    def pick_has_items(self, key: str) -> bool:
        if key == 'target_face':
            return self._placement is not None
        return super().pick_has_items(key)

    def selection_text(self, key: str) -> str:
        if key == 'target_face' and self._placement is not None:
            return self._placement.label
        return super().selection_text(key)

    def _target_face(self) -> Optional[adsk.fusion.BRepFace]:
        design = _active_design()
        if self._placement is None or design is None:
            return None
        resolved = self._placement.resolve_entities(design)
        return resolved[0] if resolved else None

    def _centers(self) -> List[Center]:
        """Points of a Multiple cutout, without duplicates."""
        picked = [self._center_of(e) for e in selection.valid(self.selections['target_face'])]
        out: List[Center] = []
        for c in self._extra_centers + picked:
            if c is not None and all(math.dist(c, o) >= 1e-4 for o in out):
                out.append(c)
        return out

    # ==================================================================
    # Drag on the face (Single)
    # ==================================================================
    def _start_drag(self) -> None:
        if self.placing or self._placement is None:
            return
        self.stop_pick()
        self._pick_full_key = None
        p = self._placement
        self._before_drag = (p.center, p.label, p.snap_label)
        self._commit_on_end = False
        self.placing = True
        defer(self._begin_place)        # starts a command: never inside an event

    def _begin_place(self) -> None:
        face = self._target_face()
        if not self.placing or not self.is_open or face is None:
            self.placing = False
            return
        self._snap_targets = collect_snap_targets(face)
        canvas_place.begin(self._on_place_move, self._on_place_click, self._on_place_end,
                           self._placement.center_point(), self._placement.normal_vec())

    def _end_place(self) -> None:
        if self.placing:
            self.placing = False
            self._commit_on_end = False
            canvas_place.end()          # its destroy event calls _on_place_end

    def _move_to(self, point: adsk.core.Point3D) -> bool:
        """Move the cutout to ``point`` (snapped); True if the snap changed."""
        p = self._placement
        previous = p.snap_label
        _, across_flats, _ = self._dimensions()
        snapped, label = snap_point_on_face(point, self._snap_targets, max(0.25, across_flats * 0.45))
        p.center = (snapped.x, snapped.y, snapped.z)
        p.snap_label = label
        p.label = f'{p.label.split(" (")[0]} ({label or "Custom Point"})'
        self.update_preview()
        return previous != label

    def _on_place_move(self, point: Optional[adsk.core.Point3D], args) -> None:
        if point is None or not self.placing or self._commit_on_end or self._placement is None:
            return
        if self._move_to(point):
            self.push()

    def _on_place_click(self, point: Optional[adsk.core.Point3D], args: adsk.core.MouseEventArgs) -> None:
        if args.button != adsk.core.MouseButtons.LeftMouseButton:
            return
        if point is None or not self.placing or self._commit_on_end or self._placement is None:
            return
        self._move_to(point)
        self._commit_on_end = True      # cut once the placing command has ended
        canvas_place.end()

    def _on_place_end(self) -> None:
        """Placing ended: by the click, by _end_place(), by Esc or by another command."""
        was_placing, self.placing = self.placing, False
        cut, self._commit_on_end = self._commit_on_end, False
        if not was_placing or not self.is_open:
            return
        defer(self._commit_placed if cut else self._place_cancelled)

    def _commit_placed(self) -> None:
        self.commit()
        self.push()

    def _place_cancelled(self) -> None:
        """Esc while dragging: back to picking a face, or to the edited cutout."""
        if not self.is_open or self.busy or self.placing or self._placement is None:
            return
        if self._editing is not None:
            p = self._placement
            p.center, p.label, p.snap_label = self._before_drag
            self.update_preview()
        elif self.value('sel_esc'):
            self.clear_selection('target_face')
            self.pick('target_face')
        self.push()

    def _act_key(self, data: dict) -> None:
        # Esc with the palette focused: the shared routing leaves Esc to the
        # running (placing) command, which does not get it from here.
        if self.placing and data.get('key') == 'Escape' and not data.get('input'):
            keys.claim('Escape')
            self._end_place()
            self._place_cancelled()
            return
        super()._act_key(data)

    # ==================================================================
    # Edit existing, page actions
    # ==================================================================
    def _load_cutout(self, record: Dict[str, Any]) -> None:
        """Load a saved cutout (lengths in cm) into the palette."""
        centers: List[Center] = [tuple(c) for c in record.get('centers') or []]
        multi = len(centers) > 1
        size = record.get('nut_size', 'Cutout')
        loaded = {'placement_mode': 'multiple' if multi else 'single'}
        for key in ('nut_system', 'nut_size', 'angle_deg'):
            if key in record:
                loaded[key] = record[key]
        for key in ('clearance', 'extra_depth'):
            if key in record:
                loaded[key] = round(float(record[key]) / CM_PER_MM, 6)
        for key, v in loaded.items():   # not saved as "Last used"
            self.values[key] = self._coerce(self.fields[key], v)
            self.errors.pop(key, None)
        self._apply_pick_limit()

        self._editing = record
        self._placement = TargetPlacement(
            face_token=record.get('face_token', ''),
            body_token=record.get('body_token', ''),
            center=centers[0] if centers else (0.0, 0.0, 0.0),
            normal=tuple(record.get('normal', (0.0, 0.0, 1.0))),
            u_axis=tuple(record.get('u_axis', (1.0, 0.0, 0.0))),
            v_axis=tuple(record.get('v_axis', (0.0, 1.0, 0.0))),
            label=f'Editing {size}',
            snap_label='Editing',
        )
        self._extra_centers = centers if multi else []
        face = self._target_face()
        self._snap_targets = collect_snap_targets(face) if face else []
        self.selections['target_face'] = [face] if face else []
        self.toast(f'Editing {size}. Adjust settings, then click Update.')

    def on_action(self, name: str, data: dict) -> bool:
        if name == 'cancelEdit':
            self.clear_selection('target_face')
        elif name == 'repositionEdit':
            if self._editing is not None and not self._is_multi():
                self._start_drag()
        elif name == 'addAllHoles':
            if self._placement is None:
                self.toast('Select a planar face first.', 'error')
                return True
            before = len(self._centers())
            self._extra_centers += [(t.point.x, t.point.y, t.point.z)
                                    for t in self._snap_targets if t.kind == 'hole']
            self._extra_centers = self._centers()
            self.toast(f'Added {len(self._extra_centers) - before} hole center(s).')
            self.update_preview()
        elif name == 'clearMultiPoints':
            self._extra_centers = []
            face = self._target_face()
            self.selections['target_face'] = [face] if face else []
            if self.picking == 'target_face':
                selection.highlight(self.selections['target_face'])
            self.update_preview()
        else:
            return False
        return True

    def page_data(self) -> dict:
        spec, across_flats, depth = self._dimensions()
        design = _active_design()
        mode = ''
        if design:
            parametric = design.designType == adsk.fusion.DesignTypes.ParametricDesignType
            mode = 'Parametric' if parametric else 'Direct'
        fmt = units.current_format()

        def show(cm: float) -> str:
            return fmt.format(cm / CM_PER_MM) if spec else '-'

        return {
            'designMode': mode,
            'dragging': self.placing,
            'isMulti': self._is_multi(),
            'isEditing': self._editing is not None,
            'multiCount': len(self._centers()) if self._is_multi() else 0,
            'hasTarget': self._placement is not None,
            'snapLabel': self._placement.snap_label if self._placement else '',
            'nutOptions': [{'id': s.id, 'label': s.label}
                           for s in list_nut_specs(self.value('nut_system'))],
            'specReadout': {
                'nominalAf': show(spec.across_flats_cm if spec else 0.0),
                'effectiveAf': show(across_flats),
                'effectiveDepth': show(depth),
                'standard': spec.standard if spec else '',
            },
        }

    # ==================================================================
    # Preview
    # ==================================================================
    def update_preview(self) -> None:
        design = _active_design()
        if (not self.is_open or self.busy or design is None or self._placement is None
                or self.tab != FASTENER_TAB):
            self.preview.clear()
            return
        if self._target_face() is None:     # the face is gone (deleted, other document)
            self._end_place()
            self._reset_target()
            self.preview.clear()
            return
        _, across_flats, depth = self._dimensions()
        self.preview.update(design, self._placement, across_flats, depth, self.value('angle_deg'),
                            extra_centers=self._centers() if self._is_multi() else None)

    # ==================================================================
    # Create
    # ==================================================================
    def can_create(self) -> Tuple[bool, str]:
        if self.tab != FASTENER_TAB:
            return False, 'This tab is coming soon.'
        if self._placement is None:
            return False, 'Select a planar face first.'
        if self._is_multi() and not self._centers():
            return False, 'Select one or more hole centers or sketch points on the face.'
        return True, ''

    def create_warnings(self) -> List[str]:
        spec, _, depth = self._dimensions()
        if spec and depth < spec.thickness_cm * 0.5:
            return ['Cutout depth is less than half of the nominal nut thickness.']
        return []

    def commit(self) -> None:
        self._end_place()
        super().commit()

    def build(self, ctx: CommitContext) -> str:
        """All pockets of one Create are one feature, so one undo step.
        ``lib.fasteners`` has separate parametric and direct paths."""
        spec, across_flats, depth = self._dimensions()
        if spec is None:
            raise RuntimeError('Invalid nut size selected.')
        args = dict(
            design=ctx.design,
            placement=self._placement,
            across_flats_cm=across_flats,
            depth_cm=depth,
            angle_deg=float(self.value('angle_deg')),
            feature_name=f'Nut Cutout ({spec.label})',
            centers=self._centers() if self._is_multi() else None,
            meta={                          # record units: cm
                'nut_system': self.value('nut_system'),
                'nut_size': self.value('nut_size'),
                'clearance': self.value('clearance') * CM_PER_MM,
                'extra_depth': self.value('extra_depth') * CM_PER_MM,
            },
            track_sketch=ctx.track_sketch,
        )
        if self._editing is not None:
            ok, message = update_nut_cutout(cutout_data=self._editing, **args)
        else:
            ok, message = create_nut_cutout(**args)
        if not ok:
            raise RuntimeError(message)     # rolls the step back
        return message

    def combine_results(self, results: list) -> str:
        return results[0]

    def after_commit(self, results: list) -> None:
        self.on_clear('target_face')


command = MasterPalette()
CMD_ID = command.CMD_ID
CMD_NAME = command.CMD_NAME


def start() -> None:
    command.start()


def stop() -> None:
    command.stop()

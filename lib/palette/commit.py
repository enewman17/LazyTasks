"""Model changes of palettes: one undo step per job, collapsed timeline groups.

``run_as_command(owner, jobs, on_done)`` runs each job inside the execute
event of a hidden, auto-executing command named after the palette, so every
job is one undo step called after the command. Jobs run one after another
(the next one starts from a custom event once the previous command has
finished); a failing job is rolled back by Fusion and stops the rest.

Timeline (parametric designs): everything one job adds is put in a collapsed
timeline group, see ``group_timeline``.
"""
import re
import traceback
from typing import Callable, List, Optional

import adsk.core
import adsk.fusion

from .core import app, ui, futil, CustomEvent, make_id
from . import general

NEXT_EVENT_ID = make_id('palette_commit_next')

_event: Optional[CustomEvent] = None
_defs = {}            # owner CMD_ID -> CommandDefinition
_def_handlers = []    # commandCreated handlers (one per definition)
_cmd_handlers = []    # per-run command handlers
_run = None


class CommitContext:
    """What a job gets: the design, the mode and a few helpers."""

    def __init__(self, owner, command: adsk.core.Command, index: int, total: int):
        self.owner = owner
        self.command = command
        self.index = index
        self.total = total
        self.design = adsk.fusion.Design.cast(app.activeProduct)
        self.root = self.design.rootComponent
        self.is_parametric = self.design.designType == adsk.fusion.DesignTypes.ParametricDesignType
        self.sketches: List[adsk.fusion.Sketch] = []

    def track_sketch(self, sketch: adsk.fusion.Sketch) -> adsk.fusion.Sketch:
        """Register a sketch so "Auto hide sketch" can hide it after the job."""
        self.sketches.append(sketch)
        return sketch


class _Run:
    def __init__(self, owner, jobs, on_done):
        self.owner = owner
        self.jobs = list(jobs)
        self.on_done = on_done
        self.results = []
        self.error: Optional[str] = None
        self.index = 0
        self.executed = False


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------
def start() -> None:
    global _event
    _event = CustomEvent(NEXT_EVENT_ID, _on_next)


def stop() -> None:
    global _event, _run
    _run = None
    if _event is not None:
        _event.close()
    _event = None
    for d in list(_defs.values()):
        try:
            d.deleteMe()
        except Exception:
            pass
    _defs.clear()
    _def_handlers.clear()
    _cmd_handlers.clear()


def forget(owner) -> None:
    d = _defs.pop(owner.CMD_ID, None)
    if d is not None:
        try:
            d.deleteMe()
        except Exception:
            pass


def is_running() -> bool:
    return _run is not None


# ---------------------------------------------------------------------------
# Running jobs
# ---------------------------------------------------------------------------
def run_as_command(owner, jobs: List[Callable[[CommitContext], object]],
                   on_done: Callable[[list, Optional[str]], None]) -> None:
    global _run
    if _run is not None:
        on_done([], 'Another create is still running')
        return
    if adsk.fusion.Design.cast(app.activeProduct) is None:
        on_done([], 'Open a design first')
        return
    if not jobs:
        on_done([], None)
        return
    _run = _Run(owner, jobs, on_done)
    _definition(owner).execute()


def _definition(owner) -> adsk.core.CommandDefinition:
    d = _defs.get(owner.CMD_ID)
    if d is not None and d.isValid:
        return d
    cmd_id = owner.CMD_ID + '_commit'
    stale = ui.commandDefinitions.itemById(cmd_id)
    if stale:
        stale.deleteMe()
    d = ui.commandDefinitions.addButtonDefinition(cmd_id, owner.CMD_NAME, f'{owner.CMD_NAME}: create')
    futil.add_handler(d.commandCreated, _on_created, name=f'{cmd_id} created',
                      local_handlers=_def_handlers)
    _defs[owner.CMD_ID] = d
    return d


def _on_created(args: adsk.core.CommandCreatedEventArgs) -> None:
    cmd = args.command
    cmd.isRepeatable = False
    cmd.isExecutedWhenPreEmpted = False
    _cmd_handlers.clear()
    futil.add_handler(cmd.execute, _on_execute, name='palette commit execute',
                      local_handlers=_cmd_handlers)
    futil.add_handler(cmd.destroy, _on_destroy, name='palette commit destroy',
                      local_handlers=_cmd_handlers)


def _on_execute(args: adsk.core.CommandEventArgs) -> None:
    run = _run
    if run is None:
        return
    run.executed = True
    ctx = None
    try:
        ctx = CommitContext(run.owner, args.command, run.index, len(run.jobs))
        start = ctx.design.timeline.markerPosition if ctx.is_parametric else None
        result = run.jobs[run.index](ctx)
        if ctx.is_parametric:
            try:
                group_timeline(ctx.design, start, run.owner.TIMELINE_LABEL,
                               run.owner.TIMELINE_GROUP_ALL, run.owner.CMD_NAME)
            except Exception:
                futil.log(f'Timeline grouping failed:\n{traceback.format_exc()}')
        if general.get('auto_hide_sketch'):
            for sk in ctx.sketches:
                try:
                    sk.isVisible = False
                except Exception:
                    pass
        run.results.append(result)
    except Exception as exc:
        run.error = str(exc) or type(exc).__name__
        futil.log(f'{run.owner.CMD_NAME}: create failed\n{traceback.format_exc()}',
                  adsk.core.LogLevels.ErrorLogLevel)
        args.executeFailed = True
        args.executeFailedMessage = run.error
    run.index += 1


def _on_destroy(args: adsk.core.CommandEventArgs) -> None:
    run = _run
    if run is not None and not run.executed and run.error is None:
        run.error = 'Create was cancelled'
    if _event is not None:
        _event.fire('')


def _on_next(args) -> None:
    global _run
    run = _run
    if run is None:
        return
    if run.error or run.index >= len(run.jobs):
        _run = None
        try:
            run.on_done(run.results, run.error)
        except Exception:
            futil.handle_error('commit on_done')
        return
    run.executed = False
    _definition(run.owner).execute()


# ---------------------------------------------------------------------------
# Timeline
# ---------------------------------------------------------------------------
def next_label(timeline: adsk.fusion.Timeline, label: str) -> str:
    pattern = re.compile(rf'^{re.escape(label)}-(\d+)$')
    highest = 0
    groups = timeline.timelineGroups
    for i in range(groups.count):
        m = pattern.match(groups.item(i).name or '')
        if m:
            highest = max(highest, int(m.group(1)))
    return f'{label}-{highest + 1:02d}'


def group_timeline(design: adsk.fusion.Design, start: int, label: Optional[str],
                   group_all: bool, fallback_name: str) -> None:
    """Group what one job added (timeline items ``start`` .. marker - 1).

    * ``group_all``: groups made during the job are dissolved so everything
      ends up in one group.
    * groups that remain are collapsed; each run of loose items becomes a
      collapsed group named ``Label-NN`` (or the command name). A single
      loose item cannot be grouped (Fusion needs two), it is renamed instead.
    """
    tl = design.timeline
    end = tl.markerPosition - 1
    if start is None or end < start:
        return
    if group_all:
        for i in range(end, start - 1, -1):
            g = adsk.fusion.TimelineGroup.cast(tl.item(i))
            if g:
                g.deleteMe(False)
        end = tl.markerPosition - 1
    name = next_label(tl, label) if label else fallback_name
    runs, cur = [], []
    for i in range(start, end + 1):
        item = tl.item(i)
        if item.isGroup:
            adsk.fusion.TimelineGroup.cast(item).isCollapsed = True
            if cur:
                runs.append(cur)
            cur = []
        else:
            cur.append(i)
    if cur:
        runs.append(cur)
    for idx in reversed(runs):
        if len(idx) >= 2:
            g = tl.timelineGroups.add(idx[0], idx[-1])
            if g:
                g.name = name
                g.isCollapsed = True
        else:
            try:
                tl.item(idx[0]).name = name
            except Exception:
                pass

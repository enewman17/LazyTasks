"""<Command name>: <one line on what it does>.

Skeleton of a palette command on the shared framework (lib/palette).
Copy to commands/<name>/entry.py together with templates/palette.html
(-> commands/<name>/palette.html), add resources/16x16.png, 32x32.png,
64x64.png and a geometry.py for the model code (no UI code there), then
register the module in commands/__init__.py.

commands/sampleBlock is a complete, tested example of every hook below.
It also shows what this skeleton leaves out: placing items in empty canvas
space (lib.palette.canvas_place, its "Place in canvas" card), a ghost
preview at the cursor, and Flip (a negative height) in both modelling modes.
"""
from typing import List

from ...lib.palette import (PaletteCommand, Field, CommitContext, make_id, selection,
                            LENGTH, BOOL, SELECTION)
from ...lib.palette.preview import Preview
from . import geometry


class MyPalette(PaletteCommand):
    CMD_ID = make_id('myPalette')
    CMD_NAME = 'My Palette'
    CMD_DESCRIPTION = 'What the command does (ribbon tooltip)'
    WIDTH, HEIGHT = 340, 480            # measured size of the finished palette

    PICK_KEY = 'items'                  # main selection field (None if there is none)
    TIMELINE_LABEL = 'Item'             # timeline groups "Item-01", "Item-02", ...

    FIELDS = [
        Field('items', SELECTION, label='Items', minimum=1, noun=('item', 'items'),
              hint='What to select in the canvas'),
        Field('size', LENGTH, 10.0, label='Size', minimum=0.01,
              hint='Size of the item (enter in any length unit)'),
    ]
    SETTINGS_OPTIONS = {
        'Options': [
            Field('show_preview', BOOL, True, label='Show preview',
                  hint='Draw the result in the canvas before Create'),
        ],
    }

    # ---- selection ----
    def accept(self, key, entity):
        return selection.as_face(entity)          # None rejects the pick

    # ---- create ----
    def create_warnings(self) -> List[str]:
        return []                                 # problems that ask "Build anyway?"

    def commit_jobs(self):
        items = selection.valid(self.selections['items'])
        return [lambda ctx, e=e: self.build_one(ctx, e) for e in items]  # one undo step each

    def build_one(self, ctx: CommitContext, entity):
        if ctx.is_parametric:
            return geometry.build_parametric(ctx.root, entity, self.value('size'), ctx.track_sketch)
        return geometry.build_direct(ctx.root, entity, self.value('size'))

    def combine_results(self, results) -> str:
        return f'{self.CMD_NAME}: {len(results)} created'

    # ---- preview (custom graphics only) ----
    def update_preview(self) -> None:
        items = selection.valid(self.selections.get('items'))
        if not self.is_open or not items or not self.value('show_preview') or self.errors:
            self.preview.clear()
            return
        group = self.preview.begin()
        if group is None:
            return
        for entity in items:
            body = geometry.temp_body(entity, self.value('size'))
            if body:
                g = group.addBRepBody(body)
                g.color = Preview.solid_color(20, 184, 166)
                g.setOpacity(0.45, True)
                g.isSelectable = False
        self.preview.end()


command = MyPalette()
CMD_ID = command.CMD_ID
CMD_NAME = command.CMD_NAME


def start():
    command.start()


def stop():
    command.stop()

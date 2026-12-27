# Palette Conventions (every command palette)

Every command is a palette built on the shared framework:

- Python: `lib/palette/` (import from `...lib.palette`)
- Page: `resources/palette/palette.css` and `palette.js`

The framework already implements the rules below. A new palette gets them
by subclassing `PaletteCommand` and using the markup hooks. Do not
re-implement them per command. If a palette needs something the framework
lacks, add it to the framework so every palette gets it.

- Reference implementation: `commands/sampleBlock/` (face selection,
  placing in the canvas, preview, Flip, both modelling modes). Copy it to
  start a new palette, and delete the parts the command doesn't need.
- Add-in-wide options: `commands/generalSettings/`, read with
  `lib.palette.general.get('<key>')`.
- Visual design: `.agents/skills/fusion_palette_theme/SKILL.md`.

## 1. Structure

### Command folder
```
commands/<name>/
  entry.py        PaletteCommand subclass + module API (UI and event logic only)
  geometry.py     model code: no UI, one function per modelling mode
  palette.html    the page
  resources/      16x16.png, 32x32.png, 64x64.png (ribbon icons), toolclips/<name>.png
```
Register the entry module in `commands/__init__.py`.

### Class
Subclass `lib.palette.PaletteCommand` and declare:

| Attribute | Meaning |
| :--- | :--- |
| `CMD_ID` | `make_id('<name>')` (company + add-in prefixed) |
| `CMD_NAME`, `CMD_DESCRIPTION` | Ribbon button, palette title, undo step name |
| `SHORT_NAME` | Shorter name where `CMD_NAME` is too long |
| `HTML` | Page, relative to the command folder (default `palette.html`) |
| `WIDTH`, `HEIGHT` | Measured default size of the finished palette (px) |
| `MIN_WIDTH`, `MIN_HEIGHT` | Smallest size the palette can be resized to |
| `LOCATION` | Default corner of the canvas it opens in: `'top-left'`, `'top-right'`, `'bottom-right'` (default), `'bottom-left'`; `'center'` = always centred, no setting (pop-ups) |
| `WORKSPACE_ID`, `PANEL_ID`, `COMMAND_BESIDE_ID`, `IS_PROMOTED` | Ribbon button; `PANEL_ID = None` gives no button |
| `SETTINGS_NAME` | File name of `<name>.jsonc` (default: last part of `CMD_ID`) |
| `SETTINGS_OPTIONS` | Own settings categories: `{'Options': [Field, ...], ...}` |
| `FIELDS` | Main-view inputs, selection fields included |
| `PICK_KEY` | Main selection field, if any |
| `CREATES` | Has a Create button and a commit (False for settings-only palettes) |
| `TIMELINE_LABEL`, `TIMELINE_GROUP_ALL` | Timeline grouping (section 2) |
| `LIST_IN_GENERAL` | Listed in General Settings "Keep palettes open" |

### Module API
The module exposes `CMD_ID`, `CMD_NAME`, `start()` and `stop()`:
```python
command = MyPalette()
CMD_ID, CMD_NAME = command.CMD_ID, command.CMD_NAME
def start(): command.start()
def stop(): command.stop()
```

### Hooks
Override only what the command needs:

- **Lifecycle:** `on_open`, `on_close`, `on_change(key)`, `on_tab(tab)`,
  `on_action(name, data)` (for `data-act` buttons; return True when
  handled), `on_general_changed`.
- **Selection:** `accept(key, entity)`, `on_pick(key, items)`,
  `on_clear(key)`, `pick_has_items(key)`, `selection_text(key)`.
- **Page state:** `field_visible(key)`, `field_enabled(key)`,
  `page_data()` (sent to the page as `state.extra`).
- **Create:** `can_create()` returns `(ok, reason)`; also
  `create_warnings()`, `commit_jobs()`, `build(ctx)`,
  `combine_results(results)`, `close_after_commit(results)`,
  `after_commit(results)`.
- **Preview:** `update_preview()`.

Read values with `self.value(key)`. Entities picked for a selection field
are in `self.selections[key]`. Show a message with `self.toast(text, 'ok' | 'error')`.

### Page
- Load the stylesheet in the head and the script at the end of the body:
  ```html
  <link rel="stylesheet" href="../../resources/palette/palette.css">
  <script src="../../resources/palette/palette.js"></script>
  ```
- Layout:
  - `header.palette-header` with a gear button (`data-view="settings"`) and
    a close button (`.close-btn data-act="close"`).
  - `.view[data-view-id="main"]` and `.view[data-view-id="settings"]`.
  - Each view has a `.scroll` area of `section.card` blocks (`card-head` h2
    title, `card-body` of `.opt-row` rows) and a fixed `.actions` footer.
- Control bindings (full list in the header of `palette.js`):

  | Attribute | On |
  | :--- | :--- |
  | `data-field="key"` | `input.input-text` (length / number / text box), checkbox, `select`, `.seg` with `data-value` buttons, or any element (shows the field text) |
  | `data-pick="key"` | Starts or stops picking; `@main` = `PICK_KEY`; a `.select-btn` shows the count |
  | `data-clear="key"` | Clears a selection field |
  | `data-reset="key"` | Restores the default |
  | `data-act="name"` | `commit`, `close`, or a command action; optional JSON in `data-act-data` |
  | `data-view="name"` | Switches view |
  | `data-tab="id"` | Tab button; panels are `.tab-panel[data-tab-content="id"]` |
  | `data-row="key"` | Shown only while the field is visible |
  | `data-tip-img="name"` | Picture tip |

  Rows of `data-field` and `data-pick` controls hide and disable with their
  field automatically.
- Page-specific rendering: `window.palettePage = { render: function (state) {...} }`.
  Send your own actions with `window.palette.send(action, data)`.
- Every palette has a settings page (gear, settings view, Done button
  `data-view="main"` in its footer), even if it only holds the shared cards.
  Place the shared cards with placeholders, which `palette.js` fills from
  the state. Order:
  1. `<div data-window-settings></div>`
  2. the palette's own option cards
  3. `<div data-steps-settings></div>`
  4. `<div data-selection-settings></div>`
  5. `<div data-defaults-settings></div>`

  A placeholder that has nothing to show removes itself.
- Different functions in the same settings card are separated by
  `<hr class="card-sep">`. A toggle and its dependent options stay together
  (palette theme skill, section 5.9).
- Naming-style sections list the inputs first, then the live Example, then
  the pattern that uses them (custom texts -> Example -> pattern).
- Tab bars use a named style class on `.tab-bar` (`tab-style-1` ..
  `tab-style-6`, see the palette theme skill). The default is
  `tab-style-1`; palettes with 2-3 tabs use `tab-style-3`. Tab buttons carry
  icons when the style shows them.
- Group lists (`ul.group-list` of `.group-item`) span the card width with
  **20px of space above and below**. The CSS does this: a 12px margin plus
  the 8px row gap.
- Picture tips: a control whose choice is easier to see than to describe
  gets `data-tip-img="<name>"`, which shows
  `resources/toolclips/<name>.png` (520 x 300) with the element's title as
  caption. Put it on both the label and the control, like titles.
- Tips (a short muted line under a row) use `.tip`, which keeps 4px of
  space below it before the next row. Never place a row flush under a tip.

## 2. Model changes and undo
- Create runs `commit_jobs()` through `lib.palette.commit.run_as_command`.
  Each job runs in the execute event of a hidden auto-executing command
  named `CMD_NAME`, so each job is one undo step named after the command.
  The default is one job, `self.build`.
- When Create builds several items, return one job per item (e.g. one
  lambda per face) so each item is its own undo step, built in order.
  Merge the results in `combine_results()`, which returns the toast text.
- A job is `job(ctx)`. `ctx` is a `CommitContext` with:
  - `design`, `root`, `is_parametric`, `index`, `total`, `owner`, `command`
  - `track_sketch(sketch)`: lets General Settings "Auto hide sketch" hide
    the sketch after the job.
- Every command works in both modes, with a separate path for each (see
  `addin-development-scope.md`):
  `if ctx.is_parametric: geometry.build_parametric(...)` else
  `geometry.build_direct(...)`.
- An exception in a job rolls that job back (Fusion `executeFailed`),
  stops the remaining jobs, shows an error toast and keeps the palette
  open.
- Timeline (parametric):
  - Everything one job adds goes into a **collapsed timeline group**. With
    `TIMELINE_LABEL` it is named `Label-NN`; otherwise it is named after
    the command.
  - With `TIMELINE_GROUP_ALL`, groups made during the job are dissolved
    into that one group. Otherwise they are kept and collapsed.
  - A job that adds a single feature cannot be grouped (Fusion needs two
    items), so that feature is renamed instead. Never leave a group
    expanded.
- Previews are custom graphics only, never real features outside a commit.
  - In `update_preview()`, call `g = self.preview.begin()` (None without a
    design), draw into it, then call `self.preview.end()`.
  - `self.preview.clear()` removes the preview.
  - `Preview.solid_color(r, g, b)` plus `entity.setOpacity(...)` gives the
    translucent look.
  - The framework calls `update_preview()` after every value or selection
    change and clears the preview on Create and on close.
- Problems that do not stop a build but may spoil it (corners not square,
  items that overlap after a trial build) never block Create:
  - Return them from `create_warnings()`; the user is asked "Build anyway?"
    before the commit.
  - Or pass `confirm=lambda p: self.confirm_build(p, progress)` to builders
    that take one.

  Answering No builds nothing and keeps the palette and its selections.
- Never change the command state from inside a command event. That means
  never starting a command (`CommandDefinition.execute`), terminating one,
  or opening a palette that starts picking there: it crashes Fusion or
  stalls its queue. Use `lib.palette.defer(fn)`, which runs `fn` after the
  event returns. The framework already does this for opening (the ribbon
  command defers `open()`) and for `canvas_place.end()`.

## 3. Inputs
Inputs are `Field(key, kind, default, label=..., hint=..., ...)`:

| Kind | Value |
| :--- | :--- |
| `LENGTH` | Float, millimetres |
| `NUMBER` | Float (int with `integer=True`) |
| `BOOL` | True / False |
| `CHOICE` | One of `options=((value, label), ...)` |
| `TEXT` | String (`max_length=`) |
| `SELECTION` | Count of `self.selections[key]` (see section 4) |
| `LIST` | JSON list, no control of its own |

- Length boxes are shown and parsed by `LengthFormat`:
  - Units: document units, or the General Settings override. `unit='mm'`
    on a field forces one unit for that box.
  - Decimals, inch fractions and feet-inches follow General Settings.
  - A bare number uses the box unit; in a feet-inch box it is inches.
  - Anything else is evaluated as a Fusion expression (`10 + 5`, user
    parameters).
- Number boxes take `minimum=` / `maximum=`. Out-of-range or unparseable
  input is rejected, never silently replaced: the box turns red and keeps
  the typed text, the error is shown as its title and a toast, and Create
  is blocked until the box is fixed or reset.
- **Up / down arrows on every length and number box.** `palette.js` adds
  them; the Up / Down keys work too. Arrows clamp to the field's range.
  The step is chosen in this order:
  1. The `step_setting` option, if the field has one.
  2. `step=` on the field.
  3. For lengths: General Settings "Increase measurements by",
     `step_imperial` (1/16 in) or `step_metric` (0.5 mm) by the box's
     unit system.

  A field with `step=..., step_setting='<key>_step'` gets its "<label>:
  increase by" box under **Input steps** on the settings page
  automatically.
- Every text box gets a reset button from `palette.js`; add
  `data-no-reset` to opt out. Reset restores the user default (or the
  add-in default) and forgets the last used value. Every selection field
  gets a Clear button (`data-clear`) in its row.
- Enter in a box finishes the entry. Enter again, with no box active,
  presses Create while General Settings "Enter key creates" is on. Esc in a
  box restores its text.
- Inch and foot values show the marks " and ' while "Allow architectural
  units" is on (3 1/2", 5' - 3"), and the words in / ft while it is off.
  Never mix the two.

## 4. Selection (palettes with a selection input)
- A selection field is
  `Field(key, SELECTION, label=, minimum=<min count>, maximum=<max count>, noun=('face', 'faces'))`.
  Create is blocked until `minimum` items are picked. Reaching `maximum`
  ends picking; `maximum=1` replaces the item instead.
- Picking (`self.pick(key)`, `data-pick`) needs no command dialog. Each
  canvas selection change (`ui.activeSelectionChanged`) is passed through
  `accept(key, entity)`, which returns the entity to keep (it may convert
  it) or None to reject it. Helpers: `selection.as_face(e, planar=True)`,
  `selection.as_edge(e, linear=True)`, `selection.as_body(e)`.
  - After each change the canvas highlight is reset to exactly the field's
    items, so rejected picks disappear.
  - Ctrl / Shift click removes items; a click in empty space keeps the
    field.
  - Only one field of one palette picks at a time.
- Set `PICK_KEY` to the main field. The **Selection** settings
  (`sel_on_open`, `sel_key`, `sel_esc`) are then added automatically, all
  on by default:
  - **Select when opened:** picking starts when the palette opens.
  - **Key to select:** the General Settings "Selection shortcut" (default
    `) starts picking the main field of the palette used last. It works
    while no text box is active, also with the mouse over the canvas.
  - **Esc clears selection:** Esc clears the current field and keeps
    picking. This also works after a full selection ended picking; the pick
    count restarts. Esc again ends picking. Off = Fusion's default: Esc
    ends picking and keeps the selection.
  - One key press counts once (the page and the canvas key watcher are
    de-duplicated). Esc that ended another Fusion command is ignored.
  - The canvas key watcher is Windows only. On macOS, Esc in the canvas is
    detected as the selection being emptied.
- Multi-item palettes (a list of selection groups) override `on_clear` so
  it clears only the focused item.
- Placing anywhere in the canvas (empty space, preview following the
  cursor) uses
  `lib.palette.canvas_place.begin(on_move, on_click, on_end, plane_origin, plane_normal)`.
  - It is a hidden command without a dialog (`isAutoExecute = False`) that
    reports `(point, args)` for mouse moves and clicks until Esc.
  - `point` is where the cursor ray meets the plane (default XY);
    `canvas_place.ray_to_plane` does the same for any plane.
  - Snap the point in your callbacks.
  - `canvas_place.end()` is safe to call from the callbacks.
  - Start it with `defer(...)` from `on_action` (starting a command changes
    the command state). Keep your own "placing" flag, set when you start and
    cleared in `on_end`: `is_active()` only turns true once the command has
    been created. Show the flag through `page_data()` and
    `palettePage.render`.
  - End placing before picking a selection field or committing.
  - Example: the "Place in canvas" card of `commands/sampleBlock/` (ghost
    block that follows the cursor, grid snap, one block per click).

## 4b. Footer
- No Close button in the footer (`.actions`): the header close button is the
  only one. A palette whose footer would be empty has none. Exception: a
  progress pop-up has a Close button that counts down ("Close (5)") once the
  work is done.
- Palettes with a canvas Selection and an Edit Existing pick have
  **Selection** (`data-pick="@main"`) and **Edit** (`data-pick="edit"`)
  buttons left of Create, in that order. Create is
  `<button class="btn primary" id="create-btn" data-act="commit">`.
  `palette.js` disables it, with the reason as its title, while Create is
  blocked.
- Palettes with two or more selections put
  `<div class="foot-picks" data-foot-picks></div>` there instead of
  Selection. `palette.js` fills it with one button per selection field,
  named after its row and shown while the field is shown.
- A `<span class="busy-note" id="busy-note" hidden>` shows "Creating..."
  while a commit runs.
- No add-in-wide options in the footer: those are General Settings options.

## 5. Window
- Always reach the palette through `self.host`, a property that looks the
  palette up by id. Never store a palette object. Use `self.is_open` to
  test visibility.
- The **Palette window** card (`data-window-settings`) has:
  - the live size readout;
  - default width / height (`win_width`, `win_height`) with arrows;
  - "Open palette location" (`win_location`): the corner of the canvas the
    palette opens in, 12px from the edges;
  - "Save current size as default" and Reset.

  The palette opens at the default size every time. The add-in default is
  `WIDTH` / `HEIGHT`, the measured size of the finished palette. It also
  opens at its location every time (default `LOCATION`), even when it was
  moved before. Docked palettes and Fusion without an open document are left
  alone. `PaletteCommand.open()` does this; never call `setPosition` in a
  command.
- Pop-ups that only show the status of running work (progress) use
  `LOCATION = 'center'`, have no ribbon button and no settings page.
- Palettes float and cannot dock unless General Settings "Make palettes
  dockable" is on (default off). This is applied to open palettes at once.
- After a successful Create the palette closes, unless General Settings
  "Keep palettes open" is on and the command is checked in its list
  (`general.keeps_open(CMD_ID)`). Override `close_after_commit()` to stay
  open on partial failures. When the palette stays open, `after_commit()`
  drops entities the build invalidated.
- Closing a palette ends picking, clears its preview and selections, and
  removes the canvas highlight.

## 6. Settings files
- Each palette has one `<SETTINGS_NAME>.jsonc` in the add-in's settings
  folder:
  - Windows: `%APPDATA%\Fusion_Add-in_Settings\<ADDIN_NAME>\`
  - macOS: `~/Library/Application Support/Fusion_Add-in_Settings/<ADDIN_NAME>/`

  `settings.move_old_folder()`, called in `commands/__init__.py` before the
  command imports, moves files from the former `<ADDIN_NAME>/Settings` folder.
- Each file is rewritten from the schema on every save, with a
  `// ---- <Category> ----` comment before each section, in this order:
  1. Palette window
  2. the palette's own `SETTINGS_OPTIONS` categories
  3. Input steps
  4. Selection
  5. User defaults
  6. Last used

  User defaults and Last used are only written when the palette has
  persisted inputs. Loading tolerates comments and trailing commas. A file
  that cannot be parsed is kept as `.jsonc.bad` and replaced by defaults.
- Input values on open: User defaults, then Last used, then the add-in
  default. The User defaults card saves or clears them. Fields with
  `always_default=True` (flips, offsets) or `persist=False` are never
  saved. Option fields are saved in their own category.
- General Settings live in `general.jsonc` and are read with
  `general.get(key)`. Keys:
  - `length_units`, `decimals`, `fractions`, `fraction_precision`,
    `architectural`
  - `step_metric`, `step_imperial`
  - `selection_shortcut`, `enter_creates`
  - `keep_open`, `keep_open_commands`, `dockable`, `auto_hide_sketch`

  To add an add-in-wide option, add a field to `general.CATEGORIES` and a
  row to `commands/generalSettings/palette.html`.
- A change in General Settings is applied to every open palette at once:
  `registry.general_changed()` calls each palette's `on_general_changed()`.

## 7. Testing palettes through the Fusion MCP
- Drive the add-in's Python objects from MCP scripts through `sys.modules`,
  e.g. `command._act_set({...})`, `command.selection_changed(...)`,
  `command.state()`. The package name is `__main__` plus the URL-encoded
  path of the entry file with `.py` as `_py`, e.g.
  `__main__D%3A%2Fgithub%2F<folder>%2FFusionTemplate_py.commands.<name>.entry`.
- Never call `CommandDefinition.execute()` or start a commit from inside an
  MCP script; it crashed Fusion and stalled its queue. Ask the user to
  click the ribbon button or Create instead.
- Go slowly: one small MCP call at a time, with a pause between steps.

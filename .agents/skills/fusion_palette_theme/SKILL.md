---
name: fusion_palette_theme
description: Design system (tokens, typography, components, tooltips) and page markup for Autodesk Fusion HTML palettes built on the add-in's shared palette framework (lib/palette, resources/palette/palette.css + palette.js). Use when creating, restyling or laying out a command palette.
---

# Autodesk Fusion Palette Theming & UI Design System

This skill covers how palettes look and how their pages are marked up. The
behaviour (bridge, fields, selection, Create, settings files) belongs to the
shared palette framework and its rule:

- **Behaviour rule:** `.agents/rules/palette-conventions.md`
- **Python:** `lib/palette/` (`PaletteCommand` and friends)
- **Page:** `resources/palette/palette.css` (this design system) and
  `resources/palette/palette.js` (bindings and bridge)
- **Reference palette:** `commands/sampleBlock/`
- **Skeletons:** [templates/entry.py](./templates/entry.py) and
  [templates/palette.html](./templates/palette.html)

Never copy CSS or bridge code into a command page. Every page links the
shared files, so a design change is made once in `palette.css`.

---

## 1. When to Use This Skill

Activate this skill when:
- Creating the page (`palette.html`) of a new palette command.
- Restyling a palette or adding a component to the shared stylesheet.
- Rebranding the add-in (accent colour).
- Choosing tab styles, card layout, footer buttons or tooltips for a palette.
- Adding a canvas place row (place items in empty canvas space).

---

## 2. Architectural Pillars (handled by the framework)

### A. Non-Scrolling Page Layout
The body never scrolls (`palette.css`: `body { overflow: hidden }`):

- `.page` fills the palette.
- Each `.view` holds one scrolling `.scroll` area (`flex: 1 1 0; min-height: 0; overflow-y: auto`).
- Each view has a fixed `.actions` footer.
- Lists inside cards scroll on their own (`.table-card` + `.rows`).

### B. Dual-Theme Support (Light & Dark)
Fusion has light, dark blue and dark gray UI themes:

- Python sends `state.dark`, read from Fusion's UI theme by
  `lib.palette.is_dark()`.
- `palette.js` sets `html.dark` / `html.light` from it.
- `@media (prefers-color-scheme: dark)` is the fallback outside Fusion.

Pages do nothing for this.

### C. Chromium Nudge Workaround
Fusion's embedded browser can paint blank on first open. When the page
sends `ready`, `PaletteCommand` resizes a floating palette by one pixel and
back.

### D. Custom Window Frame (`showCloseButton=False`)
`PaletteCommand` creates every palette without Fusion's close button (which
adds a bottom button bar). The page's header carries the close button:
`<button class="close-btn" data-act="close">`.

### E. Tabular Numeric Formatting
Any measurement, coordinate, unit conversion or delta uses
`font-variant-numeric: tabular-nums` so numbers don't jitter.
`palette.css` applies it to input boxes, `.value`, `.tv`, `.row-value`,
`.readout` and badges.

---

## 3. Color Tokens & Theme System

The design system uses a slate-neutral base, one accent brand colour (teal)
and Fusion's 3D axis colours (X red, Y green, Z blue).

### Design Tokens (CSS variables in `palette.css`)

| Token | Light Theme | Dark Theme | Purpose |
| :--- | :--- | :--- | :--- |
| `--page` | `#f5f5f5` | `#1e242b` | Palette outer canvas background (matches Fusion UI) |
| `--card` | `#ffffff` | `#272f38` | Container card background |
| `--soft` | `#f8fafc` | `#303a45` | Hover states, secondary button backgrounds, wells |
| `--soft-2` | `#f1f5f9` | `#384452` | Inner dividers, active hover wells |
| `--line` | `#e2e8f0` | `#334155` | Card borders, major section dividers |
| `--line-2` | `#cbd5e1` | `#475569` | Input/button borders, scrollbar thumbs |
| `--ink` | `#0f172a` | `#f1f5f9` | High-contrast primary text, prominent values |
| `--ink-2` | `#334155` | `#cbd5e1` | Standard text, button labels, secondary labels |
| `--muted` | `#64748b` | `#94a3b8` | Field labels, captions, metadata |
| `--faint` | `#94a3b8` | `#64748b` | Sub-hints, disabled text, placeholder text |
| `--accent` | `#0f766e` | `#14b8a6` | Primary brand accent, selected pills, primary buttons |
| `--accent-dark` | `#115e59` | `#2dd4bf` | Active/hover accent, emphasized label text |
| `--accent-soft` | `#ccfbf1` | `rgba(20, 184, 166, 0.28)` | Focus rings, highlight flashes |
| `--accent-tint` | `#f0fdfa` | `rgba(20, 184, 166, 0.15)` | Selected toggle backgrounds, subtle hover pills |
| `--red` | `#b91c1c` | `#ef4444` | Destructive actions, rejected input, error alerts |
| `--red-tint` | `#fef2f2` | `rgba(239, 68, 68, 0.18)` | Delete confirmation, error backgrounds |
| `--axis-x` | `#dc2626` | `#f87171` | Fusion X-axis coordinate accent (Red) |
| `--axis-y` | `#16a34a` | `#4ade80` | Fusion Y-axis coordinate accent (Green) |
| `--axis-z` | `#2563eb` | `#60a5fa` | Fusion Z-axis coordinate accent (Blue) |

`--teal`, `--teal-dark`, `--teal-soft` and `--teal-tint` are aliases of the
`--accent*` tokens.

> [!TIP]
> To brand the add-in, change only the four `--accent*` values in
> `resources/palette/palette.css`. Change them in all three theme blocks
> (`:root`, the `prefers-color-scheme: dark` block, `html.dark`) and keep the
> slate neutral scale.

---

## 4. Typography & Layout Specifications

```css
body {
  margin: 0;
  padding: 6px 8px;
  background: var(--page);
  color: var(--ink);
  font: 12px/1.4 "Segoe UI", -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif;
  -webkit-font-smoothing: antialiased;
}
```

- **Base Font Size**: `12px` with `1.4` line height.
- **Section Headers (`.card-head h2`)**: `11px`, `font-weight: 700`, uppercase with `letter-spacing: .06em;`.
- **Primary Value Displays (`.value`)**: `22px`, `font-weight: 650`, `letter-spacing: -.01em;`, `tabular-nums`.
- **Card Radius**: `border-radius: 8px;`.
- **Button/Control Radius**: `border-radius: 6px;`.
- **Compact Spacing**: Element gaps are `6px` to `8px`, minimizing vertical wasted space.
- **Custom WebKit Scrollbars**: `8px` width/height, transparent track, `--line-2` thumb with `4px` border radius.

---

## 5. Standard Component Library

All classes below are in `palette.css`. `data-*` attributes are bound by
`palette.js` (full list in its header and in the palette-conventions
rule).

### 1. Page skeleton
```html
<div class="page">
  <header class="palette-header">...</header>
  <div class="view" data-view-id="main">
    <div class="scroll"> section.card ... </div>
    <div class="actions"> footer </div>
  </div>
  <div class="view" data-view-id="settings" hidden>
    <div class="scroll"> shared + own settings cards </div>
    <div class="actions"><span class="spacer"></span>
      <button class="btn primary" data-view="main" title="Back to the palette">Done</button></div>
  </div>
</div>
```
[templates/palette.html](./templates/palette.html) is the full skeleton.

### 2. Branded Header (`.palette-header`)
- Left side:
  - `.brand-logo`: a 28px tile holding an 18px SVG icon.
  - `.brand-text`: `h1` title at 13.5px bold, plus a `span` subtitle at
    11px muted.
- Right side, in `.header-tools`:
  - `.head-btn` view switchers. The gear opens the settings view with
    `data-view="settings"`; pressed again it returns to main, and it shows
    `.is-active` while its view is open.
  - The close button: `.close-btn` with `data-act="close"`.

### 3. Cards and rows (`.card`)
- `section.card` > `.card-head` (an `h2` title, plus an optional `.count`
  badge) > `.card-body`. The card body is a grid with 8px gaps, filled with
  `.opt-row` rows.
- `.opt-row` = `.label` + `.opt-ctrl`. Use `.opt-row.wide` for a row of
  buttons only.
- A row hides when its field is invisible (`field_visible`) and dims
  (`.is-disabled`) when its field is disabled (`field_enabled`).
- `.card-note`: a muted note inside a card.
- `<hr class="card-sep">`: a separator line between groups of rows in a card
  (see "Separators between settings functions" in section 9).
- `.tip`: a short muted 11px line under a row. It always leaves 4px below
  itself; never place a row flush under a tip.
- **Group lists** (`ul.group-list` of `.group-item`, `.is-active` for the
  focused item) span the card width with **20px of space above and below**
  them (CSS: 12px margin + 8px grid gap).
- Scrolling item lists: `.table-card` (a growing card) > `.rows` > `.row`.
  A `.row` holds `.row-title`, `.row-value` and `.row-tools`.
- Checkbox grids: `.check-grid` (two columns of `label` + `input.check-input`).

### 4. Input boxes (`input.input-text[data-field]`)
Write only the input. `palette.js` wraps it in a `.field-box` and adds:
- the `.spin` up / down arrows, shown for length and number fields;
- a `.reset-btn`, which is dimmed (`.is-default`) while the value is the
  default. Add `data-no-reset` to opt out.

Rejected input turns the box red (`.field-box.is-error`), keeps the typed
text, and shows the reason as the title.
```html
<div class="opt-row">
  <label class="label" title="Block height off the face">Height</label>
  <div class="opt-ctrl"><input class="input-text" data-field="height" title="Block height off the face"></div>
</div>
```

### 5. Selection fields and canvas placing
- A selection row has a `.btn.select-btn[data-pick="<key>"]` and an `.icon`
  Clear button `[data-clear="<key>"]`.
- The select button shows the count ("2 faces"). While picking it pulses
  (`.is-active`) and shows its `data-busy` text until the first pick.
- The Clear button is disabled while the field is empty.

**Canvas place row** (placing items in empty canvas space with
`lib.palette.canvas_place`, see the palette-conventions rule, section 4).
It looks like a selection row, but `palette.js` does not bind it: the
buttons send command actions and the page renders them from
`state.extra`. Example: the "Place in canvas" card of
`commands/sampleBlock/`.
```html
<div class="opt-row">
  <span class="label" title="Blocks placed by clicking on the XY plane">Points</span>
  <div class="opt-ctrl">
    <button class="btn select-btn" id="place-btn" data-act="place"
      title="Start (or stop) placing blocks by clicking in the canvas">None placed</button>
    <button class="icon" id="clear-points" data-act="clearPoints"
      title="Remove the placed blocks" aria-label="Remove the placed blocks">
      <svg viewBox="0 0 24 24"><path d="M18 6L6 18M6 6l12 12" /></svg>
    </button>
  </div>
</div>
<div class="tip">Click in the canvas to place a block on the XY plane; Esc ends placing.</div>
```
- Python returns `{'placing': bool, 'points': n}` from `page_data()`.
- The page renders it in `window.palettePage.render` (after the
  `palette.js` script tag):
  ```js
  window.palettePage = {
    render: function (state) {
      var extra = state.extra || {}, n = extra.points || 0;
      var btn = document.getElementById('place-btn');
      btn.classList.toggle('is-active', !!extra.placing);   // same pulse as picking
      btn.textContent = extra.placing ? 'Click to place... (' + n + ')'
        : (n ? n + ' placed' : 'None placed');
      document.getElementById('clear-points').disabled = !n;
    }
  };
  ```
- Use `state.extra || {}`: the mock bridge (browser layout) sends no extra.
- A snap or grid size for placing is an own option (`SETTINGS_OPTIONS`),
  bound like any length box on the settings page.
- The canvas shows a lighter ghost (opacity about 0.25) at the cursor,
  and the placed items in the normal preview (0.45), both in the accent
  colour.

### 6. Segmented Pill Controls (`.seg`)
- Grouped multi-choice buttons: `<div class="seg" data-field="mode">` with
  one `<button data-value="...">` per choice.
- The chosen option gets `.is-on` (accent tint background, accent text,
  accent underline).

### 7. Tabbed Page Layouts (`.tab-bar` / `.tab-btn` / `.tab-panel`)
When a palette has more than fits one view, use tabs instead of a longer
scroll:
- Bar: `<nav class="tab-bar tab-style-N" role="tablist">`, directly under the
  header or inside a card.
- Buttons: `<button class="tab-btn" role="tab" data-tab="<id>">`, with an
  optional inline `<svg>` icon and a `.tab-badge` count.
- Panels: `.tab-panel[data-tab-content="<id>"]`, siblings at the same
  nesting level as the bar. Nested tab bars work.
- Clicking a tab shows its panel and sends `tab` to Python. Python keeps it
  in `self.tab`, calls `on_tab(tab)`, and the page restores the tab on its
  first render.

#### Named tab styles (`tab_style_1` .. `tab_style_6`)
Pick a style by name. It is one class on the `.tab-bar`. Icons are inline
`<svg>` elements in the buttons; styles 1 and 2 hide them.

| Name | Class | Look |
| :--- | :--- | :--- |
| `tab_style_1` | `.tab-style-1` | Underline bar, compact text, tabs left-aligned; selected = accent text + accent underline. Default. |
| `tab_style_2` | `.tab-style-2` | Style 1, and the selected tab also gets a contrasted (accent-tint) background. |
| `tab_style_3` | `.tab-style-3` | Underline bar, larger 13px text, tabs share the width evenly (centered), icon left of the text. For 2-4 tabs. |
| `tab_style_4` | `.tab-style-4` | Style 3, and the selected tab gets a contrasted (accent-tint) background. |
| `tab_style_5` | `.tab-style-5` | Large buttons with icons inside a filled, bordered bar; the selected button is raised (card background, accent text, shadow). |
| `tab_style_6` | `.tab-style-6` | Style 1 with icons, backgrounds reversed: unselected tabs are filled, the selected tab is clear with the accent underline. |

### 8. Action Buttons (`.btn`)
- Standard: `.btn` (card background, subtle border).
- Press / Active Glow (`.btn:active`, `.btn.is-pressed`): accent border and outer glow (`box-shadow: 0 0 0 2px var(--accent-soft), 0 0 8px var(--accent)`).
- Primary: `.btn.primary` (accent fill, white text).
- Destructive: `.btn.danger` (red fill, white text).
- Quiet/Ghost: `.btn.quiet` (transparent, for list and secondary actions).
- Icon-only: `.icon` (24px, transparent), always with `title` and `aria-label`.
- Disabled: the `disabled` attribute (dimmed, no pointer events).

#### Palette footer (`.actions`)
The fixed footer under the main view's scroll area holds only the
palette's commands, right-aligned after a `.spacer`:
- **No Close button in the footer.** The header's `.close-btn` is the only
  close (exception: the progress pop-up's countdown Close button).
  A palette whose footer would be empty has no footer (General
  Settings is an example).
- **Create** is the right-most button: `.btn.primary`, `#create-btn`,
  `data-act="commit"`. `palette.js` disables it while Create is blocked,
  with the reason as its title, and `#busy-note` shows "Creating..." while
  the commit runs.
- Palettes with a canvas **Selection** and an **Edit Existing** pick also
  get **Selection** and **Edit** buttons, left of Create, in that order:
  ```html
  <div class="actions">
    <span class="busy-note" id="busy-note" hidden>Working...</span>
    <span class="spacer"></span>
    <button class="btn" data-pick="@main" data-busy="Selecting..."
      title="Start (or stop) selecting in the canvas for the main selection">Selection</button>
    <button class="btn" data-pick="edit" data-busy="Pick an item..."
      title="Pick an existing item in the canvas to edit it">Edit</button>
    <button class="btn primary" id="create-btn" data-act="commit"
      title="Create the items (one undo step)">Create</button>
  </div>
  ```
  - `data-pick="@main"` picks the palette's `PICK_KEY` (sent as
    `state.mainPick`), so it follows mode-dependent pick keys.
  - `data-pick="edit"` picks a selection field with key `edit`
    (`Field('edit', SELECTION, maximum=1)`), which the command reads in
    `on_pick('edit', items)`.
  - Both buttons light up (`.is-active`) and show their `data-busy` text
    while picking.
- Palettes with **two or more selections** put
  `<div class="foot-picks" data-foot-picks></div>` where the Selection
  button would go. `palette.js` fills it with one button per selection
  field on the page (Edit excluded), named after the field's row label and
  shown only while the field is shown. It replaces the single Selection
  button.
- Options that apply to every palette (e.g. "Auto hide sketch") belong in
  General Settings, never in a palette footer.
- Settings views keep their own footer with **Done** (`data-view="main"`).

### 9. Shared settings cards
On the settings page, placeholders that `palette.js` fills from the state:
1. `<div data-window-settings></div>`: Palette window (live size, default
   width / height, "Open palette location" dropdown, Save current size, Reset).
2. The palette's own option cards (`SETTINGS_OPTIONS` fields bound with
   `data-field`).
3. `<div data-steps-settings></div>`: Input steps.
4. `<div data-selection-settings></div>`: Selection (Select when opened,
   Key to select, Esc clears selection).
5. `<div data-defaults-settings></div>`: User defaults (Save / Clear).

#### Separators between settings functions
A settings card often holds several functions of the same category. Put
`<hr class="card-sep">` between them, even though they share the card:

- **One group per function.** A toggle and the options that depend on it are
  one group; never put a line between them. The next unrelated setting starts
  a new group.
- **Only between groups.** Never put a line first or last in a card, or two in
  a row. A card with a single function has none.
- **Same category only.** Settings of another category get their own card.
- **Hidden rows.** Place the line after the whole group, so it still separates
  when dependent rows are hidden (`field_visible`). If a whole group can hide,
  give its line `data-row="<key>"` with a field of that group, so both hide
  together.

Example: a Notifications card with a dialog box function and a log function.
```html
<div class="card-body">
  <div class="opt-row">... Show progress dialog box (toggle) ...</div>
  <div class="opt-row">... Auto Close dialog box (shown while the toggle is on) ...</div>
  <hr class="card-sep">
  <div class="opt-row">... Log to Text Commands ...</div>
  <div class="opt-row">... History length ...</div>
</div>
```

### 10. Coordinate & Delta Badges (`.triple` + `.dot`)
- A 3-column grid for delta measurements (`dx, dy, dz`) or coordinates
  (`X, Y, Z`). Each cell is a `.tl` label (with a `.dot`) over a `.tv`
  value.
- The dot takes the axis colour: `.axis-x .dot` red, `.axis-y .dot` green,
  `.axis-z .dot` blue.

### 11. Interactive Features
- **Toasts (`.toast.is-ok` / `.toast.is-error`)**: Python calls
  `self.toast(text, 'ok' | 'error')`; `palette.js` shows it at the bottom.
  It auto-hides after 3.5 s (6 s for errors) and a click dismisses it.
- **Picture tips** (`data-tip-img="<name>"`): hovering shows
  `resources/toolclips/<name>.png` (520 x 300) with the element's title as
  the caption. Put it on both the label and the control.
- **Click-to-Copy (`.copy`)**: styled in `palette.css` (copy cursor, hover
  glow). The page's own script does the copying, with
  `navigator.clipboard.writeText` in a click handler.
- **Confirmation footers (`.foot.is-confirm`)**: a red confirmation strip
  ("Clear all? Yes / Cancel") that replaces a card's `.foot`. Page script
  swaps it in.

- **Progress bar (`.progress`)**: `.progress` > `.progress-fill` (set its
  width in %), with an optional `.progress-info` line below (count left,
  percent right). `.is-busy` pulses, `.is-error` turns the fill red. Do not
  animate the width: work on Fusion's main thread would freeze it halfway.
  ```html
  <div class="progress is-busy" role="progressbar" aria-valuemin="0" aria-valuemax="100"
    aria-label="Progress" title="Items finished">
    <div class="progress-fill" style="width: 25%"></div>
  </div>
  <div class="progress-info"><span>1 of 4 items</span><span>25%</span></div>
  ```
- **Progress pop-up**: a small centred palette for long work. Copy
  [templates/progress.py](./templates/progress.py) and
  [templates/progress.html](./templates/progress.html) into the command
  folder (usage in the header of `progress.py`). Rules:
  - The Fusion API runs on the main thread, so the page is only drawn
    between steps. Do one item per custom event, never a loop, and wait
    `popup.pause()` seconds before firing the next event.
  - Wait on a `threading.Timer` that only fires the event. Never sleep on the
    main thread and never call `adsk.doEvents()`.
  - It opens in the centre (`LOCATION = 'center'`).
  - While work runs the footer has **Cancel** (stops after the current item);
    the header close button only hides the pop-up.
  - After work without errors its **Close** button counts down
    ("Close (5)") and the pop-up closes itself. With errors, or with auto
    close on Manual, it stays open and the button reads "Close".
  - The owning palette's settings page has a "Show ... dialog box" toggle
    (`show_progress`, default on) and an "Auto Close dialog box" dropdown
    (`auto_close`: Manual, 2 sec, 5 sec (default), 10 sec). Hide the dropdown
    with `field_visible` while the toggle is off.

### 12. Toggle Switches (`.switch` + `.toggle`)
Toggle switches replace browser checkboxes in options and settings:
- **Geometry**:
  - Track: 32 x 18px pill.
  - Thumb: 12px circle with a small shadow; it moves 14px right when on.
  - Off: `--soft-2` fill with a `--line-2` border. On: `--accent` fill.
  - Focus: an accent-soft ring (`:focus-visible`).
- **HTML Markup** (bound to a `BOOL` field):
  ```html
  <div class="opt-row">
    <label class="label" title="Draw the result in the canvas before Create">Show preview</label>
    <div class="opt-ctrl">
      <label class="switch" title="Draw the result in the canvas before Create">
        <input type="checkbox" data-field="show_preview"><span class="toggle"></span>
      </label>
    </div>
  </div>
  ```
- A native checkbox sits underneath, so `palette.js` reads `checked` and
  sends `set` on change.

---

## 6. Tooltip & Hover Description Guidelines

Palettes are narrow (300 to 400px), so labels are short or icon-only.
**Tooltips are mandatory**: they explain what a control does and show
keyboard shortcuts without cluttering the UI. When an element has no
`title`, `palette.js` uses the field's `hint` as its tooltip, but write
titles in the markup anyway.

### 1. Mandatory Tooltip Elements

| Element Type | Tooltip Requirement | Example Pattern |
| :--- | :--- | :--- |
| **Icon-Only Buttons** | Must state the button's exact function | `<button class="head-btn" title="Settings" aria-label="Settings">` |
| **Toggle Switches & Checkboxes** | Must explain what toggling the option does | `<label class="switch" title="Draw the result in the canvas before Create">` |
| **Action & Workflow Buttons** | Must clarify the outcome or calculation performed | `<button class="btn primary" title="Create one block per face and placed point (one undo step each)">` |
| **Input Fields & Textboxes** | Must specify expected units, format, or range | `<input class="input-text" title="Plate thickness (enter in any length unit)">` |
| **Dropdown Menus (`<select>`)** | Must describe the selection parameter | `<select data-field="decimals" title="Decimal places shown for decimal lengths">` |
| **Dropdown Options (`<option>`)** | Detail specific modes, behaviors, or shortcuts | `<option value="space_esc" title="Spacebar to clear, Esc to end selection">...` |
| **Click-to-Copy Values** | Must prompt user that clicking copies the value | `<div class="value copy" title="Click to copy the value to the clipboard">` |
| **Truncated Text & Badges** | Must display the full un-truncated string | `<span class="row-title" title="Long Component Name That Is Truncated">` |

### 2. Implementation Rules

1. **Use the native `title` attribute.** Fusion's browser shows native
   tooltips with no overhead, keeps them on screen, and exposes them to
   accessibility tools.
2. **Put the title on both parts of a form control**: the text label
   (`<label class="label" title="...">`) and the control
   (`<label class="switch" title="...">` or `<select title="...">`).
   Hovering anywhere along the row then shows it.
3. **Pair icons with `aria-label`.** Any element that shows an icon instead
   of text gets a `title="..."` and a matching `aria-label="..."`.
4. **Describe the action or its result**:
   - *Good*: `"Automatically set Main Unit to match active document units"`
   - *Bad*: `"Doc units"`
   - *Good*: `"Click to copy value to clipboard"`
   - *Bad*: `"Copy"`

---

## 7. Bridge (provided by the framework)

Pages and commands do not write bridge code; `palette.js` and
`PaletteCommand` own it.

- **Page to Python:** `adsk.fusionSendData(action, json)` with these
  actions:
  - `ready`, `set`, `spin`, `reset`, `pick`, `clear`
  - `act` (`commit`, or a command action that goes to `on_action`)
  - `close`, `tab`, `focus`, `key`, `window`, `defaults`, `ping`

  The reply is the full state, which the page renders.
- **Python to page:** `PaletteCommand.push()` sends
  `sendInfoToHTML('state', json)` after changes the page didn't cause
  (selection, Create finished, General Settings changes).
- **Fusion injects `adsk` after the page loads.** `palette.js` tests for it
  on every send and waits for it on boot. Outside Fusion it falls back to a
  mock bridge after about 3 seconds, so the page can be laid out in a
  browser.
- **Command-specific page behaviour:**
  - Data for the page: Python returns it from `page_data()`, and the page
    reads it as `state.extra`.
  - Rendering: `window.palettePage = { render: function (state) {...} }`,
    in a `<script>` after `palette.js`. It runs after every render (the
    canvas place row in section 5 is an example).
  - Own actions:
    `window.palette.send('act', { name: '<name>', data: {...} })`, or a
    `data-act="<name>" data-act-data='{...}'` button. Both arrive in
    `on_action(name, data)`.

---

## 8. Templates Provided in This Skill

1. [**`templates/palette.html`**](./templates/palette.html): page skeleton
   (header, main view with a selection card, an input card and the footer,
   settings view with the shared card placeholders). It loads the shared
   `palette.css` / `palette.js`.
2. [**`templates/entry.py`**](./templates/entry.py): a `PaletteCommand`
   subclass skeleton. It has fields, a selection filter, one job per item
   with direct and parametric paths, a custom-graphics preview, and the
   module API.

3. [**`templates/progress.py`**](./templates/progress.py) and
   [**`templates/progress.html`**](./templates/progress.html): a progress
   pop-up for long work (section 5, Interactive Features).

`commands/sampleBlock/` is the complete, tested version of the first two. It also has
what the skeletons leave out:
- Canvas placing: the "Place in canvas" card, `on_action('place')` with
  `canvas_place.begin` (deferred), a ghost block that follows the cursor,
  grid snap (`place_snap` option), and one undo step per placed point.
- Flip: a negative height builds against the face or plane normal.
  `geometry.build_parametric` uses `setOneSideExtent` with
  `PositiveExtentDirection` or `NegativeExtentDirection`.
- Items from two sources in one Create: faces and placed points. With no
  `minimum` on the selection field, `can_create()` checks that there is at
  least one item.

---

## 9. Development & Workflow Instructions for Agents

When asked to create or update a Fusion palette:
1. **Copy the reference.** Copy `commands/sampleBlock/` to
   `commands/<name>/`, or start from the two templates plus a
   `geometry.py` and `resources/` icons. Register the module in
   `commands/__init__.py`. When copying Sample Block for a command that
   doesn't place items in empty canvas space, delete its Place in canvas
   card, the `palettePage` script, the `place_snap` option and the
   placing methods (`_begin_place` .. `_clear_ghost`, `points`, `ghost`).
2. **Set up the class.** Set `CMD_ID = make_id('<name>')`, `CMD_NAME` and
   the other class attributes. Declare `FIELDS` / `SETTINGS_OPTIONS` and
   implement the hooks the command needs (see
   `.agents/rules/palette-conventions.md`).
3. **Write the page.**
   - Adapt `<title>`, the `.brand-text` title and subtitle, the logo icon
     and the cards.
   - Bind every control to a field with `data-*` attributes.
   - Give every control a tooltip (section 6).
   - Keep the settings view's shared placeholders in order.
4. **Keep the design system.**
   - Use the classes in `palette.css`.
   - Put a new reusable component in `palette.css`, not in the page.
   - Rebrand only through the `--accent*` tokens.
5. **Lay out the page in a browser.** Open `commands/<name>/palette.html`
   from its folder so the relative paths resolve; the mock bridge renders
   it after about 3 seconds.
6. **Measure the size.** Set `WIDTH` / `HEIGHT` to the size of the
   finished palette.
7. **Test live in Fusion** through the Fusion MCP, following
   `.agents/rules/fusion-mcp.md` and section 7 of the palette-conventions
   rule. Drive the command's Python objects; for the ribbon button and
   Create, ask the user to click.

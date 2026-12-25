/* Shared palette page script (Python side: lib/palette/command.py).
 *
 * Load it at the end of every command page:
 *   <link rel="stylesheet" href="../../resources/palette/palette.css">
 *   <script src="../../resources/palette/palette.js"></script>
 *
 * Bindings (markup -> Python action):
 *   data-field="key"       input.input-text  length / number / text box; up/down arrows and a
 *                                            reset button are added (set, spin, reset)
 *                          input[type=checkbox], select, .seg (buttons with data-value)   (set)
 *                          any other element shows the field text
 *   data-pick="key"        start / stop picking that selection field (pick); "@main" = the
 *                          palette's PICK_KEY; a .select-btn shows the field's count text
 *   data-clear="key"       clear a selection field (clear)
 *   data-reset="key"       restore the default and forget the saved value (reset)
 *   data-act="name"        commit, close or a command action (act -> on_action)
 *   data-view="name"       show .view[data-view-id=name] (gear: settings, Done: main)
 *   data-tab="id"          tab button inside a .tab-bar; shows .tab-panel[data-tab-content=id]
 *   data-row="key"         element shown only while the field is visible (rows of data-field
 *                          controls follow their field automatically)
 *   data-tip-img="name"    picture tip on hover: resources/toolclips/<name>.png, caption = title
 *   data-window="save|reset", data-defaults="save|clear"   window / user-default buttons
 *
 * Shared settings cards (placeholders filled from the state):
 *   <div data-window-settings></div>      Palette window: size readout, default width / height, location
 *   <div data-steps-settings></div>       Input steps (fields with step_setting)
 *   <div data-selection-settings></div>   Selection: select when opened, key, Esc clears
 *   <div data-defaults-settings></div>    User defaults: save / clear
 *   <div class="foot-picks" data-foot-picks></div>   one footer button per selection field
 *
 * Keys: Enter in a box finishes the entry; Enter with no box active presses Create (General
 * Settings "Enter key creates"); Up / Down in a number box steps it; Esc and the selection
 * shortcut go to Python (they also work from the canvas through the key watcher).
 *
 * Page hook: window.palettePage = { render: function (state) {...} } runs after each render.
 * Opened in a plain browser (no Fusion), a mock bridge renders the markup for layout work.
 */
(function () {
  'use strict';

  var state = null;
  var built = false;
  var mockMode = false;
  // Fusion injects adsk.fusionSendData after the page has loaded: test it on every send.
  function hasBridge() { return typeof adsk !== 'undefined' && adsk && typeof adsk.fusionSendData === 'function'; }
  var RESET_ICON = '<svg viewBox="0 0 24 24"><path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v5h5"/></svg>';

  // -------------------------------------------------------------------------
  // Bridge
  // -------------------------------------------------------------------------
  function send(action, payload) {
    if (!hasBridge()) { if (mockMode) mockSend(action, payload || {}); return; }
    try {
      var reply = adsk.fusionSendData(action, JSON.stringify(payload || {}));
      if (reply && typeof reply.then === 'function') reply.then(applyReply);
      else applyReply(reply);
    } catch (e) { console.log('fusionSendData failed', e); }
  }

  function applyReply(text) {
    if (!text || text === 'OK') return;
    try { render(JSON.parse(text)); } catch (e) { console.log('bad reply', e); }
  }

  window.fusionJavaScriptHandler = {
    handle: function (action, data) {
      try {
        if (action === 'state') render(JSON.parse(data));
      } catch (e) { console.log('handle failed', e); }
      return 'OK';
    }
  };

  window.palette = { send: send, state: function () { return state; }, showView: showView, toast: toast };

  // -------------------------------------------------------------------------
  // Helpers
  // -------------------------------------------------------------------------
  function $all(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
    });
  }
  function isTextBox(el) {
    return !!el && ((el.tagName === 'INPUT' && el.type !== 'checkbox' && el.type !== 'radio') ||
      el.tagName === 'TEXTAREA' || el.isContentEditable);
  }
  function field(key) { return state && state.fields ? state.fields[key] : null; }
  function pickKey(key) { return key === '@main' ? (state && state.mainPick) : key; }

  // -------------------------------------------------------------------------
  // Building controls
  // -------------------------------------------------------------------------
  function enhanceInputs(root) {
    $all('input.input-text[data-field]', root).forEach(function (input) {
      if (input.closest('.field-box')) return;
      var key = input.getAttribute('data-field');
      var box = document.createElement('div');
      box.className = 'field-box';
      input.parentNode.insertBefore(box, input);
      box.appendChild(input);
      input.setAttribute('autocomplete', 'off');
      input.setAttribute('spellcheck', 'false');
      var spin = document.createElement('div');
      spin.className = 'spin';
      spin.hidden = true;
      spin.innerHTML = '<button type="button" tabindex="-1" data-spin="' + key + '" data-dir="1" title="Increase">&#9650;</button>' +
        '<button type="button" tabindex="-1" data-spin="' + key + '" data-dir="-1" title="Decrease">&#9660;</button>';
      box.appendChild(spin);
      if (!input.hasAttribute('data-no-reset')) {
        var reset = document.createElement('button');
        reset.type = 'button';
        reset.className = 'reset-btn';
        reset.tabIndex = -1;
        reset.setAttribute('data-reset', key);
        reset.title = 'Reset to the default value';
        reset.setAttribute('aria-label', 'Reset to the default value');
        reset.innerHTML = RESET_ICON;
        box.appendChild(reset);
      }
    });
  }

  function switchRow(key, f) {
    var tip = esc(f.hint || f.label);
    return '<div class="opt-row"><label class="label" title="' + tip + '">' + esc(f.label) + '</label>' +
      '<div class="opt-ctrl"><label class="switch" title="' + tip + '"><input type="checkbox" data-field="' + key + '">' +
      '<span class="toggle"></span></label></div></div>';
  }

  function inputRow(key, f) {
    var tip = esc(f.hint || f.label);
    return '<div class="opt-row"><label class="label" title="' + tip + '">' + esc(f.label) + '</label>' +
      '<div class="opt-ctrl"><input class="input-text" data-field="' + key + '" title="' + tip + '"></div></div>';
  }

  function selectRow(key, f) {
    var tip = esc(f.hint || f.label);
    return '<div class="opt-row"><label class="label" title="' + tip + '">' + esc(f.label) + '</label>' +
      '<div class="opt-ctrl"><select data-field="' + key + '" title="' + tip + '"></select></div></div>';
  }

  function card(title, body) {
    return '<section class="card"><div class="card-head"><h2>' + esc(title) + '</h2></div>' +
      '<div class="card-body">' + body + '</div></section>';
  }

  function fillPlaceholder(attr, html) {
    $all('[' + attr + ']').forEach(function (el) {
      if (!html) { el.remove(); return; }
      var tmp = document.createElement('div');
      tmp.innerHTML = html;
      var node = tmp.firstChild;
      el.parentNode.replaceChild(node, el);
      enhanceInputs(node);
    });
  }

  function buildShared(s) {
    var f = s.fields || {};
    // Palette window
    var win = '<div class="opt-row"><span class="label" title="Current size of this palette">Current size</span>' +
      '<div class="opt-ctrl"><span class="readout" data-win-readout></span></div></div>' +
      (f.win_width ? inputRow('win_width', f.win_width) : '') +
      (f.win_height ? inputRow('win_height', f.win_height) : '') +
      (f.win_location ? selectRow('win_location', f.win_location) : '') +
      '<div class="opt-row wide"><div class="opt-ctrl">' +
      '<button class="btn" data-window="save" title="Open the palette at its current size from now on">Save current size as default</button>' +
      '<button class="btn quiet" data-window="reset" title="Back to the measured default size">Reset</button></div></div>';
    fillPlaceholder('data-window-settings', card('Palette window', win));

    // Input steps
    var steps = (s.sections && s.sections.steps) || [];
    fillPlaceholder('data-steps-settings', steps.length ? card('Input steps', steps.map(function (k) {
      return f[k] ? inputRow(k, f[k]) : '';
    }).join('')) : '');

    // Selection
    var sel = s.sections && s.sections.selection;
    fillPlaceholder('data-selection-settings', sel ? card('Selection',
      ['sel_on_open', 'sel_key', 'sel_esc'].map(function (k) { return f[k] ? switchRow(k, f[k]) : ''; }).join('')) : '');

    // User defaults
    var defs = s.sections && s.sections.defaults;
    fillPlaceholder('data-defaults-settings', defs ? card('User defaults',
      '<div class="card-note">Your defaults are used instead of the last used values when the palette opens.</div>' +
      '<div class="opt-row wide"><div class="opt-ctrl">' +
      '<button class="btn" data-defaults="save" title="Open the palette with the current values from now on">Save current values as my defaults</button>' +
      '<button class="btn quiet" data-defaults="clear" title="Forget your defaults; use the last used values again">Clear</button>' +
      '</div></div>') : '');

    // Footer selection buttons
    $all('[data-foot-picks]').forEach(function (slot) {
      var seen = {};
      var html = '';
      $all('[data-pick]').forEach(function (el) {
        var key = el.getAttribute('data-pick');
        if (key === 'edit' || key === '@main' || seen[key] || el.closest('.actions')) return;
        if (!f[key]) return;
        seen[key] = true;
        var row = el.closest('.opt-row');
        var labelEl = row && row.querySelector('.label');
        var name = el.getAttribute('data-label') || (labelEl ? labelEl.textContent.trim() : (f[key].label || key));
        html += '<button class="btn" data-pick="' + key + '" data-busy="Selecting..." title="Select ' +
          esc(name.toLowerCase()) + ' in the canvas">' + esc(name) + '</button>';
      });
      slot.innerHTML = html;
    });
  }

  // -------------------------------------------------------------------------
  // Rendering
  // -------------------------------------------------------------------------
  function render(s) {
    if (!s || !s.fields) return;
    state = s;
    var root = document.documentElement;
    root.classList.toggle('dark', !!s.dark);
    root.classList.toggle('light', !s.dark);
    if (!built) { buildShared(s); enhanceInputs(document); built = true; restoreTab(s); }

    $all('[data-field]').forEach(function (el) { renderField(el, s.fields[el.getAttribute('data-field')]); });
    $all('[data-row]').forEach(function (el) {
      var f = s.fields[el.getAttribute('data-row')];
      if (f) el.hidden = f.visible === false;
    });

    $all('[data-pick]').forEach(function (el) {
      var key = pickKey(el.getAttribute('data-pick'));
      var f = field(key);
      var active = !!key && s.picking === key;
      el.classList.toggle('is-active', active);
      if (el._label === undefined) el._label = el.textContent;
      if (el.classList.contains('select-btn') && f) {
        el.textContent = active && !f.count ? (el.getAttribute('data-busy') || 'Select in the canvas...') : f.text;
      } else {
        el.textContent = active ? (el.getAttribute('data-busy') || el._label) : el._label;
      }
      if (f && el.closest('[data-foot-picks]')) el.hidden = f.visible === false;
      else if (f && !el.closest('.actions')) {
        var row = el.closest('[data-row]') || el.closest('.opt-row');
        if (row && !row.hasAttribute('data-row')) row.hidden = f.visible === false;
        if (row) row.classList.toggle('is-disabled', f.enabled === false);
      }
    });
    $all('[data-clear]').forEach(function (el) {
      var f = field(el.getAttribute('data-clear'));
      el.disabled = !f || !f.count;
    });

    var create = document.getElementById('create-btn');
    if (create) {
      if (create._title === undefined) create._title = create.title;
      create.disabled = !s.canCreate;
      create.title = s.canCreate ? create._title : (s.createBlocked || create._title);
    }
    var busy = document.getElementById('busy-note');
    if (busy) { busy.hidden = !s.busy; busy.textContent = s.busyText || 'Working...'; }

    $all('[data-win-readout]').forEach(function (el) {
      el.textContent = s.window ? (s.window.width + ' x ' + s.window.height + ' px') : '';
    });
    $all('[data-defaults="clear"]').forEach(function (el) { el.disabled = !s.hasUserDefaults; });

    if (s.toast) toast(s.toast.text, s.toast.kind);
    if (window.palettePage && typeof window.palettePage.render === 'function') {
      try { window.palettePage.render(s); } catch (e) { console.log('palettePage.render', e); }
    }
  }

  function renderField(el, f) {
    if (!f) return;
    var row = el.closest('[data-row]') || el.closest('.opt-row');
    if (row && !row.hasAttribute('data-row')) row.hidden = f.visible === false;
    if (row) row.classList.toggle('is-disabled', f.enabled === false);
    if (f.hint && !el.title && el.tagName !== 'BUTTON') el.title = f.hint;

    if (el.tagName === 'INPUT' && el.type === 'checkbox') {
      el.checked = !!f.value;
    } else if (el.tagName === 'INPUT') {
      var box = el.closest('.field-box');
      if (!(document.activeElement === el && el._dirty)) { el.value = f.text == null ? '' : f.text; el._dirty = false; }
      if (box) {
        box.classList.toggle('is-error', !!f.error);
        var spin = box.querySelector('.spin');
        if (spin) spin.hidden = !f.spin;
        var reset = box.querySelector('.reset-btn');
        if (reset) reset.classList.toggle('is-default', !!f.isDefault);
      } else {
        el.classList.toggle('is-error', !!f.error);
      }
      if (f.error) el.title = f.error; else if (f.hint) el.title = f.hint;
    } else if (el.tagName === 'SELECT') {
      if (f.options && !el._built) {
        el.innerHTML = f.options.map(function (o) {
          return '<option value="' + esc(o.value) + '">' + esc(o.label) + '</option>';
        }).join('');
        el._built = true;
      }
      el.value = f.value;
    } else if (el.classList.contains('seg')) {
      $all('button[data-value]', el).forEach(function (b) {
        b.classList.toggle('is-on', String(b.getAttribute('data-value')) === String(f.value));
      });
    } else if (!el.hasAttribute('data-pick')) {
      el.textContent = f.text == null ? '' : f.text;
    }
  }

  // -------------------------------------------------------------------------
  // Views, tabs, toast, picture tips
  // -------------------------------------------------------------------------
  function showView(name) {
    $all('.view').forEach(function (v) { v.hidden = v.getAttribute('data-view-id') !== name; });
    $all('.palette-header [data-view]').forEach(function (b) {
      b.classList.toggle('is-active', name !== 'main' && b.getAttribute('data-view') === name);
    });
  }

  function activateTab(btn, notify) {
    var bar = btn.closest('.tab-bar');
    if (!bar) return;
    var id = btn.getAttribute('data-tab');
    $all('[data-tab]', bar).forEach(function (b) {
      var on = b === btn;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    // Panels at the same nesting level as the bar (nested tab bars work too).
    var outer = bar.parentElement.closest('.tab-panel');
    $all('.tab-panel[data-tab-content]', bar.parentElement).forEach(function (p) {
      if (p.parentElement.closest('.tab-panel') === outer) {
        p.hidden = p.getAttribute('data-tab-content') !== id;
      }
    });
    if (notify) send('tab', { tab: id });
  }

  function restoreTab(s) {
    if (!s.tab) return;
    var btn = document.querySelector('.tab-bar [data-tab="' + s.tab + '"]');
    if (btn) activateTab(btn, false);
  }

  var toastTimer = null;
  function toast(text, kind) {
    if (!text) return;
    var el = document.getElementById('toast');
    if (!el) {
      el = document.createElement('div');
      el.id = 'toast';
      el.className = 'toast';
      el.setAttribute('role', 'status');
      document.body.appendChild(el);
      el.addEventListener('click', function () { el.hidden = true; });
    }
    el.textContent = text;
    el.className = 'toast ' + (kind === 'error' ? 'is-error' : 'is-ok');
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.hidden = true; }, kind === 'error' ? 6000 : 3500);
  }

  var tipEl = null;
  function showTip(target) {
    var name = target.getAttribute('data-tip-img');
    if (!name) return;
    if (!tipEl) { tipEl = document.createElement('div'); tipEl.className = 'tip-pop'; document.body.appendChild(tipEl); }
    var caption = target.getAttribute('title') || target.getAttribute('data-tip-title') || '';
    if (caption) { target.setAttribute('data-tip-title', caption); target.removeAttribute('title'); }
    tipEl.innerHTML = '<img src="resources/toolclips/' + esc(name) + '.png" alt="">' + (caption ? '<div>' + esc(caption) + '</div>' : '');
    var r = target.getBoundingClientRect();
    tipEl.hidden = false;
    var top = r.bottom + 6;
    if (top + 220 > window.innerHeight) top = Math.max(6, r.top - 226);
    tipEl.style.left = '8px';
    tipEl.style.top = top + 'px';
  }
  function hideTip(target) {
    if (tipEl) tipEl.hidden = true;
    var caption = target && target.getAttribute('data-tip-title');
    if (caption) target.setAttribute('title', caption);
  }

  // -------------------------------------------------------------------------
  // Events
  // -------------------------------------------------------------------------
  function commitInput(input) {
    if (!input._dirty) return;
    input._dirty = false;
    send('set', { key: input.getAttribute('data-field'), value: input.value });
  }

  document.addEventListener('click', function (ev) {
    var t = ev.target;
    var el;
    if ((el = t.closest('[data-spin]'))) {
      var input = el.closest('.field-box').querySelector('input');
      commitInput(input);
      send('spin', { key: el.getAttribute('data-spin'), dir: parseInt(el.getAttribute('data-dir'), 10) });
      return;
    }
    if ((el = t.closest('[data-reset]'))) { send('reset', { key: el.getAttribute('data-reset') }); return; }
    if ((el = t.closest('[data-clear]'))) { send('clear', { key: el.getAttribute('data-clear') }); return; }
    if ((el = t.closest('[data-pick]'))) { send('pick', { key: el.getAttribute('data-pick') }); return; }
    if ((el = t.closest('[data-window]'))) { send('window', { op: el.getAttribute('data-window') }); return; }
    if ((el = t.closest('[data-defaults]'))) { send('defaults', { op: el.getAttribute('data-defaults') }); return; }
    if ((el = t.closest('[data-view]'))) {
      var name = el.getAttribute('data-view');
      var current = document.querySelector('.view:not([hidden])');
      if (el.closest('.palette-header') && current && current.getAttribute('data-view-id') === name) name = 'main';
      showView(name);
      return;
    }
    if ((el = t.closest('.tab-bar [data-tab]'))) { activateTab(el, true); return; }
    if ((el = t.closest('.seg[data-field] button[data-value]'))) {
      send('set', { key: el.closest('.seg').getAttribute('data-field'), value: el.getAttribute('data-value') });
      return;
    }
    if ((el = t.closest('[data-act]'))) {
      var act = el.getAttribute('data-act');
      var data = {};
      var raw = el.getAttribute('data-act-data');
      if (raw) { try { data = JSON.parse(raw); } catch (e) { data = { value: raw }; } }
      if (act === 'close') send('close', {});
      else send('act', { name: act, data: data });
    }
  });

  document.addEventListener('change', function (ev) {
    var t = ev.target;
    if (!t.hasAttribute || !t.hasAttribute('data-field')) return;
    if (t.tagName === 'INPUT' && t.type === 'checkbox') send('set', { key: t.getAttribute('data-field'), value: t.checked });
    else if (t.tagName === 'SELECT') send('set', { key: t.getAttribute('data-field'), value: t.value });
  });

  document.addEventListener('input', function (ev) {
    if (ev.target.matches && ev.target.matches('input.input-text[data-field]')) ev.target._dirty = true;
  });

  document.addEventListener('focusin', function (ev) {
    if (isTextBox(ev.target)) send('focus', { text: true });
  });
  document.addEventListener('focusout', function (ev) {
    var t = ev.target;
    if (!isTextBox(t)) return;
    if (t.matches('input.input-text[data-field]')) commitInput(t);
    setTimeout(function () { if (!isTextBox(document.activeElement)) send('focus', { text: false }); }, 0);
  });

  document.addEventListener('keydown', function (ev) {
    var t = ev.target;
    var inBox = isTextBox(t);
    if (inBox && t.matches('input.input-text[data-field]')) {
      var key = t.getAttribute('data-field');
      var f = field(key);
      if (ev.key === 'Enter') { ev.preventDefault(); commitInput(t); t.blur(); return; }
      if (ev.key === 'Escape') {
        ev.preventDefault();
        t._dirty = false;
        if (f) t.value = f.text;
        send('key', { key: 'Escape', input: true });
        t.blur();
        return;
      }
      if ((ev.key === 'ArrowUp' || ev.key === 'ArrowDown') && f && f.spin) {
        ev.preventDefault();
        commitInput(t);
        send('spin', { key: key, dir: ev.key === 'ArrowUp' ? 1 : -1 });
        return;
      }
      return;
    }
    if (inBox || (t.tagName === 'SELECT')) return;
    if (ev.key === 'Enter') {
      if (t.tagName === 'BUTTON') return; // the button's own click
      if (state && state.creates && state.general && state.general.enterCreates && state.canCreate) {
        ev.preventDefault();
        send('act', { name: 'commit' });
      }
      return;
    }
    if (ev.key === 'Escape') { send('key', { key: 'Escape' }); return; }
    if (state && state.general && state.general.shortcut && ev.key === state.general.shortcut &&
        !ev.ctrlKey && !ev.altKey && !ev.metaKey) {
      ev.preventDefault();
      send('key', { key: 'shortcut' });
    }
  });

  document.addEventListener('mouseover', function (ev) {
    var el = ev.target.closest && ev.target.closest('[data-tip-img]');
    if (el && !el.contains(ev.relatedTarget)) showTip(el);
  });
  document.addEventListener('mouseout', function (ev) {
    var el = ev.target.closest && ev.target.closest('[data-tip-img]');
    if (el && !el.contains(ev.relatedTarget)) hideTip(el);
  });

  var resizeTimer = null;
  window.addEventListener('resize', function () {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(function () { send('ping', {}); }, 200);
  });

  // -------------------------------------------------------------------------
  // Browser preview (no Fusion): render the markup with placeholder values
  // -------------------------------------------------------------------------
  var mock = null;
  function mockSend(action, data) {
    if (!mock) {
      mock = { fields: {}, picking: null, mainPick: null, canCreate: true, creates: true,
        sections: { selection: true, steps: [], defaults: true }, general: { enterCreates: true, shortcut: '`' },
        window: { width: window.innerWidth, height: window.innerHeight }, dark: window.matchMedia &&
          window.matchMedia('(prefers-color-scheme: dark)').matches };
      $all('[data-field]').forEach(function (el) {
        var k = el.getAttribute('data-field');
        mock.fields[k] = { text: el.value || '', value: el.type === 'checkbox' ? el.checked : (el.value || ''),
          spin: el.classList.contains('input-text'), visible: true, enabled: true, count: 0 };
      });
      ['sel_on_open', 'sel_key', 'sel_esc'].forEach(function (k) {
        mock.fields[k] = { label: k.replace('sel_', '').replace('_', ' '), value: true, visible: true };
      });
      mock.fields.win_width = { label: 'Default width (px)', text: '360', value: 360, spin: true, visible: true };
      mock.fields.win_height = { label: 'Default height (px)', text: '560', value: 560, spin: true, visible: true };
      mock.fields.win_location = { label: 'Open palette location', value: 'bottom-right', visible: true, options: [
        { value: 'top-left', label: 'Top-Left' }, { value: 'top-right', label: 'Top-Right' },
        { value: 'bottom-right', label: 'Bottom-Right' }, { value: 'bottom-left', label: 'Bottom-Left' }] };
      $all('[data-pick]').forEach(function (el) {
        var k = el.getAttribute('data-pick');
        if (k !== '@main' && k !== 'edit') { mock.fields[k] = { text: 'None selected', count: 0, visible: true }; mock.mainPick = mock.mainPick || k; }
      });
    }
    if (action === 'set' && mock.fields[data.key]) { mock.fields[data.key].value = data.value; mock.fields[data.key].text = String(data.value); }
    if (action === 'pick') { var k = pickKey(data.key); mock.picking = mock.picking === k ? null : k; }
    if (action === 'act') mock.toast = { text: 'Action: ' + data.name + ' (browser preview)', kind: 'ok' };
    var copy = JSON.parse(JSON.stringify(mock));
    mock.toast = null;
    setTimeout(function () { render(copy); }, 0);
  }

  function boot() {
    enhanceInputs(document);
    var main = document.querySelector('.view[data-view-id="main"]');
    if (main) showView('main');
    // Wait for the Fusion bridge; outside Fusion (plain browser) fall back to the mock.
    var tries = 0;
    (function ready() {
      if (hasBridge()) { send('ready', {}); return; }
      if (++tries > 30) { mockMode = true; send('ready', {}); return; }
      setTimeout(ready, 100);
    })();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();

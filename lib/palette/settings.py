"""Per-palette JSONC settings files.

One ``<name>.jsonc`` per palette in the add-in's settings folder
(``%APPDATA%\\Fusion_Add-in_Settings\\<ADDIN_NAME>`` on Windows,
``~/Library/Application Support/Fusion_Add-in_Settings/<ADDIN_NAME>`` on macOS).

Loading is comment tolerant (``//`` and ``/* */`` comments, trailing commas).
Saving always rewrites the file from the schema: one object per category,
each preceded by a ``// ---- <Category> ----`` comment, in a fixed order, so
category comments and order are never lost by a save or a repair. A file
that cannot be parsed is kept as ``<name>.jsonc.bad`` and replaced by
defaults.
"""
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

from .fields import Field, slug

USER_DEFAULTS = 'User defaults'
LAST_USED = 'Last used'

# Folder shared by all add-ins; each one has its own subfolder.
SHARED_FOLDER = 'Fusion_Add-in_Settings'


# ---------------------------------------------------------------------------
# Location
# ---------------------------------------------------------------------------
def _addin_name() -> str:
    try:
        from ... import config
        return config.ADDIN_NAME
    except Exception:
        return 'FusionAddIn'


def _config_base() -> str:
    if sys.platform == 'win32':
        return os.environ.get('APPDATA') or os.path.expanduser('~')
    if sys.platform == 'darwin':
        return os.path.expanduser('~/Library/Application Support')
    return os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')


def settings_folder() -> str:
    return os.path.join(_config_base(), SHARED_FOLDER, _addin_name())


def move_old_folder() -> None:
    """Move settings from the former ``<ADDIN_NAME>/Settings`` folder.

    Call it before any palette is created (they load their settings then).
    A file that already exists in the new folder is never overwritten; its old
    copy stays where it is. Emptied old folders are removed.
    """
    parent = os.path.join(_config_base(), _addin_name())
    old = os.path.join(parent, 'Settings')
    if not os.path.isdir(old):
        return
    new = settings_folder()
    os.makedirs(new, exist_ok=True)
    for name in os.listdir(old):
        target = os.path.join(new, name)
        if not os.path.exists(target):
            try:
                os.rename(os.path.join(old, name), target)
            except OSError:
                pass  # e.g. locked: tried again on the next start
    for folder in (old, parent):
        try:
            os.rmdir(folder)  # only succeeds when empty
        except OSError:
            break


# ---------------------------------------------------------------------------
# JSONC
# ---------------------------------------------------------------------------
_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/', re.S)


def strip_comments(text: str) -> str:
    """Remove // and /* */ comments outside strings and trailing commas."""
    def repl(m):
        tok = m.group(0)
        return tok if tok.startswith('"') else ''
    text = _TOKEN.sub(repl, text)
    return re.sub(r',(\s*[}\]])', r'\1', text)


def loads(text: str) -> Any:
    return json.loads(strip_comments(text))


def _value(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------
class Store:
    """Values of one settings file, grouped by category.

    categories -- ordered (title, fields) pairs. ``fields`` lists the keys of
    that category in file order (None for free-form categories such as
    "User defaults" / "Last used", which use ``value_fields`` for order).
    """

    def __init__(self, name: str, categories: List[Tuple[str, Optional[List[Field]]]],
                 value_fields: Optional[List[Field]] = None, folder: Optional[str] = None):
        self.name = name
        self.categories = categories
        self.value_fields = value_fields or []
        self.folder = folder or settings_folder()
        self.data: Dict[str, Dict[str, Any]] = {}
        self.load()

    @property
    def path(self) -> str:
        return os.path.join(self.folder, f'{self.name}.jsonc')

    # -- io ---------------------------------------------------------------
    def load(self) -> None:
        self.data = {}
        path = self.path
        if not os.path.isfile(path):
            return
        try:
            with open(path, 'r', encoding='utf-8') as fh:
                raw = loads(fh.read())
            if not isinstance(raw, dict):
                raise ValueError('settings root is not an object')
            for k, v in raw.items():
                if isinstance(v, dict):
                    self.data[k] = dict(v)
        except Exception:
            # Repair: keep the broken file for inspection, start from defaults.
            try:
                os.replace(path, path + '.bad')
            except OSError:
                pass
            self.data = {}
            self.save()

    def save(self) -> None:
        os.makedirs(self.folder, exist_ok=True)
        tmp = self.path + '.tmp'
        with open(tmp, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(self.dumps())
        os.replace(tmp, self.path)

    def dumps(self) -> str:
        lines = ['// Settings file written by the add-in. Comments and order are restored on save.', '{']
        blocks = []
        known = set()
        for title, fields in self.categories:
            key = slug(title)
            known.add(key)
            values = self.data.get(key, {})
            order = [f.key for f in (fields if fields is not None else self.value_fields)]
            labels = {f.key: f.label for f in (fields if fields is not None else self.value_fields)}
            keys = [k for k in order if k in values] + [k for k in values if k not in order]
            blocks.append((title, key, values, keys, labels))
        for key, values in self.data.items():
            if key not in known:
                blocks.append((key.replace('_', ' ').capitalize(), key, values, list(values), {}))
        for i, (title, key, values, keys, labels) in enumerate(blocks):
            lines.append(f'  // ---- {title} ----')
            if not keys:
                lines.append(f'  "{key}": {{}}' + (',' if i < len(blocks) - 1 else ''))
                continue
            lines.append(f'  "{key}": {{')
            for j, k in enumerate(keys):
                comma = ',' if j < len(keys) - 1 else ''
                note = f'  // {labels[k]}' if labels.get(k) else ''
                lines.append(f'    {_value(k)}: {_value(values[k])}{comma}{note}')
            lines.append('  }' + (',' if i < len(blocks) - 1 else ''))
        lines.append('}')
        return '\n'.join(lines) + '\n'

    # -- access -----------------------------------------------------------
    def has(self, category: str, key: str) -> bool:
        return key in self.data.get(slug(category), {})

    def get(self, category: str, key: str, default: Any = None) -> Any:
        return self.data.get(slug(category), {}).get(key, default)

    def set(self, category: str, key: str, value: Any, save: bool = True) -> None:
        self.data.setdefault(slug(category), {})[key] = value
        if save:
            self.save()

    def remove(self, category: str, key: str, save: bool = True) -> None:
        bucket = self.data.get(slug(category))
        if bucket and key in bucket:
            del bucket[key]
            if save:
                self.save()

    def clear(self, category: str, save: bool = True) -> None:
        self.data[slug(category)] = {}
        if save:
            self.save()


# Stores are shared by name, so a palette and the module that reads the same
# file (e.g. General Settings) see the same values.
_stores: Dict[str, Store] = {}


def store(name: str, categories, value_fields=None) -> Store:
    s = _stores.get(name)
    if s is None:
        s = _stores[name] = Store(name, categories, value_fields)
    else:
        # Merge category schema (a later caller may know more categories).
        new_titles = [t for t, _ in categories]
        if all(t in new_titles for t, _ in s.categories):
            s.categories = list(categories)  # superset: take its order
        else:
            titles = {t for t, _ in s.categories}
            for title, fields in categories:
                if title not in titles:
                    s.categories.append((title, fields))
        if value_fields:
            s.value_fields = value_fields
    return s


def forget_all() -> None:
    _stores.clear()

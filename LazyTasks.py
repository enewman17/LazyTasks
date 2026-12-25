"""Fusion add-in entry point (generic boilerplate).

Fusion keeps one Python process for every add-in and never clears
``sys.modules`` between Stop and Run. Without a purge, a re-Run keeps
executing the submodules (commands, lib, config, ...) cached by the previous
Run, so edits made since then are ignored.

Fusion imports this file as a package whose name is generated from the file
path (``__main__<encoded path>_py``), so every relative import below lands
under ``__name__``. The purge therefore needs no add-in specific names and
this file can be copied unchanged into any add-in built from this template.
"""
import importlib
import os
import sys

# ---------------------------------------------------------------------------
# Module cache purge (must run before any of this add-in's own imports)
# ---------------------------------------------------------------------------
_ROOT = os.path.dirname(os.path.abspath(__file__))
_MODULES_DIR = os.path.join(_ROOT, 'lib', 'modules')


def _norm(path: str) -> str:
    return os.path.normcase(os.path.abspath(path))


def _is_inside(path: str, folder: str) -> bool:
    try:
        return os.path.commonpath([_norm(path), _norm(folder)]) == _norm(folder)
    except ValueError:  # different drives on Windows
        return False


def _bundled_top_level_names() -> set:
    """Top-level import names provided by ``lib/modules``."""
    names = set()
    if os.path.isdir(_MODULES_DIR):
        for entry in os.listdir(_MODULES_DIR):
            if entry.startswith(('.', '_')) or entry.endswith(('.dist-info', '.egg-info')):
                continue
            names.add(os.path.splitext(entry)[0])
    return names


def _purge_cached_modules() -> None:
    """Drop every cached module that belongs to this add-in.

    Covers three cases:
      * submodules imported relatively (``__name__ + '.'`` prefix),
      * any module whose source file lives inside this add-in's folder,
      * packages bundled in ``lib/modules``, even if another add-in loaded its
        own copy first, so this add-in always imports the copy it ships.
    """
    prefix = __name__ + '.'
    bundled = _bundled_top_level_names()
    for name, module in list(sys.modules.items()):
        if name == __name__:
            continue
        file = getattr(module, '__file__', None)
        if (name.startswith(prefix)
                or name.split('.', 1)[0] in bundled
                or (isinstance(file, str) and file and _is_inside(file, _ROOT))):
            del sys.modules[name]
    importlib.invalidate_caches()


def _remove_modules_dir_from_path() -> None:
    sys.path[:] = [p for p in sys.path if _norm(p) != _norm(_MODULES_DIR)]


def _prepare_import_path() -> None:
    # Always import from source; no stale .pyc files next to the add-in.
    sys.dont_write_bytecode = True
    _remove_modules_dir_from_path()
    if os.path.isdir(_MODULES_DIR):
        sys.path.insert(0, _MODULES_DIR)


_prepare_import_path()
_purge_cached_modules()

# ---------------------------------------------------------------------------
# Add-in imports (only after the purge above)
# ---------------------------------------------------------------------------
from . import commands  # noqa: E402
from .lib import fusionAddInUtils as futil  # noqa: E402


def run(context):
    try:
        # Runs the start function of each command listed in commands/__init__.py
        commands.start()
    except:
        futil.handle_error('run')


def stop(context):
    try:
        # Remove all of the event handlers the add-in created
        futil.clear_handlers()
        # Runs the stop function of each command listed in commands/__init__.py
        commands.stop()
    except:
        futil.handle_error('stop')
    finally:
        # Leave nothing cached behind for the next Run or for other add-ins
        _purge_cached_modules()
        _remove_modules_dir_from_path()

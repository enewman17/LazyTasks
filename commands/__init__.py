"""Command registry for LazyTasks add-in."""

from ..lib import fusionAddInUtils as futil
from ..lib import legacy_settings, ribbon

# Before the command imports: palettes load their settings when they are created.
try:
    legacy_settings.import_old_settings()
except Exception:
    futil.handle_error('import of the old settings')

from .masterPalette import entry as masterPalette  # noqa: E402
from .generalSettings import entry as generalSettings  # noqa: E402

commands = [
    masterPalette,
    generalSettings,
]


def start():
    ribbon.create()  # first: the commands put their buttons in its panel
    for command in commands:
        command.start()


def stop():
    try:
        for command in commands:
            try:
                command.stop()
            except Exception:
                futil.handle_error(f'stop {command.CMD_NAME}')
    finally:
        ribbon.remove()

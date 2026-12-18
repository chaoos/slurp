"""Map a directory in the terminal (DriveScreen): Keep mapped, a checkbox checked at first with what it means; Mount
here passes it on (the app keeps the drive mapped: tests/unit/test_drive_keep.py); unchecked, as chosen before."""
import asyncio
import types

from textual.widgets import Checkbox, Static

from slurp import linkview as LV
from slurp.links import mounts
from slurp.ui.app import Slurp
from slurp.ui.screens.links import DriveScreen


def test_keep_mapped_in_the_terminal(check, monkeypatch):
  from slurp.cluster import remote
  from slurp.ui.screens import files
  monkeypatch.setattr(files, "with_places", lambda *a, **k: None)
  monkeypatch.setattr(remote, "in_background", lambda owner, work, done, **kw: done(True))
  connection = types.SimpleNamespace(ready=True, home="/users/me", control_path="", ready_at=None)
  daint = types.SimpleNamespace(name="daint", destination="daint", connection=connection, drive=None)
  async def main():
    app = Slurp()
    asked = []
    async with app.run_test(size=(160, 50)) as pilot:
      await pilot.pause(0.3)
      monkeypatch.setattr(app, "mount_drive", lambda c, path, read_only, where=None, tell=None, keep=None: asked.append((path, keep)))
      app.push_screen(DriveScreen(daint, "/users/me"))
      await pilot.pause(0.3)
      keep = app.screen.query_one("#drive-keep", Checkbox)
      text = str(app.screen.query_one("#drive-keep-text", Static).render())
      check("Keep mapped: checked at first, with what it means", keep.value is True and not keep.disabled
            and str(keep.label) == LV.DRIVE_KEEP_LABEL and text == LV.DRIVE_KEEP_TEXT, (keep.value, text))
      app.screen.query_one("#drive-mount").press()
      await pilot.pause(0.2)
      check("Mount here: kept mapped", asked == [(daint.drive.path, True)], asked)
      keep.value = False
      await pilot.pause(0.1)
      app.screen.query_one("#drive-mount").press()
      await pilot.pause(0.2)
      check("…unchecked: not", asked[-1:] == [(daint.drive.path, False)], asked)
      app.screen.dismiss(None)
      await pilot.pause(0.2)
      mounts.save(daint, "/home/me/mnt/daint", False, keep=False)
      daint.drive = None
      app.push_screen(DriveScreen(daint, "/users/me"))
      await pilot.pause(0.3)
      check("opened again: as chosen before", app.screen.query_one("#drive-keep", Checkbox).value is False)
  asyncio.run(main())

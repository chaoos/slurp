"""A tab's drive on the machine slurp runs on, kept mapped (Map a directory: Keep mapped, checked at first): the config
remembers it (drive_mounts[destination]: "keep", and "mounted" while it is mounted and not unmounted by the user);
as slurp starts, such a drive is mounted again once its tab is connected (Slurp.restore_drives); Unmount and closing
the tab end that, quitting slurp does not."""
import asyncio
import shutil
import os
import types

from slurp.config import load_config
from slurp.links import mounts


def cluster_of(destination="daint", ready=True):
  connection = types.SimpleNamespace(ready=ready, home="/users/me", control_path="/nowhere/control", ready_at=None)
  return types.SimpleNamespace(name=destination, destination=destination, connection=connection, drive=None)

def entry(destination="daint"):
  return (load_config().get("drive_mounts") or {}).get(destination)


def test_the_config_remembers_it(check):
  daint = cluster_of()
  check("nothing chosen yet: kept mapped (the default), nothing to mount again", mounts.saved_keep(daint) is True and mounts.kept(daint) is None)
  mounts.save(daint, "/home/me/mnt/daint", False, "/scratch/me")
  check("a drive saved as before (no keep given): no keep in the config, nothing to mount again", entry() == {"path": "/home/me/mnt/daint", "read_only": False, "remote": "/scratch/me"}
        and mounts.kept(daint) is None, entry())
  mounts.set_mounted(daint, True)
  check("…mounted (an entry without keep: kept mapped): mounted again as slurp starts", mounts.kept(daint) == ("/home/me/mnt/daint", False, "/scratch/me"), entry())
  mounts.save(daint, "/home/me/mnt/x", True, "", keep=False)
  check("saved with Keep mapped unchecked: remembered; whether it is mounted stays; not mounted again", mounts.saved_keep(daint) is False
        and entry() == {"path": "/home/me/mnt/x", "read_only": True, "keep": False, "mounted": True} and mounts.kept(daint) is None, entry())
  mounts.save(daint, "/home/me/mnt/x", True)
  check("saved again without keep: Keep mapped as before", mounts.saved_keep(daint) is False, entry())
  mounts.save(daint, "/home/me/mnt/x", True, keep=True)
  check("checked: mounted again, the login directory", mounts.kept(daint) == ("/home/me/mnt/x", True, ""), entry())
  mounts.set_mounted(daint, False)
  check("unmounted by the user: not mounted again", mounts.kept(daint) is None and entry()["mounted"] is False and mounts.saved_keep(daint) is True, entry())
  mounts.set_mounted(cluster_of("eiger"), True)
  check("mounted, of a tab with no entry: nothing written", entry("eiger") is None, load_config().get("drive_mounts"))


def test_mount_saves_keep(check, tmp_path, monkeypatch):
  async def fake_exec(*argv, **kw):
    raise OSError("not in this test")
  monkeypatch.setattr(mounts, "available", lambda: None)
  monkeypatch.setattr(mounts, "mount_table", lambda: {})
  monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)
  drive = mounts.LocalDrive(cluster_of())
  check("a new drive: Keep mapped", drive.keep is True)
  asyncio.run(drive.mount(str(tmp_path / "a"), False, "", None, keep=False))
  check("mounted with Keep mapped unchecked: the drive and the config say so", drive.keep is False and entry()["keep"] is False, entry())
  asyncio.run(drive.mount(str(tmp_path / "b"), False, ""))
  check("mounted again by slurp (no keep given: a lost connection, Remount): as chosen", drive.keep is False and entry()["keep"] is False, entry())
  check("a drive made later: what was chosen", mounts.LocalDrive(cluster_of()).keep is False)
  if drive.link:
    shutil.rmtree(os.path.dirname(drive.link), ignore_errors=True)


def app_of(*clusters):
  """A stand-in of the app, as its drive functions use it"""
  mounted = []
  app = types.SimpleNamespace(clusters=list(clusters), drives_restored=set(), mounted=mounted, told=[],
                              mount_drive=lambda c, path, read_only, remote=None, tell=None, keep=None: mounted.append((c.name, path, read_only, remote)),
                              notice=lambda *a, **k: app.told.append(a[1]), drive_said=lambda c, text, *a: app.told.append(text),
                              drive_asker=lambda *a, **k: None, refresh_status=lambda: None,
                              webui=types.SimpleNamespace(core=types.SimpleNamespace(links_changed=lambda: None)))
  return app


def test_mounted_again_as_slurp_starts(check):
  from slurp.ui.app import Slurp
  daint, eiger, jureca, local = cluster_of("daint"), cluster_of("eiger", ready=False), cluster_of("jureca"), cluster_of("")
  for c, keep in ((daint, True), (eiger, True), (jureca, False)):
    mounts.save(c, f"/home/me/mnt/{c.name}", False, "/scratch/me", keep=keep)
    mounts.set_mounted(c, True)
  twin = cluster_of("daint") # (a second tab of the same cluster)
  app = app_of(daint, eiger, jureca, local, twin)
  Slurp.restore_drives(app)
  check("kept and mounted when slurp ended, its tab connected: mounted again, once per cluster; not kept, the local tab: not",
        app.mounted == [("daint", "/home/me/mnt/daint", False, "/scratch/me")], app.mounted)
  eiger.connection.ready = True
  Slurp.restore_drives(app)
  Slurp.restore_drives(app)
  check("a tab connected later: then, once", app.mounted[1:] == [("eiger", "/home/me/mnt/eiger", False, "/scratch/me")], app.mounted)
  fresh = app_of(daint)
  daint.drive = types.SimpleNamespace(state="mounted")
  Slurp.restore_drives(fresh)
  check("its drive is mounted already: nothing", fresh.mounted == [], fresh.mounted)


def test_unmounted_by_the_user_not_by_quitting(check):
  from slurp.ui.app import Slurp
  daint = cluster_of()
  mounts.save(daint, "/home/me/mnt/daint", False, keep=True)
  app = app_of(daint)
  drive = types.SimpleNamespace(cluster=daint, path="/home/me/mnt/daint", keep=True)
  Slurp.drive_event(app, "mounted", drive, "")
  check("mounted: remembered as mounted (mounted again as slurp starts), and said", entry()["mounted"] is True and mounts.kept(daint) is not None
        and app.told == ["drive mounted at /home/me/mnt/daint"], (entry(), app.told))
  Slurp.drive_unmapped(app, daint)
  check("unmounted by the user (Unmount, its tab closed): not mounted again", entry()["mounted"] is False and mounts.kept(daint) is None, entry())
  Slurp.drive_event(app, "mounted", drive, "again")
  check("mounted again by slurp (its connection back): mounted", entry()["mounted"] is True, entry())
  real = mounts.LocalDrive(cluster_of())
  real.stop()
  check("slurp quits (its drives stop): still mounted again at the next start", mounts.kept(daint) is not None, entry())

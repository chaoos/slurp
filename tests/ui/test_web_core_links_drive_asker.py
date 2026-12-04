"""Who is told how a mount or unmount went: the browser that asked, until the asked work has ended (the drive kept the
last browser's tell until the next mount or unmount: what happened to the drive later by itself, or as slurp quit,
went to that browser, a page that may be long gone), and a tell that fails does not break the terminal's notice"""
import asyncio
import types

from slurp.state import ClusterState
from slurp.ui.app import Slurp
from test_web_core_links import Connection, Drive, notes, teller, until, web_runs


PROC = types.SimpleNamespace(pid=4711, returncode=None) # (an sshfs that runs)


class LikeSshfs(Drive):
  """A drive whose mount and unmount end later, as sshfs's: the event comes after the call returned"""
  async def mount(self, path, read_only, sftp_server="", remote=None, keep=None):
    self.calls.append(("mount", path))
    self.path, self.proc, self.state = path, PROC, "mounting"
    return ""

  async def unmount(self, lazy=False):
    self.calls.append(("unmount", lazy))
    self.state = "unmounting"
    return ""

  async def remount(self, sftp_server=None):
    self.calls.append(("remount",))
    self.state, self.proc = "unmounted", None
    self.events("ended", self, "")
    self.proc, self.state = PROC, "mounting"
    return ""

  def came(self):
    self.state, self.proc = "mounted", PROC
    self.events("mounted", self, "")

  def went(self, message=""):
    self.state, self.proc = "unmounted", None
    self.events("ended", self, message)


def test_the_browser_that_asked_is_told_until_its_work_ended(check):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      jedi = ClusterState("jedi", "jedi")
      try:
        await pilot.pause(0.5)
        core, pushed, server = web_runs(app)
        jedi.uid = 4242
        jedi.connection = Connection(ready=True, state="ready", wanted=True, latency=0.01, home="/users/me", user="me", close=lambda: None, generation=7,
                                     identity="me@jedi", responding=lambda: None)
        jedi.ready_generation, jedi.loaded = 7, True
        app.clusters.append(jedi)
        jedi.drive = drive = LikeSshfs(jedi, app.drive_event)
        told, tell = teller()
        app.mount_drive(jedi, "/mnt/x", False, "/users/me", tell=tell)
        await until(pilot, lambda: drive.calls == [("mount", "/mnt/x")])
        await pilot.pause(0.2)
        check("Mount here from a browser: sshfs runs, nothing said yet; the browser is still the one that asked", told == [] and drive.asked_by is tell, told)
        drive.came()
        check("mounted: said to the browser that asked, which is forgotten then", told == [("drive mounted at /mnt/x", "information", "jedi", 5)] and drive.asked_by is None, told)
        del told[:]
        drive.went() # (slurp quits and unmounts it; or it was unmounted in the terminal)
        await until(pilot, lambda: "drive at /mnt/x unmounted" in notes(app), 2)
        check("what happens to the drive later is not that browser's: the terminal hears it", told == [] and "drive at /mnt/x unmounted" in notes(app), (told, notes(app)))
        drive.came()
        check("…mounted again by itself: the same", told == [], told)
        app.unmount_drive(jedi, tell=tell)
        await until(pilot, lambda: drive.calls[-1] == ("unmount", False))
        await pilot.pause(0.2)
        check("Unmount from a browser: asked, sshfs still ends", told == [] and drive.asked_by is tell, told)
        drive.went()
        check("…unmounted: said there, and forgotten", told == [("drive at /mnt/x unmounted", "information", "jedi", 4)] and drive.asked_by is None, told)
        del told[:]
        drive.came(); drive.went()
        check("…what follows: not there", told == [], told)
        drive.came()
        app.remount_drive(jedi, tell=tell)
        await until(pilot, lambda: drive.calls[-1] == ("remount",))
        await pilot.pause(0.2)
        check("Remount from a browser: its unmount is said there, and it is still the one that asked", told == [("drive at /mnt/x unmounted", "information", "jedi", 4)]
              and drive.asked_by is tell, told)
        drive.came()
        check("…and its mount; then forgotten", told[1:] == [("drive mounted at /mnt/x", "information", "jedi", 5)] and drive.asked_by is None, told)
        del told[:]
        app.mount_drive(jedi, "/mnt/x", False, "/users/me", tell=tell)
        await until(pilot, lambda: drive.calls[-1] == ("mount", "/mnt/x"))
        await pilot.pause(0.2)
        drive.went("sshfs: connection reset")
        await until(pilot, lambda: any("connection reset" in n for n in notes(app)), 2)
        check("a mount that sshfs gives up: said in the terminal (and to the tab's browsers), the asking one forgotten",
              drive.asked_by is None and any("drive at /mnt/x ended: sshfs: connection reset" in n for n in notes(app))
              and any(t == "notice" and "sshfs: connection reset" in d[1] for _, t, d in pushed), notes(app))
        drive.came()
        check("…a later mount by itself: not there", told == [], told)
        # a mount that is refused, and one whose nothing runs after: forgotten when the call ended
        refusing = Drive(jedi, app.drive_event)
        refusing.fail = "something is mounted at /mnt/x already"
        jedi.drive = refusing
        app.mount_drive(jedi, "/mnt/x", False, "/users/me", tell=tell)
        ok = await until(pilot, lambda: bool(told))
        await pilot.pause(0.2)
        check("a mount that is refused: why, to the browser that asked; forgotten", ok and told == [("drive of jedi: something is mounted at /mnt/x already", "error", "jedi", 10)]
              and refusing.asked_by is None, told)
        idle = LikeSshfs(jedi, app.drive_event)
        jedi.drive = idle
        app.unmount_drive(jedi, tell=tell) # (nothing is mounted: no sshfs that would say how it ended)
        await until(pilot, lambda: idle.calls == [("unmount", False)])
        await pilot.pause(0.2)
        check("an unmount of nothing: no event will come, the asking browser is forgotten with the call", idle.asked_by is None)
        # a tell that fails (its page is gone in a way its tell does not take)
        def broken(*a):
          raise RuntimeError("the page is gone")
        jedi.drive = drive
        app.mount_drive(jedi, "/mnt/y", False, "/users/me", tell=broken)
        await until(pilot, lambda: drive.calls[-1] == ("mount", "/mnt/y"))
        raised = None
        try:
          drive.came()
        except RuntimeError as e:
          raised = e
        await until(pilot, lambda: "drive mounted at /mnt/y" in notes(app), 2)
        check("a tell that raises does not raise into the drive's event: the terminal was told, the snapshot follows",
              raised is None and "drive mounted at /mnt/y" in notes(app) and drive.asked_by is None, (raised, notes(app)))
      finally:
        jedi.drive = None
        if jedi in app.clusters:
          app.clusters.remove(jedi)
        app.webui.server = None
        await app.link_manager.stopped()
  asyncio.run(main())

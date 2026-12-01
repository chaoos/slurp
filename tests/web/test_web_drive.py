"""A tab's drive on the machine slurp runs on, in the web UI (web/drive.py; NiceGUI's simulated browser): the section
of the links' dialog (the terminal's rows and the buttons that fit each state, Unmount, Remount, Force unmount after
its question, Mount…: the window) and the window Map a directory (titled with where it mounts, the tab's places, a
path typed in, Mount here with its refusals, the fields not to change while it is mounted, not possible on the local
tab, Make a link…: the setup of a drive link). What a mount says comes to the browser that asked, and to the
terminal. The drives are stand-ins (fake_links.FakeDrive: no sshfs, nothing is mounted)."""

import pytest

from endpointkit import button, by_testid, click, dialogs, text_of, top
from nicekit import emit
from weblinkkit import notes, opened, until, with_tabs

pytest.importorskip("nicegui")

from slurp import linkview as LV  # noqa: E402

KEEP = "no-backdrop-dismiss" # (QDialog: a click beside it does not close it; Esc does)
BUTTONS = ("⏏ Mount…", "Unmount", "Remount", "Force unmount")


def type_in(field, value):
  """The browser's user types into a field, picks an entry of a list ({"value": its index, "label"}) or flips a switch"""
  for kind in ("update:value", "update:modelValue"):
    emit(field, kind, value)

def shown_buttons(box, among=BUTTONS):
  from nicegui import ui
  return [b.text for b in box.descendants() if isinstance(b, ui.button) and b.visible and b.text in among]

def fields(window):
  """(the list of places, the directory, Mount at, Read only) of the window Map a directory"""
  from nicegui import ui
  inside = list(window.descendants())
  return (next(e for e in inside if isinstance(e, ui.select)), by_testid(window, "drive-remote"), by_testid(window, "drive-path"),
          next(e for e in inside if isinstance(e, ui.switch)))

async def window_of(user, core, n=1):
  await until(core, lambda: len(dialogs(user)) >= n and by_testid(top(user), "drive-window-title") is not None, 3)
  found = top(user)
  return found if found is not None and by_testid(found, "drive-window-title") is not None else None


def test_the_window_map_a_directory(check, core, monkeypatch):
  from test_pages import simulate
  from nicegui import background_tasks, ui
  from slurp.web import drive as web_drive, linksetup
  local, daint, jureca = with_tabs(core)
  setups = []
  async def open_setup(view, kind, uid=None, job=None, node=None):
    setups.append((kind, uid, len(dialogs_now())))
  monkeypatch.setattr(linksetup, "open_setup", open_setup)
  dialogs_now = lambda: []
  async def scenario(user, server):
    nonlocal dialogs_now
    view = await opened(user, server, core)
    dialogs_now = lambda: dialogs(user)
    map_button = next(b for b in user.client.elements.values() if isinstance(b, ui.button) and "Map a directory…" in (b.text or "") and b.visible)
    click(map_button)
    click(map_button) # (a second click while the cluster is asked)
    window = await window_of(user, core)
    await until(core, lambda: False, 0.2)
    check("Map a directory… beside Shell: its window, once; it asks: a click beside it does not close it", window is not None and len(dialogs(user)) == 1
          and window.props.get(KEEP) is True and "persistent" not in window.props, len(dialogs(user)))
    text = text_of(window)
    check("its title, and where it mounts: on the machine slurp runs on, by its name (decision 4)", by_testid(window, "drive-window-title").text == "⏏ Map a directory: daint"
          and f"On the machine slurp runs on ({core.links()['host']})" in text, text[:200])
    check("…the terminal's words, with the web's own place for its state (no connection window here); the other half: on your own machine",
          "sshfs through the session of this tab (no login); slurp shows its state in the list of links (the header's ⇄) and unmounts it when it quits." in text
          and "connection window" not in text and "Not possible" not in text and LV.DRIVE_OWN_TITLE in text and LV.DRIVE_OWN_TEXT in text, text)
    check("the app hears that it shows this tab's drive", core.link_viewers == {(user.client.id, "drive 11"): 11}, core.link_viewers)
    place, remote, path, read_only = fields(window)
    check("the tab's places and Other; the home at first, the path where it was mounted last, not read only",
          place.options == {"/users/me": "Home", "/scratch/me": "Scratch", LV.OTHER_PLACE: LV.OTHER_PLACE} and place.value == "/users/me" and remote.value == "/users/me"
          and path.value == "/home/me/mnt/daint" and read_only.value is False, (place.options, place.value, remote.value, path.value))
    check("the fields say whose paths they are (the terminal's tooltips)", LV.DRIVE_FIELD_TIPS["path"] in str([e.text for e in window.descendants() if isinstance(e, ui.tooltip)])
          and "on the machine slurp runs on" in LV.DRIVE_FIELD_TIPS["path"])
    check("nothing mounted: Mount here, no Unmount; the state", shown_buttons(window, ("Unmount", "Mount here")) == ["Mount here"]
          and text_of(by_testid(window, "drive-state")) == "not mounted (path /home/me/mnt/daint)", text_of(by_testid(window, "drive-state")))
    type_in(place, {"value": 1, "label": "Scratch"})
    check("a place chosen: its path", place.value == "/scratch/me" and remote.value == "/scratch/me", (place.value, remote.value))
    type_in(remote, "/scratch/me/")
    check("a path typed in picks its place in the list, and stays as typed", place.value == "/scratch/me" and remote.value == "/scratch/me/", (place.value, remote.value))
    type_in(remote, "/scratch/me/runs")
    check("…one that is no place: Other", place.value == LV.OTHER_PLACE and remote.value == "/scratch/me/runs", (place.value, remote.value))
    type_in(place, {"value": 0, "label": "Home"})
    type_in(place, {"value": 2, "label": LV.OTHER_PLACE})
    check("Other chosen: the path stays, to be typed over", remote.value == "/users/me" and place.value == LV.OTHER_PLACE, (place.value, remote.value))
    type_in(remote, "/users/me")
    # Mount here and its refusals
    type_in(path, "  ")
    click(button(window, "Mount here"))
    await until(core, lambda: LV.NO_PATH in notes(user), 2)
    check("Mount here without a path: refused, said here", LV.NO_PATH in notes(user) and 11 not in core.xfer.drives or core.xfer.drives[11].calls == [], notes(user))
    type_in(path, "/home/me/mnt/x")
    type_in(remote, "/nowhere")
    click(button(window, "Mount here"))
    await until(core, lambda: "/nowhere is no directory on daint" in notes(user), 2)
    check("…of what is no directory on the cluster: the app's refusal, said here; the window stays with what was typed",
          "/nowhere is no directory on daint" in notes(user) and core.xfer.drives[11].calls == [] and window.value and path.value == "/home/me/mnt/x", notes(user))
    type_in(remote, "~/../../scratch/me")
    type_in(remote, "/scratch/me")
    type_in(read_only, True)
    click(button(window, "Mount here"))
    drive = core.xfer.drives[11]
    await until(core, lambda: "drive mounted at /home/me/mnt/x" in notes(user), 2)
    check("Mount here: the app mounts that directory there, read only; how it went is told to this browser, and to the terminal",
          drive.calls == [("mount", "/home/me/mnt/x", True, "/usr/lib/ssh/sftp-server", "/scratch/me")] and "drive mounted at /home/me/mnt/x" in notes(user)
          and any(n[0] == "drive mounted at /home/me/mnt/x" for n in core.xfer.notes), (drive.calls, notes(user)))
    await until(core, lambda: shown_buttons(window, ("Unmount", "Mount here")) == ["Unmount"], 2)
    check("mounted: Unmount in place of Mount here, the fields not to change, its state",
          shown_buttons(window, ("Unmount", "Mount here")) == ["Unmount"] and not place.enabled and not remote.enabled and not path.enabled
          and text_of(by_testid(window, "drive-state")).startswith("mounted at /home/me/mnt/x since ") and window.value, text_of(by_testid(window, "drive-state")))
    drive.fail = "target is busy"
    click(button(window, "Unmount"))
    await until(core, lambda: "drive of daint: target is busy" in notes(user), 2)
    check("an unmount that fails: its error comes to this browser", "drive of daint: target is busy" in notes(user) and shown_buttons(window, ("Unmount", "Mount here")) == ["Unmount"], notes(user)[-1:])
    click(button(window, "Unmount"))
    await until(core, lambda: shown_buttons(window, ("Unmount", "Mount here")) == ["Mount here"], 2)
    check("Unmount: unmounted, said; Mount here and the fields again", "drive at /home/me/mnt/x unmounted" in notes(user) and place.enabled and remote.enabled and path.enabled
          and shown_buttons(window, ("Unmount", "Mount here")) == ["Mount here"], notes(user)[-1:])
    drive.fail = "sshfs: the mount point is not empty"
    click(button(window, "Mount here"))
    await until(core, lambda: "drive of daint: sshfs: the mount point is not empty" in notes(user), 2)
    check("a mount that fails later: its error comes to this browser too", "drive of daint: sshfs: the mount point is not empty" in notes(user), notes(user)[-1:])
    check("Make a link… can be clicked (asyncssh is there)", button(window, "Make a link…").enabled)
    click(button(window, "Make a link…"))
    await until(core, lambda: bool(setups), 2)
    check("Make a link…: the window closes, then the setup of a drive link of this tab (web/linksetup.py)", setups == [("drive", 11, 0)] and not core.link_viewers, (setups, core.link_viewers))
    # what was mounted last is where the window starts
    drive.state, drive.remote, drive.path, drive.read_only = "mounted", "/scratch/me/runs", "/home/me/mnt/x", True
    core.links_changed()
    click(map_button)
    window = await window_of(user, core)
    place, remote, path, read_only = fields(window)
    await until(core, lambda: not path.enabled, 2)
    check("opened while it is mounted: what is mounted, not to change; Unmount", (place.value, remote.value, path.value, read_only.value) == (LV.OTHER_PLACE, "/scratch/me/runs", "/home/me/mnt/x", True)
          and not place.enabled and not remote.enabled and not path.enabled and shown_buttons(window, ("Unmount", "Mount here")) == ["Unmount"], (place.value, remote.value))
    for d in dialogs(user):
      d.submit(None) # (Esc)
    ok = await until(core, lambda: not core.link_viewers and not dialogs(user), 2)
    check("Esc: closed, the app hears that it is not shown any more; no setup", ok and len(setups) == 1, (core.link_viewers, setups))
    # where it cannot be: no sshfs on the machine slurp runs on; no asyncssh
    core.local_reason = "needs sshfs on the machine slurp runs on (e.g. apt install sshfs)"
    from slurp.links import share
    monkeypatch.setattr(share, "available", lambda: "needs asyncssh (pip install asyncssh)")
    drive.state = "unmounted"
    core.links_changed()
    click(map_button)
    window = await window_of(user, core)
    place, remote, path, read_only = fields(window)
    link = button(window, "Make a link…")
    check("no sshfs on the machine slurp runs on: said why, the upper half cannot be used",
          "Not possible: needs sshfs on the machine slurp runs on (e.g. apt install sshfs)" in text_of(window) and not any(f.enabled for f in (place, remote, path, read_only))
          and not button(window, "Mount here").enabled, text_of(window)[:300])
    check("no link can be made: Make a link… says why", not link.enabled and ("needs asyncssh (pip install asyncssh)", f"#{link.html_id}") in
          [(e.text, e.props.get("target")) for e in window.descendants() if isinstance(e, ui.tooltip)], [e.text for e in window.descendants() if isinstance(e, ui.tooltip)])
    click(button(window, "Close"))
    await until(core, lambda: not core.link_viewers and not dialogs(user), 2)
    monkeypatch.undo()
    monkeypatch.setattr(linksetup, "open_setup", open_setup)
    core.local_reason = None
    # the local tab, a tab that is not logged in
    with view.area:
      task = background_tasks.create(web_drive.open_drive(view, 10), name="map a directory", context=view.client) # (as TabPanel.map_directory)
      window = await window_of(user, core)
      place, remote, path, read_only = fields(window)
      check("the local tab: not possible on the machine slurp runs on (its files are there already); a link for your own machine is",
            f"Not possible: {LV.LOCAL_TAB}" in text_of(window) and not any(f.enabled for f in (place, remote, path, read_only)) and not button(window, "Mount here").enabled
            and button(window, "Make a link…").enabled and by_testid(window, "drive-window-title").text == "⏏ Map a directory: Local", text_of(window)[:300])
      click(button(window, "Make a link…"))
      await until(core, lambda: task.done(), 2)
      check("…Make a link…: the setup of a drive link of the local tab", setups[-1][:2] == ("drive", 10), setups)
      before = len(dialogs(user))
      await web_drive.open_drive(view, 12)
      check("a tab that is not logged in: said, no window", "jureca: log in first" in notes(user) and len(dialogs(user)) == before and not core.link_viewers, notes(user)[-1:])
    check("nothing was mounted on a loop of the test's own making: the stand-in drive saw every call",
          [c[0] for c in drive.calls] == ["mount", "unmount", "unmount", "mount"], drive.calls)
  simulate(core, scenario)

"""The web UI over the fake core of its unit tests (tests/web/nicekit.py), in a process of its own, for the browser tests of
its dialogs (test_web_dialogs.py): what they look like and do in a browser needs no cluster.

python dialogs_page.py PORT DIR: serves http://127.0.0.1:PORT/. A line on its stdin is a dialog to open in the page opened
last (DIALOGS), its answer on stdout a line too ("ok", or what went wrong)."""
import asyncio
import os
import shutil
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "web"), os.path.join(HERE, "..")]

MANY = 500 # files of the directory the pickers list
LONG = "echo " + "a-command-of-many-words " * 60


def make_files(folder):
  """The directory the pickers list: two folders and many files"""
  work = os.path.join(folder, "results_of_the_long_run")
  for name in ("deep", "plots"):
    os.makedirs(os.path.join(work, name))
  for k in range(MANY):
    with open(os.path.join(work, f"file{k:03}.dat"), "w") as f:
      f.write("".join(f"step {i} of {k}\n" for i in range(20)))
  return work


def fake_core():
  """The fake core with its tabs: Local, daint (connected, with categories, a quota), jureca (not connected); two phones
  are signed in"""
  import test_connwindow
  import test_quota_page
  from categorykit import with_categories
  from nicekit import TABS, FakeCore
  core = FakeCore(TABS)
  _, daint, _ = with_categories(core)
  daint.connection = test_connwindow.connection()
  core.quota_answer = test_quota_page.answer()
  core.phone_in()
  core.phone_in("Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36")
  return core


def dialogs(work):
  """name -> what opens it: fn(view, its tab Local, its tab daint), a coroutine that ends when the dialog closes"""
  from slurp.web import (about, clipboard, connwindow, dirview, drive, filepick, help, interactive, job_actions, linklist, linkwindow, newscript, options, pathpick, phones,
                         quota, sshform, tabsbar, transferwizard, update)
  async def paths(view, many):
    view.show_transfers("list")
    snapshot = await view.transfers_panel.need_endpoints("a test")
    return await pathpick.pick_paths(view, next(e for e in snapshot["endpoints"] if e["id"] == "local"), work, many)
  async def links(view, one=False): # (the tab's drive does not answer, sshfs says why; one: only one link is listed)
    core = view.core
    if not core.manager_links.links:
      shell = core.link("shell", "daint")
      core.session(shell, term="xterm", size=(120, 40), bytes_in=2048, bytes_out=1024)
      core.link("web", "daint", cloudflare=True)
    all_of_them = core.manager_links.links
    core.manager_links.links = all_of_them[-1:] if one else all_of_them
    drive = core.xfer.drive_of(core.cluster(11))
    await drive.mount("/home/me/mnt/daint", False, "/usr/lib/ssh/sftp-server", "/scratch/project_465000123/me")
    drive.state = "broken"
    drive.messages = ["read: Connection reset by peer", "remote host has disconnected", "failed to reconnect: Connection timed out during banner exchange"]
    await linklist.open_links(view)
    await drive.unmount() # (for the window Map a directory)
    core.manager_links.links = all_of_them
  async def site(view):
    return await sshform.choose_site(view, (await view.core.ssh_form())["sites"])
  return {
    "about": lambda view, local, daint: about.open_about(view), "close tab": lambda view, local, daint: tabsbar.close_tab(view, 11),
    "connection": lambda view, local, daint: connwindow.open_connection(view, 11), "copy": lambda view, local, daint: clipboard.copy_text(LONG, "the command"),
    "directory": lambda view, local, daint: dirview.open_directory(local), "drive": lambda view, local, daint: drive.open_drive(view, 11),
    "file": lambda view, local, daint: filepick.pick_file(local, "The progress file of job 7001", work), "help": lambda view, local, daint: help.open_help("JobList"),
    "helper": lambda view, local, daint: linkwindow.helper_setup(view), "interactive job": lambda view, local, daint: interactive.open_interactive_job(local),
    "links": lambda view, local, daint: links(view), "one link": lambda view, local, daint: links(view, one=True),
    "new script": lambda view, local, daint: newscript.open_new_script(local), "notes": lambda view, local, daint: job_actions.notes_dialog("7001", "# Notes"),
    "options": lambda view, local, daint: options.open_options(view), "phones": lambda view, local, daint: phones.open_phones(view),
    "quota": lambda view, local, daint: quota.open_quota(daint),
    "site": lambda view, local, daint: site(view), "sources": lambda view, local, daint: paths(view, True),
    "destination": lambda view, local, daint: paths(view, False), "ssh": lambda view, local, daint: sshform.new_tab(view),
    "update": lambda view, local, daint: update.open_update(view, "99.0"), "wizard": lambda view, local, daint: transferwizard.open_wizard(view)}


async def serve(core, port):
  """The web UI (on its own thread and socket) at a port of this machine"""
  from slurp.web.server import WebServer
  server = core.server = WebServer(core)
  path = await asyncio.to_thread(server.start)
  async def relay(reader, writer):
    up_reader, up_writer = await asyncio.open_unix_connection(path)
    async def pipe(a, b):
      try:
        while data := await a.read(65536):
          b.write(data)
          await b.drain()
      except OSError:
        pass
      finally:
        b.close()
    await asyncio.gather(pipe(reader, up_writer), pipe(up_reader, writer))
  await asyncio.start_server(relay, "127.0.0.1", port)
  return server


async def open_dialog(known, name):
  """Open a dialog in the page opened last, on the web UI's loop; what goes wrong at once is said"""
  from nicegui import Client
  client = next(c for c in reversed(list(Client.instances.values())) if hasattr(c, "slurp_view") and c.has_socket_connection)
  view = client.slurp_view
  async def opened():
    with client:
      local, daint = view.show_cluster(10), view.show_cluster(11)
      with view.area:
        await known[name](view, local, daint)
  done, _ = await asyncio.wait({asyncio.ensure_future(opened())}, timeout=0.5)
  for task in done:
    task.result()


async def main(port, folder):
  from slurp.links import tailscale
  which = shutil.which # (the machine's own Tailscale is not asked, as in tests/web/conftest.py)
  shutil.which = lambda name, *a, **k: None if name == "tailscale" else which(name, *a, **k)
  tailscale.MAC_APP = "/nonexistent/Tailscale"
  core = fake_core()
  server = await serve(core, port)
  known = dialogs(make_files(folder))
  async def pumped():
    core.pump()
  def pump(): # (the fake app goes on)
    while True:
      time.sleep(0.3)
      server.call(pumped(), 5)
  threading.Thread(target=pump, daemon=True).start()
  print("ok", flush=True)
  while line := (await asyncio.to_thread(sys.stdin.readline)).strip():
    try:
      await asyncio.to_thread(server.call, open_dialog(known, line), 20)
      print("ok", flush=True)
    except Exception as e:
      print(f"{type(e).__name__}: {e}".replace("\n", " "), flush=True)
  os._exit(0) # (the test let go of its stdin)


if __name__ == "__main__":
  asyncio.run(main(int(sys.argv[1]), sys.argv[2]))

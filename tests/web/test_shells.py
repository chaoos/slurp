"""A browser's own shells in the web UI (NiceGUI's simulated browser, real pseudo terminals): the tab's shell (Shell on
the cluster, asked where as in the TUI), each its own process, output and size; its end and Start again; ✕ ends it;
"log in first"; a running job's node shell (which node, its srun); a reload of the same browser tab gets them back
(their subtabs, their output, the one shown), another browser tab has its own; after their time without a page, and
with their web link, they end. The tab's "connection" here runs bash on this machine (its command_argv), as ssh would
on the cluster: the browser's side is the same. The real browser (xterm.js, the holder): tests/e2e/test_web_shells.py."""
import asyncio
import re
from datetime import datetime

import pytest

from nicekit import back, disconnect, document, emit

pytest.importorskip("nicegui")

from slurp.cluster.jobs import Job  # noqa: E402
from slurp.state import ClusterState  # noqa: E402

BASH = ["bash", "--norc", "--noprofile", "-i"]
SEE = 30 # (tries of should_see, 0.1 s apart: dialogs and states come from tasks of the page, and on a busy machine later)


class Connection:
  """A tab's connection as the shells use it: ready, who is logged in, the command line of a new channel (here: bash
  on this machine; what it was asked to run is kept)"""
  def __init__(self, ready=True):
    self.ready, self.identity, self.destination = ready, "me@daint", "daint"
    self.asked = []

  def command_argv(self, command, interactive=False):
    self.asked.append((list(command), interactive))
    return list(BASH) if not command else ["bash", "--norc", "--noprofile", "-c", "echo step: " + " ".join(command) + "; exec bash --norc --noprofile -i"]


@pytest.fixture
def daint(core, monkeypatch, tmp_path):
  """The tab the TUI shows (daint), logged in; its shells run bash here, in a home of their own"""
  monkeypatch.setenv("HOME", str(tmp_path))
  monkeypatch.setenv("PS1", "$ ")
  cluster = ClusterState("daint", "daint")
  cluster.connection = Connection()
  core.clusters[11] = cluster
  core.clusters[10] = ClusterState("Local")
  return cluster


@pytest.fixture
def written(monkeypatch):
  """What the page's terminals were sent: (the terminal's id, text), and their methods run (reset, …)"""
  from nicegui import ui
  sent = []
  monkeypatch.setattr(ui.xterm, "write", lambda self, data: sent.append((self.id, data)))
  monkeypatch.setattr(ui.xterm, "run_terminal_method", lambda self, name, *args, **kw: sent.append((self.id, (name, *args))))
  return sent


def simulate(core, scenario):
  """scenario(user, server) against the web UI's pages; the shells it left are ended (and killed) after it"""
  servers = []
  async def run():
    from nicegui.testing.user_simulation import user_simulation
    from slurp.web import pages
    from slurp.web.server import WebServer
    async with user_simulation() as user:
      server = WebServer(core)
      servers.append(server)
      pages.build(server)
      def fitted(m): # (xterm.js; a script with a name left in it is an error in the page, which then says nothing for 5 s)
        assert not re.search(r"\b(ID|SIZE)\b", m.string), m.string
        return [100, 30]
      user.javascript_rules[re.compile(r".*slurp: the size of a shell", re.S)] = fitted
      try:
        await scenario(user, server)
      finally:
        server.shells.end()
  try:
    asyncio.run(run())
  finally:
    for server in servers:
      server.shells.reap()


async def until(cond, t=5):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await asyncio.sleep(0.05)
  return cond()


def subtab_labels(user):
  from nicegui import ui
  for tabs in user.find(ui.tabs).elements:
    labels = [t.label for t in tabs.default_slot.children if t.label != "Overview"] # (the overview: always there, M5's stage 4)
    if "Jobs" in labels:
      return labels
  return []


def terms(user):
  """The shells' terminals on the page, in their order"""
  from nicegui import ui
  return sorted((e for e in user.client.elements.values() if isinstance(e, ui.xterm) and "shell" in e._markers), key=lambda e: e.id)


def text_of(sent, term):
  return "".join(d for i, d in sent if i == term.id and isinstance(d, str))


def shells_of(server):
  return [s for tab in server.shells.tabs.values() for s in tab.items]


async def open_shell(user, server, n):
  """Shell on the cluster, In slurp -> its terminal (the n-th of the page), once its shell runs"""
  click(user, "Shell on the cluster")
  await user.should_see("In slurp", retries=SEE)
  click(user, "In slurp")
  ok = await until(lambda: len(terms(user)) >= n and len(shells_of(server)) >= n and shells_of(server)[n - 1].pty is not None)
  assert ok, (len(terms(user)), shells_of(server))
  return terms(user)[n - 1]


def click(user, label):
  """A click on the button with that label"""
  from nicegui import ui
  user.find(kind=ui.button, content=label).click()


def test_the_tabs_shell(check, core, daint, written):
  async def scenario(user, server):
    await user.open("/")
    await user.should_see("Shell on the cluster", retries=SEE)
    click(user, "Shell on the cluster")
    await user.should_see("Shell on me@daint", retries=SEE)
    await user.should_see("In slurp", retries=SEE)
    await user.should_see("From your own terminal…", retries=SEE)
    check("Shell on the cluster asks where, as the TUI (In slurp, or From your own terminal…)", True)
    click(user, "Cancel")
    await asyncio.sleep(0.2)
    check("…Cancel: no shell", not shells_of(server) and subtab_labels(user) == ["Jobs"], subtab_labels(user))
    first = await open_shell(user, server, 1)
    check("In slurp: a subtab of this browser's beside the job list, shown", subtab_labels(user) == ["Jobs", "shell on me@daint"]
          and all(e.visible for e in first.ancestors()), subtab_labels(user))
    check("…the tab's login shell, over the tab's connection (a new channel: command_argv, interactive)",
          daint.connection.asked[:1] == [([], True)], daint.connection.asked)
    ok = await until(lambda: "$ " in text_of(written, first))
    check("…its output in the page's terminal, as text", ok, text_of(written, first)[-200:])
    emit(first, "data", "echo cols=$(tput cols) rows=$(tput lines)\r")
    ok = await until(lambda: "cols=100 rows=30" in text_of(written, first))
    check("the keys go to the shell; it started at its terminal's size in the page (100x30)", ok, text_of(written, first)[-300:])
    emit(first, "resize", {"cols": 90, "rows": 20})
    emit(first, "resize", {"cols": "x", "rows": 5})
    emit(first, "resize", {"cols": 10 ** 9, "rows": 7})
    emit(first, "resize", {"cols": 120, "rows": 33})
    emit(first, "data", "echo now=$(tput cols)x$(tput lines)\r")
    ok = await until(lambda: "now=120x33" in text_of(written, first))
    check("…and follows it: a size that is not a number is refused, one too large is bounded", ok and shells_of(server)[0].size == (120, 33),
          (text_of(written, first)[-200:], shells_of(server)[0].size))
    second = await open_shell(user, server, 2)
    check("a second one: its own subtab, numbered as the TUI's", subtab_labels(user) == ["Jobs", "shell on me@daint", "shell on me@daint (2)"],
          subtab_labels(user))
    emit(second, "data", "echo second-$((1+1))\r")
    ok = await until(lambda: "second-2" in text_of(written, second))
    check("…its own process and output", ok and "second-2" not in text_of(written, first)
          and shells_of(server)[0].pty.proc.pid != shells_of(server)[1].pty.proc.pid)
    emit(second, "data", "exit 255\r") # (as ssh when it lost the connection)
    ok = await until(lambda: shells_of(server)[1].done)
    await user.should_see("ended (exit code 255)", retries=SEE)
    check("ssh lost the connection (255): it ended, its subtab stays and says so (the exit code), its screen stays",
          ok and subtab_labels(user)[-1] == "shell on me@daint (2) (ended)" and "second-2" in text_of(written, second), subtab_labels(user))
    from nicegui import ui
    again = [b for b in user.find(kind=ui.button, content="Start again").elements if b.visible]
    check("…Start again is there (only for the ended one)", len(again) == 1)
    emit(again[0], "click", {})
    ok = await until(lambda: not shells_of(server)[1].done)
    emit(second, "data", "echo again-$((2+2))\r")
    ok = ok and await until(lambda: "again-4" in text_of(written, second))
    check("Start again: a new shell in its place, its terminal reset (the old one's state is gone)",
          ok and (second.id, ("reset",)) in written and subtab_labels(user)[-1] == "shell on me@daint (2)", subtab_labels(user))
    from nicegui import ui
    helps = sorted(user.find(kind=ui.button, content="Help").elements, key=lambda b: b.id)
    emit(helps[0], "click", {})
    await user.should_see("This terminal: a shell on the login node", retries=SEE)
    await user.should_see("Copy the screen", retries=SEE)
    check("Help: what it is (the TUI's words), copying, pasting, keys, closing for a browser",
          bool(user.find(content="Ctrl+W` closes the browser tab").elements))
    copy = list(user.find(kind=ui.button, content="Copy the screen").elements)[0]
    emit(copy, "click", {"result": "empty"})
    ok = await until(lambda: "the screen is empty" in user.notify.messages)
    emit(copy, "click", [{"result": "copied"}])
    ok = ok and await until(lambda: "copied the screen of the terminal" in user.notify.messages)
    check("Copy the screen (the browser copies it): an empty screen said, a copied one said, the help closes", ok, user.notify.messages)
    await until(lambda: not [d for d in user.client.elements.values() if isinstance(d, ui.dialog)]) # (the help gone)
    emit(helps[0], "click", {})
    await user.should_see("Copy the screen", retries=SEE)
    copy = max(user.find(kind=ui.button, content="Copy the screen").elements, key=lambda b: b.id)
    emit(copy, "click", {"result": "failed", "text": "$ echo the-screen"})
    def by_hand():
      return [e.text for e in user.client.elements.values() if isinstance(e, ui.label) and e.text == "$ echo the-screen"]
    ok = await until(lambda: by_hand() and not [d for d in user.client.elements.values()
                                                if isinstance(d, ui.dialog) and d.value and "This terminal" in str(d.default_slot.children)])
    await asyncio.sleep(0.3)
    check("…where the browser does not let the page copy: the screen's text to copy by hand, after the help is gone",
          ok and by_hand(), by_hand())
    proc = shells_of(server)[0].pty.proc
    closes = sorted((b for b in user.find(ui.button).elements if b.props.get("icon") == "close" and b.props.get("size") == "xs" and b.props.get("data-testid") not in ("tab-close", "close-jobs")), key=lambda b: b.id) # (the subtabs', not the header's tabs', not Jobs')
    emit(closes[0], "click.stop", {})
    ok = await until(lambda: proc.poll() is not None)
    check("✕ of its subtab: the shell ends (no question), its subtab goes", ok and subtab_labels(user) == ["Jobs", "shell on me@daint (2)"],
          subtab_labels(user))
    emit(second, "data", "exit\r")
    ok = await until(lambda: not shells_of(server))
    check("exit (or Ctrl-D): the shell ends, its subtab goes by itself", ok and subtab_labels(user) == ["Jobs"], subtab_labels(user))
    daint.connection.ready = False
    click(user, "Shell on the cluster")
    await user.should_see("In slurp", retries=SEE)
    click(user, "In slurp")
    ok = await until(lambda: "log in first" in user.notify.messages)
    check("the tab not logged in: log in first (as the TUI)", ok and len(shells_of(server)) == 0, user.notify.messages)
  simulate(core, scenario)


def test_a_flood_goes_as_fast_as_the_page_takes_it(check, core, daint, written, monkeypatch):
  import slurp.web.shells as web_shells
  monkeypatch.setattr(web_shells, "ANSWER_WAIT", 1.5)
  async def scenario(user, server):
    await user.open("/")
    term = await open_shell(user, server, 1)
    shell = shells_of(server)[0]
    emit(term, "data", "yes 0123456789 | head -c 3000000; echo; echo done-$((2*21))\r")
    held = await until(lambda: shell.pty.paused)
    await asyncio.sleep(0.5)
    sent = len(text_of(written, term))
    check("a flood: once much went to the page unanswered, the shell is not read (it waits)", held and shell.pty.paused
          and web_shells.UNANSWERED <= sent < web_shells.UNANSWERED + 3 * 65536, sent)
    user.javascript_rules[re.compile(r'.*runMethod\(\d+, "getRows"', re.S)] = lambda m: 30 # (the page answers from now on)
    ok = await until(lambda: "done-42" in text_of(written, term), 30)
    check("…the page says it took it: it goes on, all of it", ok and text_of(written, term).count("0123456789") >= 270000,
          text_of(written, term).count("0123456789"))
  simulate(core, scenario)


def a_job(state="RUNNING"):
  rec = {"JobID": "9001", "JobIDRaw": "9001", "JobName": "sim", "User": "me", "Account": "acct1", "Partition": "normal",
         "State": state, "NNodes": "3", "NodeList": "nid[001-003]", "NTasks": "3", "Elapsed": "00:30:00", "Timelimit": "01:00:00",
         "Start": "2026-11-16T10:00:00", "End": "Unknown", "Submit": "2026-11-16T09:59:00", "WorkDir": "/w",
         "SubmitLine": "sbatch job1.sh", "ExitCode": "0:0"}
  return Job(rec=rec, queued=state in ("RUNNING", "PENDING"), command="srun ./app", err=("file", 0))


def test_a_node_shell(check, core, daint, written, monkeypatch):
  from slurp.cluster import details
  nodes = []
  monkeypatch.setattr(details, "load_details", lambda job: {"files": [], "sstat": {}, "nodes": list(nodes), "progress": None})
  job = a_job()
  daint.jobs = {job.jid: job}
  daint.loaded, daint.updated = True, datetime(2026, 11, 16, 10, 30)
  async def scenario(user, server):
    from nicegui import ui
    await user.open("/")
    await user.should_see("1 queued", retries=SEE)
    table = [t for t in user.find(ui.table).elements if any(c["name"] == "jobid" for c in t.columns)][0]
    emit(table, "rowClick", [{}, {"key": "9001", "kind": "job"}, 0])
    await user.should_see("9001  sim", retries=SEE)
    panel = next(iter(server.shells.pages.values())).view.panels[11]
    await until(lambda: not panel.views["job 9001"][2].loading)
    panel.open_node_shell(job)
    ok = await until(lambda: "the nodes of the job are not known yet, try again in a moment" in user.notify.messages)
    check("no nodes known yet: said, as the TUI", ok, user.notify.messages)
    nodes[:] = ["nid001", "nid002", "nid003"]
    view = panel.views["job 9001"][2]
    view.load()
    await until(lambda: view.details["nodes"] == nodes)
    panel.open_node_shell(job)
    await user.should_see("Shell on a node of job 9001", retries=SEE)
    await user.should_see("The node (3 of the job):", retries=SEE)
    radio = list(user.find(marker="shell-node").elements)[0]
    check("the job's nodes to choose from, the first chosen", radio.options == nodes and radio.value == "nid001", (radio.options, radio.value))
    radio.value = "nid003"
    click(user, "In slurp")
    ok = await until(lambda: shells_of(server) and shells_of(server)[0].pty is not None)
    shell = shells_of(server)[0] if ok else None
    check("In slurp: a shell on that node, as an extra step of the job (srun --overlap --pty, as the TUI)",
          ok and shell.args == ["srun", "--jobid=9001", "--overlap", "--pty", "--nodes=1", "--ntasks=1", "-w", "nid003",
                                "--job-name=slurp", "bash", "-l"] and shell.title == "shell on nid003 · job 9001" and shell.kind == "node",
          shell and (shell.args, shell.title))
    check("…over the tab's connection (the job view's tab, never the TUI's)", daint.connection.asked[-1] == (shell.args, True), daint.connection.asked)
    check("…in a subtab beside the job's", subtab_labels(user) == ["Jobs", "job 9001", "shell on nid003 · job 9001"], subtab_labels(user))
    job.rec["State"] = "COMPLETED"
    panel.open_node_shell(view) # (the job view itself: as its Shell… may give it)
    ok = await until(lambda: "the job is not running" in user.notify.messages)
    check("a job that is not running: said, as the TUI", ok and len(shells_of(server)) == 1, user.notify.messages)
  simulate(core, scenario)


def test_a_reload_gets_them_back(check, core, daint, written, monkeypatch):
  from slurp.web import away
  monkeypatch.setenv("SLURP_WEB_SHELL_SECONDS", "1")
  monkeypatch.setattr(away, "RECONNECT", 0.5) # (the least they are kept)
  async def scenario(user, server):
    import httpx2
    from nicegui import core as ngcore
    from nicegui.testing import User
    first_page = await user.open("/")
    term = await open_shell(user, server, 1)
    emit(term, "data", "echo before-$((40+2))\r")
    await until(lambda: "before-42" in text_of(written, term))
    shell = shells_of(server)[0]
    disconnect(first_page) # (the reload: the old page's socket closes, a new page of the same browser tab comes)
    emit(term, "data", "echo lost\r") # (nothing comes from a page that went)
    shell.pty.write(b"echo meanwhile-$((6*7))\r")
    await until(lambda: b"meanwhile-42" in shell.output.data)
    check("its page gone: nothing more is sent to it, the shell runs on", "meanwhile-42" not in text_of(written, term) and not shell.done)
    await user.open("/")
    ok = await until(lambda: len(terms(user)) == 1 and terms(user)[0] is not term)
    new = terms(user)[0] if ok else None
    check("a reload of the same browser tab gets it back: its subtab, shown again", ok and subtab_labels(user) == ["Jobs", "shell on me@daint"]
          and new.parent_slot.parent.visible, subtab_labels(user))
    replayed = text_of(written, new) if new else ""
    check("…with its output, from before and meanwhile (from the shell's latest output)", "before-42" in replayed and "meanwhile-42" in replayed,
          replayed[-300:])
    emit(new, "data", "echo after-$((50+5))\r")
    ok = await until(lambda: "after-55" in text_of(written, new))
    check("…and live again: the keys go to it, its output comes", ok and shell.pty.running)
    first_page.delete() # (NiceGUI deletes the old page later: it has nothing any more)
    await asyncio.sleep(1.3)
    check("the old page deleted: the shell is still the new page's", not shell.done and shell.view is not None)
    other = User(httpx2.AsyncClient(transport=httpx2.ASGITransport(ngcore.app), base_url="http://test"))
    try:
      await other.open("/")
      await asyncio.sleep(0.3)
      check("another browser tab: its own shells, not these", not terms(other) and len(server.shells.tabs) == 2, len(server.shells.tabs))
    finally:
      await other.http_client.aclose()
    page = user.client
    disconnect(page)
    page.delete()
    ok = await until(lambda: shell.done, 6)
    check("no page of its browser tab for its time (here 1 s): it ends", ok and shell.pty.proc.poll() is not None)
  simulate(core, scenario)


def test_their_time_runs_from_the_lost_connection(check, core, daint, written, monkeypatch):
  """Not from when NiceGUI gives the page up, minutes later; at least as long as a short drop (15 s), also with 0"""
  from slurp.config import update_config
  async def scenario(user, server):
    page = await user.open("/")
    await open_shell(user, server, 1)
    shell, loop = shells_of(server)[0], asyncio.get_running_loop()
    tab = shell.owner
    check("its page is there: no time runs", tab.timer is None)
    for minutes, seconds in ((0, 15), (1, 60), (30, 1800)):
      update_config(web_shell_minutes=minutes)
      was = disconnect(page)
      left = tab.timer.when() - loop.time()
      check(f"{minutes} minutes: they end {seconds} s after the connection went", abs(left - seconds) < 1, left)
      await back(page, was, f"back-{minutes}")
      check("…the page is back: no time runs, the same shell goes on", tab.timer is None and shell.pty.running and shell.view is not None and shell.view.live)
    update_config(web_shell_minutes=1)
    disconnect(page)
    ends = tab.timer.when()
    await asyncio.sleep(0.2)
    page.delete()
    check("NiceGUI gives the page up: the time goes on from where it was", tab.page is None and tab.timer.when() == ends and not shell.done)
  simulate(core, scenario)


def test_their_time_is_up_while_the_page_is_kept(check, core, daint, written, monkeypatch):
  """Their subtabs stay and say so; Start again on the page that came back is a shell like any other: its web link's end
  ends it (its record is still the one the registry knows)"""
  from nicegui import ui
  from slurp.web import away
  monkeypatch.setenv("SLURP_WEB_SHELL_SECONDS", "0")
  monkeypatch.setattr(away, "RECONNECT", 0.4)
  async def scenario(user, server):
    page = await user.open("/")
    term = await open_shell(user, server, 1)
    shell = shells_of(server)[0]
    server.pages[page.id] = "L7" # (it came through web link L7)
    for key, tab in list(server.shells.tabs.items()):
      del server.shells.tabs[key]
      tab.key = ("L7",) + key[1:]
      server.shells.tabs[tab.key] = tab
    first = shell.pty
    was = disconnect(page)
    await asyncio.sleep(0.2)
    await back(page, was)
    await asyncio.sleep(0.4)
    check("a drop shorter than that: the shell goes on", first.running and shells_of(server) == [shell])
    was = disconnect(page)
    ok = await until(lambda: first.done)
    check("away for longer: it ends, its process too", ok and first.proc.poll() is not None)
    await back(page, was, "back-2")
    check("the page is back: its subtab is there, and says it", subtab_labels(user) == ["Jobs", "shell on me@daint (ended)"]
          and not term.is_deleted and shell.view.status.text.startswith("shell on me@daint · ended (exit code"), (subtab_labels(user), shell.view.status.text))
    again = next(b for b in user.find(ui.button).elements if b.text == "Start again" and b.visible)
    emit(again, "click", {})
    ok = await until(lambda: shell.pty is not first and shell.pty.running)
    emit(term, "data", "echo anew-$((40+2))\r")
    ok = ok and await until(lambda: "anew-42" in text_of(written, term))
    check("Start again: a new one, live", ok and subtab_labels(user) == ["Jobs", "shell on me@daint"], subtab_labels(user))
    other = await open_shell(user, server, 2)
    second = shells_of(server)[1]
    check("…and one more", other is not term and second.pty.running)
    was = disconnect(page)
    await asyncio.sleep(0.1)
    await back(page, was, "back-3")
    await server._end_pages("L7", None, delete=True)
    ok = await until(lambda: shell.done and second.done)
    check("the web link ends: the shells opened on the page that came back end at once", ok and shell.pty.proc.poll() is not None
          and second.pty.proc.poll() is not None and not shells_of(server) and not server.shells.tabs, server.shells.tabs)
  simulate(core, scenario)


def test_the_link_ends_while_the_page_is_away(check, core, daint, written):
  async def scenario(user, server):
    page = await user.open("/")
    await open_shell(user, server, 1)
    shell = shells_of(server)[0]
    server.pages[page.id] = "L7"
    for tab in list(server.shells.tabs.values()):
      tab.key = ("L7",) + tab.key[1:]
      server.shells.tabs[tab.key] = tab
    disconnect(page)
    await server._end_pages("L7", None, delete=True)
    ok = await until(lambda: shell.done)
    check("a page that is away: gone with its web link, its shells end at once (not after their time)", ok and page.is_deleted
          and shell.pty.proc.poll() is not None and not shells_of(server))
  simulate(core, scenario)


def test_a_reload_after_their_time(check, core, daint, written, monkeypatch):
  """The page before is still kept, its shells ended: the new page of the browser tab gets them as they are"""
  from slurp.web import away
  monkeypatch.setenv("SLURP_WEB_SHELL_SECONDS", "0")
  monkeypatch.setattr(away, "RECONNECT", 0.2)
  async def scenario(user, server):
    first_page = await user.open("/")
    await open_shell(user, server, 1)
    shell = shells_of(server)[0]
    disconnect(first_page)
    await until(lambda: shell.done)
    await user.open("/")
    ok = await until(lambda: subtab_labels(user) == ["Jobs", "shell on me@daint (ended)"])
    check("its subtab, ended", ok, subtab_labels(user))
    first_page.delete()
    check("…the page before given up: still there", shells_of(server) == [shell] and shell.owner.page.client is user.client)
    disconnect(user.client)
    user.client.delete()
    check("no page has them any more, and they ended: gone", await until(lambda: not server.shells.tabs), server.shells.tabs)
  simulate(core, scenario)


def test_a_dead_connection_is_noticed_after_the_new_one(check, core, daint, written):
  """A connection that died without a word (a network that changed, a phone that slept) is found dead by its missing
  pings, up to 18 s later: the page may have a new one by then"""
  async def scenario(user, server):
    page = await user.open("/")
    term = await open_shell(user, server, 1)
    old, was = list(page._socket_to_document_id), document(page)
    await back(page, was)
    for sid in old:
      page.handle_disconnect(sid)
    emit(term, "data", "echo still-$((40+2))\r")
    ok = await until(lambda: "still-42" in text_of(written, term))
    check("the old connection ends after the new one is there: the page still gets what its shell writes", ok, text_of(written, term)[-200:])
  simulate(core, scenario)


def test_two_pages_of_one_browser_tab(check, core, daint, written, monkeypatch):
  import slurp.web.shells as web_shells
  monkeypatch.setattr(web_shells, "CLAIM_WAIT", 1.0)
  async def scenario(user, server):
    first_page = await user.open("/")
    await open_shell(user, server, 1)
    shell = shells_of(server)[0]
    await user.open("/") # (a reload over a relay: the new page's socket is up before the old one's closed)
    await asyncio.sleep(0.3)
    check("a new page of the browser tab waits while the page before is there", shell.view.page.client is first_page and not terms(user))
    disconnect(first_page)
    ok = await until(lambda: len(terms(user)) == 1)
    check("…and gets its shells once that one's socket closed", ok and shell.view is not None and shell.view.page.client is user.client)
    second_page = user.client
    await user.open("/") # (a second page of the same browser tab, while the first is there: not a reload)
    await asyncio.sleep(1.5)
    check("a page of the same browser tab while another is there: it does not take that one's shells",
          shell.view.page.client is second_page and not terms(user))
    third = await open_shell(user, server, 1)
    check("…it gets shells of its own", third is not None and len(shells_of(server)) == 2 and shells_of(server)[1].view.page.client is user.client)
  simulate(core, scenario)


def test_the_links_shells_end(check, core, daint, written):
  async def scenario(user, server):
    await user.open("/")
    await open_shell(user, server, 1)
    shell = shells_of(server)[0]
    server.pages[user.client.id] = "L7" # (the page came through web link L7)
    await server._end_pages("L8", None, delete=True)
    check("another link ends: they stay", not shell.done and shell.pty.running)
    for tab in list(server.shells.tabs.values()):
      tab.key = ("L7",) + tab.key[1:]
      server.shells.tabs[tab.key] = tab
    await server._end_pages("L7", None, delete=True)
    ok = await until(lambda: shell.done)
    check("their web link ends: the page goes, and its shells end at once (not after their time)", ok and shell.pty.proc.poll() is not None)
  simulate(core, scenario)


def test_they_end_with_their_tab(check, core, daint, written, monkeypatch):
  import slurp.web.shells as web_shells
  monkeypatch.setattr(web_shells, "TAB_CHECK", 0.1)
  async def scenario(user, server):
    await user.open("/")
    await open_shell(user, server, 1)
    shell = shells_of(server)[0]
    del core.clusters[11] # (the tab closed, in the TUI)
    ok = await until(lambda: shell.done)
    check("the tab closed: its shells end", ok and not shells_of(server))
  simulate(core, scenario)


def test_replay():
  from slurp.web import shells as web
  r = web.Replay()
  r.add(b"\x1b[?1049h\x1b[?1h\x1b[?2004hfull screen\r\n")
  assert r.drawn().startswith(b"\x1b[?1049h") and r.since(0) == bytes(r.data)
  limit = web.REPLAY
  r.add(b"x" * 100 + b"\r\n" + b"y" * (limit - 50) + b"\r\nlast line\r\n")
  assert r.start > 0 and len(r.data) <= limit and r.data.startswith(b"y") or r.data.startswith(b"last")
  assert r.since(0) is None and r.since(r.end) == b""
  drawn = r.drawn()
  assert drawn.startswith(b"\x1b[?1049h\x1b[?1h\x1b[?2004h"), drawn[:40] # (the modes set before the cut: first)
  r.add(b"\x1b[?1049l\x1b[?25l")
  assert web.modes_text(r.modes) == "\x1b[?1049h\x1b[?1h\x1b[?2004h" # (later changes are in the output itself)
  m = {}
  web.track_modes(m, b"\x1b[?1000;1006h\x1b[?25l\x1b[?7h")
  assert web.modes_text(m) == "\x1b[?25l\x1b[?1000h\x1b[?1006h"
  web.track_modes(m, b"\x1bc")
  assert m == {}


def test_from_your_own_terminal(check, core, daint, written, monkeypatch):
  """From your own terminal… of the where-a-shell-opens dialog: the setup of a link (web/linksetup.py: its own tests
  are test_link_setup.py) for the tab's shell and for a job's node shell, with the tab of the panel; no shell in slurp"""
  from slurp.cluster import details
  from slurp.web import linksetup
  nodes = ["nid001", "nid002", "nid003"]
  monkeypatch.setattr(details, "load_details", lambda job: {"files": [], "sstat": {}, "nodes": list(nodes), "progress": None})
  job = a_job()
  daint.jobs = {job.jid: job}
  daint.loaded, daint.updated = True, datetime(2026, 11, 16, 10, 30)
  setups = []
  async def open_setup(view, kind, uid=None, job=None, node=None):
    setups.append((view, kind, uid, job, node))
    return "abcd1234"
  monkeypatch.setattr(linksetup, "open_setup", open_setup)
  async def scenario(user, server):
    from nicegui import ui
    await user.open("/")
    await user.should_see("Shell on the cluster", retries=SEE)
    panel = next(iter(server.shells.pages.values())).view.panels[11]
    task = panel.open_shell()
    await user.should_see("From your own terminal…", retries=SEE)
    await user.should_see("From your own terminal: slurp makes a one-time link", retries=SEE)
    own = list(user.find(kind=ui.button, content="From your own terminal…").elements)[0]
    check("Shell on the cluster: From your own terminal… can be clicked (links can be made here)", own.enabled)
    click(user, "From your own terminal…")
    check("…it opens the setup of a link to the tab's shell (the panel's tab), and no shell in slurp",
          await task is None and setups == [(panel.view, "shell", 11, None, None)] and not shells_of(server) and subtab_labels(user) == ["Jobs"], setups)
    table = [t for t in user.find(ui.table).elements if any(c["name"] == "jobid" for c in t.columns)][0]
    emit(table, "rowClick", [{}, {"key": "9001", "kind": "job"}, 0])
    await user.should_see("9001  sim", retries=SEE)
    view = panel.views["job 9001"][2]
    await until(lambda: not view.loading and view.details.get("nodes") == nodes)
    task = panel.open_node_shell(job)
    await user.should_see("The node (3 of the job):", retries=SEE)
    list(user.find(marker="shell-node").elements)[0].value = "nid002"
    click(user, "From your own terminal…")
    check("Shell… of a running job: the node chosen, From your own terminal…: the setup of a link to a shell on that node of the job",
          await task is None and setups[1:] == [(panel.view, "shell", 11, "9001", "nid002")] and not shells_of(server), setups[1:])
    core.link_data = {**core.link_data, "can_link": "needs the Python package asyncssh (pip install asyncssh)"}
    task = panel.open_node_shell(job)
    await user.should_see("(Own terminal: needs the Python package asyncssh (pip install asyncssh))", retries=SEE)
    own = [b for b in user.find(kind=ui.button, content="From your own terminal…").elements if b.client is user.client][-1]
    check("no link can be made on the machine slurp runs on: From your own terminal… cannot be clicked, In slurp can", not own.enabled)
    click(user, "In slurp")
    ok = await until(lambda: shells_of(server) and shells_of(server)[0].pty is not None)
    check("…In slurp: the shell on the node, as before", ok and await task is shells_of(server)[0] and shells_of(server)[0].kind == "node" and len(setups) == 2, setups)
  simulate(core, scenario)

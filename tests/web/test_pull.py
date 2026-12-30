"""What slurp does when a view is pulled down on a phone (web/pull.py), in NiceGUI's simulated browser: its Reload's work, once,
and the page is told when it is over; a load that runs is waited for. What differs from the button: the job list never
aborts, a file stays at its top, a command that may do something is asked about. (The finger and the arrow:
tests/e2e/test_web_pull.py.)"""
import asyncio
from datetime import datetime

import pytest

from nicekit import emit

pytest.importorskip("nicegui")

from test_pager import a_log, local_tab, opened, small, until, view  # noqa: E402, F401 (small: a fixture)
from test_pages import simulate  # noqa: E402


@pytest.fixture
def told(monkeypatch):
  """The numbers of the pulls the page was told are over"""
  import re
  from nicegui import Client
  numbers, run = [], Client.run_javascript
  def run_javascript(self, code, **how):
    numbers.extend(int(n) for n in re.findall(r"slurpPulled\?\.\((\d+)\)", code))
    return run(self, code, **how)
  monkeypatch.setattr(Client, "run_javascript", run_javascript)
  return numbers


def pull(control, number):
  """control: a button that a pull works as, or what there is without one"""
  emit(hears(control), "pull", {"detail": number})

def hears(control):
  """What a pull turns to: beside its button"""
  from slurp.web import pull as p
  beside = control.parent_slot.children
  return control if p.CLASS in control.classes else next(e for e in beside[beside.index(control):] if p.CLASS in e.classes)


def test_a_pull(check, core, told, caplog):
  async def scenario(user, server):
    from nicegui import ui
    from slurp.web import pull as p
    await user.open("/")
    ran, going, more = [], asyncio.Event(), []
    async def work():
      ran.append(1)
      await going.wait()
    with user.client, ui.row() as around:
      button = p.reloads(ui.button("Reload"), work, lambda: bool(more))
      quick = p.reloads(ui.button("Reload"), lambda: ran.append("quick"))
      broken = p.reloads(ui.button("Reload"), lambda: 1 / 0)
      nothing = p.without_button(lambda: None)
    check("the button is marked, beside it is what a pull turns to: an element that is never shown, as without a button", p.BUTTON in button.classes
          and hears(button) is not button and hears(nothing) is nothing and hears(button).style["display"] == nothing.style["display"] == "none")
    pull(quick, 1)
    check("its work, done at once: the page is told", await until(lambda: told == [1]) and ran == ["quick"], (told, ran))
    pull(button, 2)
    pull(button, 3)
    await asyncio.sleep(0.5)
    check("work that takes a while: asked once, also by two; the page is not told yet", ran == ["quick", 1] and told == [1], (ran, told))
    more.append("what it started still loads")
    going.set()
    await asyncio.sleep(0.5)
    check("…nor while what it started loads", told == [1], told)
    more.clear()
    check("…then of both", await until(lambda: sorted(told) == [1, 2, 3]), told)
    more.append("a load of another's")
    pull(button, 4)
    await asyncio.sleep(0.4)
    check("while another's load runs: not asked again, the page waits for that one", ran == ["quick", 1] and 4 not in told, (ran, told))
    more.clear()
    check("…and is told of its end", await until(lambda: 4 in told), told)
    pull(broken, 5)
    check("work that fails: the arrow does not turn for good", await until(lambda: 5 in told), told)
    more.append("for ever")
    pull(button, 6)
    await asyncio.sleep(0.3)
    around.delete()
    check("its view is closed meanwhile: over", await until(lambda: 6 in told), told)
  simulate(core, scenario)
  caplog.clear() # (what failed is in the log, as for any handler)


def test_the_job_list(check, core, told):
  from slurp.state import ClusterState
  cluster = ClusterState("Local")
  cluster.loaded, cluster.updated = True, datetime.now()
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = cluster
  async def scenario(user, server):
    from nicekit import of_page
    from slurp.web.view import TabPanel
    await user.open("/")
    await user.should_see("Jobs")
    jobs = of_page(TabPanel).jobs
    asked = lambda: [c for c in core.calls if c[0] in ("reload", "abort")]
    pull(jobs.reload_button, 1)
    check("pulled down: loaded again", await until(lambda: told == [1]) and asked() == [("reload", 10)], (told, asked()))
    cluster.loader, cluster.load_started = object(), 0.0
    pull(jobs.reload_button, 2)
    await asyncio.sleep(0.5)
    check("while it loads: that load is neither aborted nor asked for again", asked() == [("reload", 10)] and told == [1], (asked(), told))
    cluster.listed = True
    check("…over once the new list is there (the jobs' files are read after that)", await until(lambda: told == [1, 2]), told)
    pull(jobs.reload_button, 3)
    await asyncio.sleep(0.5)
    check("while these are read, as the bar says: waited for too, not asked for again", asked() == [("reload", 10)] and told == [1, 2], (asked(), told))
    jobs.refresh_status()
    aborts = "slurp-aborts" in jobs.reload_button.classes
    cluster.loader = None
    check("…over with them", await until(lambda: told == [1, 2, 3]), told)
    jobs.refresh_status()
    check("its button is marked while it is Abort: a phone shows it then", aborts and "slurp-aborts" not in jobs.reload_button.classes)
  simulate(core, scenario)


def test_a_file_stays_at_its_top(check, core, told, small, tmp_path): # noqa: F811
  log, short = a_log(tmp_path / "big.log"), tmp_path / "short.txt"
  short.write_text("one\n")
  local_tab(core)
  async def scenario(user, server):
    panel, p = await opened(user, log, at_end=True)
    await until(lambda: p.lines and "3000" in p.lines[-2])
    reload = next(b for b in p.box.descendants() if getattr(b, "text", "") == "Reload")
    p.jump("top")
    await until(lambda: p.start_pos == 0 and p.lines[0].startswith("line 000001"))
    view(p, 0, 30)
    n = len(p.lines)
    with open(log, "a") as f:
      f.write("written meanwhile\n")
    pull(reload, 1)
    check("a log that one went back to the top of: read again, and it stays there (Reload goes where it opens: to its end)",
          await until(lambda: told == [1]) and p.start_pos == 0 and p.lines[0].startswith("line 000001") and len(p.lines) == n, (told, p.start_pos, p.lines[0][:20]))
    p.reload()
    check("…Reload goes to its end", await until(lambda: "written meanwhile" in p.lines), p.lines[-2:])
    panel, p = await opened(user, str(short))
    await until(lambda: p.lines == ["one", ""])
    view(p, 0, 1)
    short.write_text("one\ntwo\n")
    pull(next(b for b in p.box.descendants() if getattr(b, "text", "") == "Reload"), 2)
    check("a file that is all in sight: read again", await until(lambda: p.lines == ["one", "two", ""]) and await until(lambda: told == [1, 2]), (p.lines, told))
  simulate(core, scenario)


def test_a_command_on_the_nodes(check, core, told, monkeypatch):
  from slurp.cluster import details
  from test_diagnostics import a_job, a_tab, forget, labels, open_job, press, stand_in_details
  forget("9001")
  stand_in_details(monkeypatch)
  runs = []
  monkeypatch.setattr(details, "run_on_nodes", lambda job, cmd, node=None: runs.append(cmd) or f"$ {cmd}\n{len(runs)}\n")
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = a_tab(a_job("9001"))
  async def scenario(user, server):
    from nicegui import ui
    from transferkit import view_of
    await open_job(user, "9001")
    await user.should_see("Run on the nodes of the job")
    field = next(i for i in user.find(ui.input).elements if i.props.get("placeholder") == "command, e.g. nvidia-smi")
    panel = view_of(user).panels[10]
    async def shown(cmd):
      key = f"text 9001 nodes None {cmd}"
      await until(lambda: key in panel.views and panel.views[key][2] is not None)
      box = panel.views[key][2].box
      return next(b for b in box.descendants() if getattr(b, "text", "") == "Run again")
    press(user, "free")
    again = await shown("free -h")
    pull(again, 1)
    check("one of slurp's own, which only show something: run again at once", await until(lambda: told == [1]) and runs == ["free -h"] * 2, (told, runs))
    panel.show_subtab("job 9001")
    field.set_value("rm -r results/old")
    press(user, "Run")
    again = await shown("rm -r results/old")
    await until(lambda: len(runs) == 3)
    pull(again, 2)
    await user.should_see("Run it again?")
    check("one that was typed: asked first, with the command", any("rm -r results/old @ all nodes" in t for t in labels(user)) and len(runs) == 3, labels(user))
    press(user, "No")
    check("…No: not run", await until(lambda: told == [1, 2]) and len(runs) == 3, (told, runs))
    pull(again, 3)
    await user.should_see("Run it again?")
    dialog = [d for d in user.find(ui.dialog).elements if d.value][-1]
    emit(next(b for b in dialog.descendants() if getattr(b, "text", "") == "Run again"), "click", {})
    check("…Run again: run", await until(lambda: 3 in told) and runs[3:] == ["rm -r results/old"], (told, runs))
    check("…and said, as at its first run (the arrow is gone by then)", user.notify.messages.count("running 'rm -r results/old' on all nodes ...") == 2, user.notify.messages)
  simulate(core, scenario)


def test_a_folder_that_is_being_listed(check, core, told, monkeypatch):
  """A folder tapped in a picker, then a pull as nothing came: the one before was listed again, and shown"""
  import test_pathpick as T
  T.with_tabs(core)
  listed, go = [], asyncio.Event()
  async def wizard_list(eid, path, abort=None):
    listed.append(path)
    await go.wait()
    return (None, None, "no such folder") if path == "/deep/deep" else (path, [{"name": "deep", "dir": True, "size": 0, "mtime": 0.0}], "")
  monkeypatch.setattr(core, "wizard_list", wizard_list, raising=False)
  bucket = {"id": "b1", "name": "bucket", "kind": "s3", "is_tab": False, "uid": None, "state": "connected", "words": "", "connected": True}
  async def scenario(user, server):
    core.server = server
    await user.open("/")
    await T.to_transfers(user, core)
    picker = await T.opened(user, core, bucket, "/", False, [])
    reload = next(b for b in picker.dialog.descendants() if getattr(b, "text", "") == "Reload")
    await until(lambda: listed)
    pull(reload, 1)
    await asyncio.sleep(0.4)
    check("while its first folder comes: waited for", listed == ["/"] and told == [], (listed, told))
    go.set()
    check("…over with it", await until(lambda: told == [1]) and T.keys(picker) == ["deep"], (told, T.keys(picker)))
    go.clear()
    T.click_row(picker, "deep")
    pull(reload, 2)
    await asyncio.sleep(0.4)
    go.set()
    check("a folder tapped: shown, listed once", await until(lambda: told == [1, 2]) and picker.path == "/deep" and listed == ["/", "/deep"], (told, picker.path, listed))
    T.click_row(picker, "deep")
    await until(lambda: picker.status.text == "no such folder")
    pull(reload, 3)
    check("one that cannot be listed: the next pull lists what is shown", await until(lambda: told == [1, 2, 3]) and listed[-2:] == ["/deep/deep", "/deep"], (told, listed))
  simulate(core, scenario)


def test_the_guides_while_they_ask_the_cluster(check, core, told, monkeypatch):
  """Opened at a heading and pulled before they are there: they were shown at their top then, and the cluster was asked twice (as by the
  rule catalogue)"""
  import test_guides_page as T
  from slurp.web import catalogue, guides
  T.with_categories(core)
  core.facts[11] = T.facts()
  event = T.held_facts(core, monkeypatch)
  went = []
  monkeypatch.setattr(guides.GuidesView, "to_heading", lambda self, i: went.append(self.headings[i][1]))
  async def scenario(user, server):
    view = await T.opened(user, server, core)
    with view.area:
      panel = view.show_cluster(11)
      guides.open_guides(panel, "numa-placement")
      catalogue.open_catalogue(panel)
    pull(next(e for e in T.view_of(panel, "guides").box.descendants() if "slurp-pulls" in e.classes), 1)
    pull(next(e for e in T.view_of(panel, "rules").box.descendants() if "slurp-pulls" in e.classes), 2)
    await asyncio.sleep(0.4)
    check("not over before they are there", told == [], told)
    event.set()
    check("…each asked once, the guides at their heading", await until(lambda: sorted(told) == [1, 2]) and len(T.asks(core)) == 2 and went == ["NUMA placement"], (told, T.asks(core), went))
    pull(next(e for e in T.view_of(panel, "guides").box.descendants() if "slurp-pulls" in e.classes), 3)
    check("…a pull after that asks again", await until(lambda: 3 in told) and len(T.asks(core)) == 3, (told, T.asks(core)))
  simulate(core, scenario)


def test_old_files_in_scratch(check, core, told):
  """The view has no Reload: the arrow came and went, and nothing was searched (the terminal's r searches again)"""
  import test_scratch_page as T
  T.with_categories(core)
  core.scratch_snap[11] = T.snap(res=T.result())
  async def search(uid, directory, by): # (as slurp's: the pages hear that it runs before this is answered)
    core.calls.append(("scratch_search", uid, directory, by))
    T.push(core, uid, state="searching", running=True, res=core.scratch_snap[uid]["result"], seq=2)
    await asyncio.sleep(0.05)
    return True
  core.scratch_search = search
  async def scenario(user, server):
    window, _view = await T.open_scratch(user, server, core)
    asked = lambda: [c for c in core.calls if c[0] in ("scratch_search", "scratch_abort")]
    down = next(e for e in window.box.descendants() if "slurp-pulls" in e.classes)
    pull(down, 1)
    await until(lambda: asked() and window.search.text == "Abort")
    pull(down, 2)
    await asyncio.sleep(0.5)
    check("pulled down: searched again, once, where it was; a pull while it runs does not abort it", asked() == [("scratch_search", 11, T.DIR, "atime")], asked())
    check("…the arrow turns until the search is over", told == [], told)
    T.push(core, 11, res=T.result(), seq=3)
    check("…over with it", await until(lambda: sorted(told) == [1, 2]) and window.search.text == "Search", (told, window.search.text))
    T.push(core, 11, res=T.result(), seq=4, touching=True)
    await until(lambda: window.busy())
    pull(down, 3)
    await asyncio.sleep(0.5)
    check("while files are touched: no search beside it (the one that follows the touch was refused then, and the list was the old one)", len(asked()) == 1 and 3 not in told, (told, asked()))
    T.push(core, 11, res=T.result(), seq=5)
    check("…over with that", await until(lambda: 3 in told), told)
    window.directory.value = ""
    pull(down, 4)
    check("without a directory: nothing to search", await until(lambda: 4 in told) and len(asked()) == 1, (told, asked()))
  simulate(core, scenario)


def test_a_job_without_a_connection(check, core, told, monkeypatch):
  """A job of the list kept from last time, its tab not connected yet: a pull ended as if it had been loaded, as Reload said nothing"""
  from test_diagnostics import a_job, a_tab, forget, open_job, stand_in_details
  forget("9001")
  stand_in_details(monkeypatch)
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = cluster = a_tab(a_job("9001"))
  cluster.destination, cluster.connection = "daint", None
  async def scenario(user, server):
    from slurp.web.jobview import JobView
    from nicekit import of_page
    await open_job(user, "9001")
    pull(of_page(JobView).reload_button, 1)
    check("said", await until(lambda: told == [1]) and "not connected to daint" in user.notify.messages, (told, user.notify.messages))
  simulate(core, scenario)

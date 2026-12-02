"""New job script in the web UI (NiceGUI's simulated browser; web/newscript.py): from the ☰ menu and from New job
script… above the job list, for the tab the page shows: the cluster's facts asked with that tab's connection (never the
terminal's tab), the fields the terminal has, a kind and a partition fill in the numbers with the partition's note, the
file follows the job's name, the preview follows every field; Create writes with the tab's connection, refusals said
in the dialog (it stays with what was typed), once for a double click; the script opens in this browser's script view;
a local tab's says it writes on the machine slurp runs on; a tab not logged in: "log in first", as the terminal; a tab
closed under the dialog ends it cleanly. (The facts, Create and the opening are stand-ins here: the lab in
tests/e2e/test_web_newjob.py.)"""
import logging
import os
import threading
from types import SimpleNamespace

import pytest

from categorykit import choose
from endpointkit import button, by_testid, click, dialogs, top, type_in
from tabskit import notes, opened, until, with_tabs
from test_tabsbar import errors

pytest.importorskip("nicegui")

from slurp import newscript as NS  # noqa: E402
from slurp.checks.engine import Facts, Partition  # noqa: E402
from slurp.cluster import remote  # noqa: E402


def facts():
  return Facts(partitions={"normal": Partition("normal", default=True, max_minutes=1440, cpus=256, mem_mb=512000, sockets=2, cores=64, threads=2),
                           "gpu": Partition("gpu", max_minutes=720, cpus=288, mem_mb=860000, gpus=4, sockets=4, cores=72, threads=1)},
               accounts=["acct1", "proj2"], site={"numa_domains": 8})


@pytest.fixture
def cluster_side(monkeypatch):
  """The facts, Create and the opening of a path, stood in for: each records the connection it ran with (the tab's:
  remote.conn() in its worker) and whether on a worker; Create refuses what knobs["refuse"] says, waits for
  knobs["hold"] when it is set (an Event) and then, as a command over SSH, stops if its worker was aborted (else it
  records its path in "done")"""
  seen = {"facts": [], "create": [], "opened": [], "done": [], "refuse": None, "hold": None, "main": threading.get_ident()}
  def load_facts():
    seen["facts"].append((remote.conn(), threading.get_ident() != seen["main"]))
    return facts()
  def create(path, text):
    seen["create"].append((path, text, remote.conn(), threading.get_ident() != seen["main"]))
    if seen["hold"] is not None:
      seen["hold"].wait(5)
      remote.check_cancelled() # (RemoteSSH.request's, while it waits)
    if seen["refuse"]:
      raise OSError(seen["refuse"])
    seen["done"].append(path)
  monkeypatch.setattr(NS, "load_facts", load_facts)
  monkeypatch.setattr(NS, "create", create)
  from slurp.web import files
  monkeypatch.setattr(files, "open_path", lambda panel, path, **how: seen["opened"].append((panel.view.client.id, panel.uid, path)))
  return seen


def tabs(core):
  """The fake core's three tabs (with_tabs), daint's connection with its destination (what its workers are titled with)"""
  local, daint, jureca = with_tabs(core)
  daint.connection.destination = "daint"
  return local, daint, jureca


def form_of(user):
  """The open dialog's form (NewScriptForm)"""
  import gc
  from slurp.web.newscript import NewScriptForm
  dialog = top(user)
  return next((o for o in gc.get_objects() if isinstance(o, NewScriptForm) and getattr(o, "dialog", None) is dialog), None)


async def open_form(user, core, view, uid, how="menu"):
  with view.area:
    panel = view.show_cluster(uid)
  if how == "menu":
    choose(user, "new_script")
  else:
    click(button(panel.jobs.box, "✚ New job script…"))
  await until(core, lambda: dialogs(user) and form_of(user) is not None, 3)
  return panel, form_of(user)


def test_the_form_on_an_ssh_tab(check, core, cluster_side, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  local, daint, jureca = tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    panel, form = await open_form(user, core, view, 11)
    check("☰ Menu → New job script: the dialog for the tab shown", form is not None and form.panel is panel)
    if form is None:
      return
    ok = await until(core, lambda: form.facts is not None, 3)
    check("the cluster's facts asked in a worker with the tab's connection (not the terminal's tab)", ok
          and cluster_side["facts"] == [(daint.connection, True)], cluster_side["facts"])
    dialog = top(user)
    check("its title and intro, the terminal's", by_testid(dialog, "newscript-title").text == "New job script" and NS.INTRO in
          [getattr(e, "text", None) for e in dialog.descendants()])
    check("the terminal's fields: kind (hybrid), account and partition (the cluster's, the first chosen), time, the numbers, name, file in the home",
          form.kind.value == "hybrid" and form.account.value == "acct1" and form.partition.value == "normal" and form.name.value == "myjob"
          and form.path.value == "/users/me/myjob.sh" and set(form.numbers) == {"nodes", "ntasks_per_node", "cpus_per_task", "gpus_per_node"},
          (form.kind.value, form.account.value, form.partition.value, form.path.value))
    check("…the partitions with their numbers, the default first; default to leave it to the cluster", list(form.partition.options.items()) == [
          ("", "default"), ("normal", "normal (256 CPUs, max 1-00:00:00)"), ("gpu", "gpu (288 CPUs, 4 GPUs, max 12:00:00)")], form.partition.options)
    check("hybrid on normal: a task per NUMA domain (the site's 8), two nodes", form.numbers["nodes"].value == "2"
          and form.numbers["ntasks_per_node"].value == "8" and form.numbers["cpus_per_task"].value == "16", {k: f.value for k, f in form.numbers.items()})
    note = "".join(e.text for e in by_testid(dialog, "newscript-note").descendants() if hasattr(e, "text"))
    check("…the partition's numbers under them", note.startswith("normal: 256 CPUs (2 sockets × 64 cores × 2 threads)"), note)
    form.kind.value = "gpu"
    form.partition.value = "gpu"
    check("a kind and a partition chosen: their numbers, the preview follows", form.numbers["ntasks_per_node"].value == "4"
          and form.numbers["gpus_per_node"].value == "4" and "#SBATCH --partition=gpu" in form.preview.value and "--ntasks-per-node=4" in form.preview.value,
          form.preview.value[:600])
    type_in(form.name, "sim")
    check("the job's name typed: the file follows it, the preview has it", form.path.value == "/users/me/sim.sh" and "--job-name=sim" in form.preview.value,
          form.path.value)
    type_in(form.path, "/scratch/me/run/sim.sh")
    type_in(form.time, "00:20:00")
    type_in(form.numbers["cpus_per_task"], "")
    check("…the file typed: the script runs there; the time typed; a number left empty: its default", "--chdir=/scratch/me/run" in form.preview.value
          and "--time=00:20:00" in form.preview.value and "--cpus-per-task=1" in form.preview.value, form.preview.value[:700])
    type_in(form.numbers["nodes"], "3")
    for typed in ("3.5", "4,", "two", "1e3"):
      type_in(form.numbers["nodes"], typed)
    type_in(form.numbers["gpus_per_node"], "a100:2")
    check("the numbers take only integers, as the terminal's (what is none is refused, the field keeps what it had)",
          form.numbers["nodes"].value == "3" and form.numbers["gpus_per_node"].value == "4" and "--nodes=3" in form.preview.value,
          (form.numbers["nodes"].value, form.numbers["gpus_per_node"].value))
    type_in(form.name, "sim2")
    check("…the name again: the file follows it in the directory typed (as the terminal)", form.path.value == "/scratch/me/run/sim2.sh", form.path.value)
    check("the preview is read only", form.preview.props.get("disable") is True or not form.preview.enabled)
    # Create, refused: said in the dialog, which stays with what was typed
    cluster_side["refuse"] = "/scratch/me/run/sim2.sh exists already: pick another name"
    click(by_testid(dialog, "newscript-create"))
    ok = await until(core, lambda: by_testid(dialog, "newscript-result").text, 3)
    check("Create of a file that exists: refused in the dialog, which stays with what was typed", ok and top(user) is dialog
          and by_testid(dialog, "newscript-result").text == "/scratch/me/run/sim2.sh exists already: pick another name" and form.path.value == "/scratch/me/run/sim2.sh"
          and form.name.value == "sim2", by_testid(dialog, "newscript-result").text)
    check("…written with the tab's connection, in a worker", [c[2:] for c in cluster_side["create"]] == [(daint.connection, True)])
    check("…its button usable again", by_testid(dialog, "newscript-create").enabled)
    type_in(form.name, "sim3")
    check("a field changed: what was refused goes", by_testid(dialog, "newscript-result").text == "")
    cluster_side["refuse"] = "Permission denied"
    click(by_testid(dialog, "newscript-create"))
    ok = await until(core, lambda: by_testid(dialog, "newscript-result").text, 3)
    check("a write that fails: said in the dialog likewise", ok and by_testid(dialog, "newscript-result").text == "Permission denied" and top(user) is dialog)
    # Create: written once (a double click), closed, opened in this browser's script view
    cluster_side["refuse"] = None
    n = len(cluster_side["create"])
    click(by_testid(dialog, "newscript-create"))
    click(by_testid(dialog, "newscript-create"))
    ok = await until(core, lambda: not dialogs(user) and cluster_side["opened"], 3)
    made = cluster_side["create"][n:]
    check("Create: written once for a double click, the text of the preview, at the path typed", ok and len(made) == 1
          and made[0][0] == "/scratch/me/run/sim3.sh" and "--job-name=sim3" in made[0][1] and made[0][2] is daint.connection, made)
    check("…the dialog closed, the script opened in this browser's view of the tab", cluster_side["opened"] == [(user.client.id, 11, "/scratch/me/run/sim3.sh")],
          cluster_side["opened"])
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_entries_local_and_not_logged_in(check, core, cluster_side, monkeypatch):
  # (the terminal shows an SSH tab: a local tab's work bound to remote.CURRENT would run there, not with no connection)
  monkeypatch.setattr(remote, "ssh_connection", SimpleNamespace(destination="elsewhere", ready=True))
  from test_pages import simulate
  local, daint, jureca = tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    panel, form = await open_form(user, core, view, 10, how="button")
    check("New job script… above the job list: the dialog for its tab", form is not None and form.panel is panel)
    if form is None:
      return
    await until(core, lambda: form.facts is not None, 3)
    check("a local tab's: titled with where it writes (L3.2), in the home there, its facts with no connection (the machine slurp runs on)",
          by_testid(top(user), "newscript-title").text == "New job script on the machine slurp runs on"
          and form.path.value == os.path.join(os.path.expanduser("~"), "myjob.sh") and cluster_side["facts"] == [(None, True)], cluster_side["facts"])
    click(button(top(user), "Cancel"))
    check("Cancel closes it, nothing written", await until(core, lambda: not dialogs(user), 2) and cluster_side["create"] == [])
    panel, form = await open_form(user, core, view, 10, how="button")
    await until(core, lambda: form.facts is not None, 3)
    type_in(form.path, "run/sim.sh")
    made = os.path.join(os.path.expanduser("~"), "run", "sim.sh")
    check("a file typed relative: the script runs in its directory in the home", f"--chdir={os.path.dirname(made)}" in form.preview.value)
    click(by_testid(top(user), "newscript-create"))
    ok = await until(core, lambda: cluster_side["opened"], 3)
    check("…its Create: written with no connection, on the machine slurp runs on, in the home (not in slurp's working directory)",
          ok and [(c[0], *c[2:]) for c in cluster_side["create"]] == [(made, None, True)] and cluster_side["opened"][-1][2] == made, cluster_side["create"])
    with view.area:
      view.show_cluster(12)
    choose(user, "new_script")
    ok = await until(core, lambda: "log in first" in notes(user), 2)
    check("a tab not logged in: log in first (as the terminal), no dialog", ok and not dialogs(user))
    with view.area:
      view.show_transfers()
    choose(user, "new_script")
    await until(core, lambda: notes(user).count("log in first") == 2, 2)
    check("from Transfers: the tab shown before is shown first, its dialog (as the terminal)", not view.in_transfers and view.shown == 12
          and not dialogs(user) and notes(user).count("log in first") == 2, (view.in_transfers, view.shown))
    panel, form = await open_form(user, core, view, 11)
    top(user).value = False # (Esc)
    check("Esc closes it", await until(core, lambda: not dialogs(user), 2) and len(cluster_side["create"]) == 1)
  simulate(core, scenario)


def test_the_tab_closed_under_it(check, core, cluster_side, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  local, daint, jureca = tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    panel, form = await open_form(user, core, view, 11)
    await until(core, lambda: form.facts is not None, 3)
    create = by_testid(top(user), "newscript-create")
    count = len(notes(user))
    await core.tab_close(11, by="w2")
    ok = await until(core, lambda: 11 not in view.rows and not dialogs(user), 3)
    check("its tab closed by another view: the dialog goes, as closed without an answer", ok and form.dialog.is_deleted)
    check("…the page hears who closed the tab, and nothing more", notes(user)[count:] == ["tab daint closed from a browser (through web link w2)"], notes(user)[count:])
    click(create)
    await until(core, lambda: False, 0.3)
    check("…a click of Create that comes after does nothing", cluster_side["create"] == [] and cluster_side["opened"] == [])
    check("nothing logged as an error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_one_dialog(check, core, cluster_side):
  from test_pages import simulate
  tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      panel = view.show_cluster(11)
    new = button(panel.jobs.box, "✚ New job script…")
    click(new)
    click(new) # (a double click: both come before the first one's dialog is there)
    await until(core, lambda: False, 0.3)
    check("New job script… clicked twice: one dialog (as the terminal's)", len(dialogs(user)) == 1 and len(cluster_side["facts"]) == 1, len(dialogs(user)))
    choose(user, "new_script")
    await until(core, lambda: False, 0.3)
    check("…and the menu's entry while it is open: none more", len(dialogs(user)) == 1, len(dialogs(user)))
    click(button(top(user), "Cancel"))
    await until(core, lambda: not dialogs(user), 2)
    choose(user, "new_script")
    choose(user, "new_script")
    ok = await until(core, lambda: dialogs(user), 2)
    await until(core, lambda: False, 0.3)
    check("closed: it opens again, once for the menu's entry chosen twice", ok and len(dialogs(user)) == 1, len(dialogs(user)))
  simulate(core, scenario)


def test_closed_while_create_runs(check, core, cluster_side, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    panel, form = await open_form(user, core, view, 11)
    await until(core, lambda: form.facts is not None, 3)
    cluster_side["hold"] = threading.Event()
    click(by_testid(top(user), "newscript-create"))
    await until(core, lambda: cluster_side["create"], 3)
    top(user).value = False # (Esc while it writes)
    await until(core, lambda: not dialogs(user), 2)
    cluster_side["hold"].set()
    ok = await until(core, lambda: cluster_side["opened"], 3)
    check("Esc while Create writes: the writing is not stopped halfway (the file and logs/), the script opens in this browser's view",
          ok and cluster_side["done"] == ["/users/me/myjob.sh"] and cluster_side["opened"] == [(user.client.id, 11, "/users/me/myjob.sh")],
          (cluster_side["done"], cluster_side["opened"]))
    # Cancel while Create fails: its error said on the page
    panel, form = await open_form(user, core, view, 11)
    await until(core, lambda: form.facts is not None, 3)
    cluster_side["hold"], cluster_side["refuse"] = threading.Event(), "Permission denied"
    count = len(notes(user))
    click(by_testid(top(user), "newscript-create"))
    await until(core, lambda: len(cluster_side["create"]) == 2, 3)
    click(button(top(user), "Cancel"))
    await until(core, lambda: not dialogs(user), 2)
    cluster_side["hold"].set()
    ok = await until(core, lambda: "Permission denied" in notes(user)[count:], 3)
    check("Cancel while Create fails: its error said on the page (as the terminal), nothing opened", ok and len(cluster_side["opened"]) == 1,
          (notes(user)[count:], cluster_side["opened"]))
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_two_browsers(check, core, cluster_side):
  from nicegui import core as ngcore
  from nicegui.testing import User
  from nicegui.testing.user import httpx2
  from test_pages import simulate
  from tabskit import view_of
  tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    other = User(httpx2.AsyncClient(transport=httpx2.ASGITransport(ngcore.app), base_url="http://test"))
    try:
      await other.open("/")
      second = view_of(other)
      with second.area:
        second.show_cluster(11)
      panel, form = await open_form(user, core, view, 11)
      await until(core, lambda: form.facts is not None, 3)
      check("one browser's dialog: not in the other", dialogs(user) and not dialogs(other))
      click(by_testid(top(user), "newscript-create"))
      ok = await until(core, lambda: cluster_side["opened"], 3)
      check("…its script opens in its own view of the tab, not in the other's", ok and cluster_side["opened"] == [(user.client.id, 11, "/users/me/myjob.sh")]
            and not dialogs(other), cluster_side["opened"])
    finally:
      await other.http_client.aclose()
  simulate(core, scenario)

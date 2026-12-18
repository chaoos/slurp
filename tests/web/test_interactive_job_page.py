"""Interactive job in the web UI (NiceGUI's simulated browser; web/interactive.py): from the ☰ menu, for the tab the
page shows: the terminal's fields (account typed or picked from the tab's, the partitions sinfo lists, asked with the
tab's connection, the time with the terminal's limits, nodes, GPUs, name) write the command, which stays editable and
must start with sbatch (else said in the dialog, which stays); Submit closes it and runs sbatch once (a double click,
a second click while it runs: once; never retried), with the tab's connection in its login directory, in a worker;
the answer said on this page only; the tab this browser acted on loads again (not another); a tab not logged in: "log
in first"; a tab closed under the dialog, or while sbatch runs, ends it cleanly. (sinfo and sbatch are stand-ins
here: the lab's fake Slurm in tests/e2e/test_web_newjob.py.)"""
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

from slurp import jobactions  # noqa: E402
from slurp.cluster import remote  # noqa: E402


@pytest.fixture
def slurm(monkeypatch):
  """sinfo's partitions and sbatch, stood in for: each records the connection it ran with (remote.conn() in its
  worker); sbatch answers knobs["answer"], and waits for knobs["hold"] when it is set (an Event)"""
  main = threading.get_ident()
  seen = {"sinfo": [], "sbatch": [], "answer": SimpleNamespace(returncode=0, stdout="Submitted batch job 9100\n", stderr=""), "hold": None}
  def partitions():
    seen["sinfo"].append((remote.conn(), threading.get_ident() != main))
    return ["normal", "debug", "gpu"]
  def submit(args, home):
    seen["sbatch"].append((args, home, remote.conn(), threading.get_ident() != main))
    if seen["hold"] is not None:
      seen["hold"].wait(5)
    if isinstance(seen["answer"], Exception): # (the tab's connection went while it ran)
      raise seen["answer"]
    return seen["answer"]
  monkeypatch.setattr(jobactions, "interactive_partitions", partitions)
  monkeypatch.setattr(jobactions, "submit_interactive", submit)
  return seen


def tabs(core):
  local, daint, jureca = with_tabs(core)
  daint.connection.destination = "daint"
  daint.accounts = ["acct1", "proj2"]
  return local, daint, jureca


def form_of(user):
  import gc
  from slurp.web.interactive import InteractiveJobForm
  dialog = top(user)
  return next((o for o in gc.get_objects() if isinstance(o, InteractiveJobForm) and getattr(o, "dialog", None) is dialog), None)


async def open_form(user, core, view, uid):
  with view.area:
    view.show_cluster(uid)
  choose(user, "interactive_job")
  await until(core, lambda: dialogs(user) and form_of(user) is not None, 3)
  return form_of(user)

def reloads(core):
  return [c for c in core.calls if c[0] == "reload"]


def test_the_dialog_and_submit(check, core, slurm, caplog):
  from nicegui import ui
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  local, daint, jureca = tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    form = await open_form(user, core, view, 11)
    check("☰ Menu → Interactive job: the dialog for the tab shown", form is not None)
    if form is None:
      return
    dialog = top(user)
    submit = by_testid(dialog, "interactive-submit")
    texts = [e.text for e in dialog.descendants() if isinstance(e, ui.label)]
    check("its title and explanation, the terminal's", texts[:2] == ["Interactive job on daint", jobactions.INTERACTIVE_EXPLANATION], texts[:2])
    check("the command at first: the terminal's", form.command.value == jobactions.interactive_job_command())
    ok = await until(core, lambda: len(form.partition.options) > 1, 3)
    check("the partitions sinfo lists, asked in a worker with the tab's connection", ok and list(form.partition.options) == ["", "normal", "debug", "gpu"]
          and slurm["sinfo"] == [(daint.connection, True)], (form.partition.options, slurm["sinfo"]))
    check("the tab's accounts: to pick, and to complete what is typed; the time limits complete the time", list(form.pick.options) == ["", "acct1", "proj2"]
          and form.account.props.get("_autocomplete") == ["acct1", "proj2"] and form.time.props.get("_autocomplete") == jobactions.TIME_LIMITS)
    form.pick.value = "proj2"
    form.partition.value = "debug"
    type_in(form.time, "00:30:00")
    type_in(form.gpus, "4")
    text = form.command.value
    check("the fields write the command", all(x in text for x in ("--account=proj2", "--partition=debug", "--time=00:30:00", "--gpus-per-node=4"))
          and form.account.value == "proj2", text)
    type_in(form.nodes, "2")
    type_in(form.nodes, "two")
    type_in(form.gpus, "a100:2")
    check("nodes and GPUs/node take only integers, as the terminal's (what is none is refused, the field keeps what it had)",
          form.nodes.value == "2" and form.gpus.value == "4" and "--nodes=2" in form.command.value and "--gpus-per-node=4" in form.command.value,
          (form.nodes.value, form.gpus.value, form.command.value))
    type_in(form.gpus, "")
    check("…GPUs/node emptied: none asked", "--gpus" not in form.command.value and form.gpus.value == "", form.command.value)
    type_in(form.gpus, "4")
    type_in(form.account, "myown")
    check("an own account typed", "--account=myown" in form.command.value)
    text = form.command.value
    form.command.value = "srun sleep 1" # (typed in its editor)
    click(by_testid(dialog, "interactive-submit"))
    ok = await until(core, lambda: by_testid(dialog, "interactive-result").text, 2)
    check("a command that does not start with sbatch: refused in the dialog, which stays with what was typed", ok and top(user) is dialog
          and by_testid(dialog, "interactive-result").text == "the command must start with sbatch" and form.command.value == "srun sleep 1"
          and slurm["sbatch"] == [])
    form.command.value = "sbatch 'x"
    check("…the command edited: what was refused goes", by_testid(dialog, "interactive-result").text == "")
    click(by_testid(dialog, "interactive-submit"))
    ok = await until(core, lambda: by_testid(dialog, "interactive-result").text, 2)
    check("…one that is no command: said likewise", ok and by_testid(dialog, "interactive-result").text.startswith("invalid command: "))
    form.command.value = text + " --mem=10G"
    slurm["hold"] = threading.Event()
    count = len(notes(user))
    click(submit)
    click(submit)
    ok = await until(core, lambda: slurm["sbatch"] and not dialogs(user), 3)
    click(submit) # (a click that comes while sbatch runs: the dialog has gone)
    check("Submit: the dialog closes, sbatch runs once for a double click and a click after (in a worker, with the tab's connection, in its login directory)",
          ok and len(slurm["sbatch"]) == 1 and slurm["sbatch"][0][1:] == ("/users/me", daint.connection, True)
          and "--account=myown" in slurm["sbatch"][0][0] and slurm["sbatch"][0][0][-1] == "--mem=10G", slurm["sbatch"])
    check("…the button disabled once clicked", not submit.enabled)
    slurm["hold"].set()
    ok = await until(core, lambda: "submitted interactive job 9100" in notes(user)[count:] and reloads(core), 3)
    check("…its answer said; the tab this browser acted on loads again (only it)", ok and reloads(core) == [("reload", 11)], (notes(user)[count:], reloads(core)))
    await until(core, lambda: False, 0.5) # (a second sbatch, started late, would have come by now)
    check("…and sbatch still once after it answered", len(slurm["sbatch"]) == 1 and reloads(core) == [("reload", 11)], (slurm["sbatch"], reloads(core)))
    check("no error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_failed_local_and_not_logged_in(check, core, slurm, monkeypatch):
  # (the terminal shows an SSH tab: a local tab's work bound to remote.CURRENT would run there, not with no connection)
  monkeypatch.setattr(remote, "ssh_connection", SimpleNamespace(destination="elsewhere", ready=True))
  from test_pages import simulate
  local, daint, jureca = tabs(core)
  slurm["answer"] = SimpleNamespace(returncode=1, stdout="", stderr="sbatch: error: invalid partition specified: x\n")
  async def scenario(user, server):
    view = await opened(user, server, core)
    form = await open_form(user, core, view, 10)
    check("a local tab's: the partitions asked with no connection (the machine slurp runs on)", form is not None
          and await until(core, lambda: slurm["sinfo"], 2) and slurm["sinfo"] == [(None, True)])
    check("…titled with where it runs (L3.2)", by_testid(top(user), "interactive-title").text == "Interactive job on the machine slurp runs on",
          by_testid(top(user), "interactive-title").text)
    click(by_testid(top(user), "interactive-submit"))
    ok = await until(core, lambda: "sbatch failed: sbatch: error: invalid partition specified: x" in notes(user), 3)
    check("sbatch failed: said (sbatch's words), no load", ok and reloads(core) == [], (notes(user), reloads(core)))
    check("…it ran in the home there, with no connection", slurm["sbatch"][0][1:] == (os.path.expanduser("~"), None, True), slurm["sbatch"])
    with view.area:
      view.show_cluster(12)
    choose(user, "interactive_job")
    ok = await until(core, lambda: "log in first" in notes(user), 2)
    check("a tab not logged in: log in first (as the terminal), no dialog", ok and not dialogs(user))
    form = await open_form(user, core, view, 11)
    click(button(top(user), "Cancel"))
    check("Cancel: closed, nothing submitted", await until(core, lambda: not dialogs(user), 2) and len(slurm["sbatch"]) == 1)
    form = await open_form(user, core, view, 11)
    top(user).value = False # (Esc)
    check("Esc: closed, nothing submitted", await until(core, lambda: not dialogs(user), 2) and len(slurm["sbatch"]) == 1)
  simulate(core, scenario)


def test_the_connection_gone_while_it_submits(check, core, slurm):
  """The tab's session ended while sbatch ran: said in the terminal's words (its submit's failure), no load"""
  from test_pages import simulate
  tabs(core)
  slurm["answer"] = OSError("the session ended")
  async def scenario(user, server):
    view = await opened(user, server, core)
    await open_form(user, core, view, 11)
    click(by_testid(top(user), "interactive-submit"))
    ok = await until(core, lambda: "submit failed: the session ended" in notes(user), 3)
    check("said as the terminal says it, no load", ok and reloads(core) == [] and not [n for n in notes(user) if n.startswith("sbatch failed")],
          (notes(user), reloads(core)))
  simulate(core, scenario)


def test_the_tab_closed(check, core, slurm, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    form = await open_form(user, core, view, 11)
    submit = by_testid(top(user), "interactive-submit")
    count = len(notes(user))
    await core.tab_close(11, by="w2")
    ok = await until(core, lambda: 11 not in view.rows and not dialogs(user), 3)
    check("its tab closed by another view: the dialog goes, as closed without an answer", ok and form.dialog.is_deleted)
    check("…the page hears who closed the tab, and nothing more", notes(user)[count:] == ["tab daint closed from a browser (through web link w2)"], notes(user)[count:])
    click(submit)
    await until(core, lambda: False, 0.3)
    check("…a click of Submit that comes after does nothing", slurm["sbatch"] == [] and reloads(core) == [])
    # closed while sbatch runs
    form = await open_form(user, core, view, 10)
    slurm["hold"] = threading.Event()
    count = len(notes(user))
    click(by_testid(top(user), "interactive-submit"))
    await until(core, lambda: slurm["sbatch"], 3)
    await core.tab_close(10, by="w2")
    await until(core, lambda: 10 not in view.rows, 3)
    slurm["hold"].set()
    ok = await until(core, lambda: "submitted interactive job 9100" in notes(user)[count:], 3)
    check("its tab closed while sbatch runs: its answer still said (it was submitted), nothing loaded", ok and reloads(core) == [], (notes(user)[count:], reloads(core)))
    check("nothing logged as an error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_one_dialog(check, core, slurm):
  from test_pages import simulate
  tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    with view.area:
      view.show_cluster(11)
    choose(user, "interactive_job")
    choose(user, "interactive_job") # (a double click: both come before the first one's dialog is there)
    await until(core, lambda: False, 0.3)
    check("Interactive job chosen twice: one dialog (as the terminal's)", len(dialogs(user)) == 1 and len(slurm["sinfo"]) == 1, len(dialogs(user)))
    click(by_testid(top(user), "interactive-submit"))
    ok = await until(core, lambda: slurm["sbatch"] and not dialogs(user), 3)
    await until(core, lambda: False, 0.3)
    check("…its Submit: sbatch once, no dialog left to submit again", ok and len(slurm["sbatch"]) == 1 and not dialogs(user), slurm["sbatch"])
    choose(user, "interactive_job")
    check("closed: it opens again", await until(core, lambda: dialogs(user), 2))
  simulate(core, scenario)


def test_the_page_gone_while_sbatch_runs(check, core, slurm, caplog):
  from test_pages import simulate
  caplog.set_level(logging.WARNING)
  tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    await open_form(user, core, view, 11)
    slurm["hold"] = threading.Event()
    click(by_testid(top(user), "interactive-submit"))
    await until(core, lambda: slurm["sbatch"], 3)
    user.client.delete() # (reloaded, or its browser tab closed)
    slurm["hold"].set()
    ok = await until(core, lambda: reloads(core), 3)
    check("its page gone while sbatch runs: submitted, the tab's job list loads again all the same (the terminal's and the other browsers')",
          ok and reloads(core) == [("reload", 11)] and len(slurm["sbatch"]) == 1, reloads(core))
    check("nothing logged as an error", not errors(caplog), errors(caplog))
  simulate(core, scenario)


def test_two_browsers(check, core, slurm):
  from nicegui import core as ngcore
  from nicegui.testing import User
  from nicegui.testing.user import httpx2
  from test_pages import simulate
  tabs(core)
  async def scenario(user, server):
    view = await opened(user, server, core)
    other = User(httpx2.AsyncClient(transport=httpx2.ASGITransport(ngcore.app), base_url="http://test"))
    try:
      await other.open("/")
      await open_form(user, core, view, 11)
      check("one browser's dialog: not in the other", dialogs(user) and not dialogs(other))
      click(by_testid(top(user), "interactive-submit"))
      ok = await until(core, lambda: "submitted interactive job 9100" in notes(user), 3)
      check("…its answer said to it only (as the terminal says its own)", ok and "submitted interactive job 9100" not in notes(other), notes(other))
    finally:
      await other.http_client.aclose()
  simulate(core, scenario)

"""A batch script in the web UI (NiceGUI's simulated browser): the TUI's script view. It opens in its subtab, its text at
once, then the findings of the checks (the engine's, on this machine), its lines marked; Explain; Edit in place, checked
as you type, Save, Done and Reload (asking about unsaved changes, as closing the subtab does); Mute in this script;
Fixed copy (written, opened); Test and Submit (sbatch as the TUI runs it: stand-ins here, the lab's fake Slurm in
tests/e2e/test_web_script.py), the job list loaded again; a change of the file checked again by itself; on a remote tab
all of it with the tab's connection."""
import asyncio
import time
from types import SimpleNamespace

import pytest

pytest.importorskip("nicegui")

from slurp import scriptview as sv  # noqa: E402
from slurp.checks import engine as checks  # noqa: E402
from slurp.cluster import remote  # noqa: E402
from slurp.state import ClusterState  # noqa: E402
from nicekit import back, disconnect, of_page

SCRIPT = ("#!/bin/bash\n#SBATCH --nodes=1\n#SBATCH --mem=64\n#SBATCH --time=01:00:00\nsrun /bin/true\n"
          "#SBATCH --account=late\n") # (R01 on line 3, S03 on line 6)
SEE = 30


async def until(cond, t=8):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await asyncio.sleep(0.05)
  return cond()


async def see(user, text):
  await user.should_see(text, retries=SEE)


@pytest.fixture
def fast(monkeypatch):
  """The slow parts of a check as stand-ins: the quota, the environment replayed on the login node; sbatch: recorded
  (with the tab it ran for), its answers the fake Slurm's"""
  monkeypatch.setattr(checks, "cached_quota", lambda ttl=300: None)
  monkeypatch.setattr("slurp.checks.environment.replay_environment", lambda ctx: {})
  monkeypatch.setattr(sv, "LIVE_DELAY", 0.1)
  monkeypatch.setattr(sv, "POLL", 0.3)
  ran = []
  def run_cmd(cmd, timeout=60, cwd=None, retry=True, **kw):
    ran.append((list(cmd), cwd, remote.tab_name()))
    if "--test-only" in cmd:
      return SimpleNamespace(returncode=0, stdout="", stderr="sbatch: Job 9101 to start at 2026-11-14T18:00:00 using 256 processors")
    return SimpleNamespace(returncode=0, stdout="Submitted batch job 9100\n", stderr="")
  monkeypatch.setattr(sv, "run_cmd", run_cmd)
  return ran


def click(user, text):
  """A click on the button with that text (user.find(...).click() takes the first element that contains the text: a
  tooltip, the status line)"""
  from nicegui import ui
  from nicekit import emit
  buttons = [b for b in user.find(kind=ui.button, content=text).elements if b.text == text and b.visible]
  assert buttons, f"no button {text!r}"
  emit(buttons[-1], "click", {})


def the_panel():
  from slurp.web.view import TabPanel
  return of_page(TabPanel)


def view_of(panel, path):
  entry = panel.views.get(f"path {path}")
  return entry[2] if entry else None


def status(view):
  return "".join(label.text for label in view.status.default_slot.children)


def summary(view):
  return "".join(label.text for label in view.found.summary.default_slot.children)


def ids(view):
  return [f.rule.id for f in view.findings]


def local_tab(core):
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.rows[1] = dict(core.rows[1], in_tui=False)
  core.clusters[10] = ClusterState("Local")


def test_the_script_checked_explained_and_edited(check, core, fast, tmp_path):
  from nicegui import ui
  local_tab(core)
  path = tmp_path / "job.sh"
  path.write_text(SCRIPT)
  async def scenario(user, server):
    await user.open("/")
    await see(user, "Jobs")
    panel = the_panel()
    panel.open_path(str(path))
    ok = await until(lambda: view_of(panel, path) is not None and view_of(panel, path).ctx is not None)
    v = view_of(panel, path)
    check("a batch script opens in the script view, in a subtab named by the file", ok
          and panel.views[f"path {path}"][0].label == "job.sh", list(panel.views))
    ok = await until(lambda: "R01" in ids(v) and "follow" not in summary(v))
    check("its text, read only; its findings (R01 --mem=64, S03 after the command), the status says how many", ok
          and v.editor.value == SCRIPT and not v.editor.enabled and {"R01", "S03"} <= set(ids(v))
          and status(v).startswith(f"{path} · ✖2"), (ids(v), status(v), summary(v)))
    marks = {d["line"]: d.get("class") for d in v.editor.decorations}
    check("…their lines marked (3 and 6: errors)", marks.get(3) == "bg-red-1" and marks.get(6) == "bg-red-1", marks)
    for text in ("Go to line 3", "Mute R01 everywhere", "Mute R01 in this script"):
      await see(user, text)
    check("an entry: Go to line, Mute everywhere, Mute in this script", True)
    # Explain
    click(user, "Explain")
    check("Explain: what Slurm makes of each #SBATCH line, after it", "⟵" in v.editor.value and "IGNORED" in v.editor.value
          and "Explain on" in status(v), v.editor.value)
    click(user, "Explain")
    check("…again: the script as it is", v.editor.value == SCRIPT and "Explain on" not in status(v))
    # Edit, checked as you type
    click(user, "Edit")
    check("Edit: the script editable, Save and Done shown, Edit and Explain not", v.editing and v.editor.enabled
          and v.save_button.visible and v.done_button.visible and not v.edit_button.visible and not v.explain_button.visible)
    v.editor.value = SCRIPT.replace("--mem=64", "--mem=8G")
    check("typed: the status says modified", "editing · modified" in status(v) and "Save writes it, Done stops editing" in status(v),
          status(v))
    ok = await until(lambda: "R01" not in ids(v) and "with the paths on the cluster" in summary(v))
    check("…checked as you type (R01 gone), then with the paths on the cluster; the file as it was", ok
          and path.read_text() == SCRIPT, (ids(v), summary(v)))
    click(user, "Save")
    ok = await until(lambda: path.read_text() == SCRIPT.replace("--mem=64", "--mem=8G"))
    await see(user, "saved job.sh")
    check("Save: the file written, said so; still editing, nothing modified", ok and v.editing and "modified" not in status(v), status(v))
    ok = await until(lambda: v.ctx is not None and v.ctx.probes is not None and "follow" not in summary(v))
    check("…then the full check", ok and "R01" not in ids(v))
    # Done, Reload, closing: they ask about unsaved changes
    v.editor.value = "# x\n" + v.editor.value
    click(user, "Done")
    await see(user, "Leave without saving? Your changes are lost (Save writes them).")
    click(user, "No")
    await asyncio.sleep(0.2)
    check("Done with unsaved changes asks; No: still editing, the edits stay", v.editing and v.editor.value.startswith("# x"))
    click(user, "Reload")
    await see(user, "Your unsaved changes are lost; the script is read from the file again.")
    click(user, "No")
    await asyncio.sleep(0.2)
    check("Reload with unsaved changes asks; No: the edits stay", v.unsaved())
    panel.close_view(f"path {path}")
    await see(user, "job.sh has unsaved changes. Close the subtab and lose them?")
    click(user, "No")
    await asyncio.sleep(0.2)
    check("closing the subtab with unsaved changes asks; No: it stays", f"path {path}" in panel.views)
    click(user, "Done")
    await see(user, "Leave without saving? Your changes are lost (Save writes them).")
    click(user, "Discard")
    ok = await until(lambda: not v.editing)
    check("Discard: not editing, the file's text again, read only", ok and not v.editor.enabled
          and v.editor.value == path.read_text() and v.edit_button.visible, v.editor.value[:40])
    # Mute in this script (not editing: into the file, checked again)
    ok = await until(lambda: "follow" not in summary(v) and "checking" not in summary(v))
    entry = next(e for k, e in v.found.entries if k[0] == "S03")
    from nicekit import emit
    emit(next(b for b in entry.descendants() if isinstance(b, ui.button) and b.text == "Mute S03 in this script"), "click", {})
    ok = await until(lambda: "# slurp: ignore S03" in path.read_text() and "S03" not in ids(v))
    check("Mute S03 in this script: # slurp: ignore after the #! line, checked again without it", ok
          and path.read_text().split("\n")[1] == "# slurp: ignore S03", path.read_text()[:60])
    # a change of the file: checked again by itself
    path.write_text(SCRIPT + "#changed\n")
    ok = await until(lambda: "#changed" in v.editor.value and "S03" in ids(v))
    check("a change of the file is seen and checked again by itself", ok, v.editor.value[-30:])
    # closing without unsaved changes: at once
    panel.close_view(f"path {path}")
    ok = await until(lambda: f"path {path}" not in panel.views)
    check("✕ without unsaved changes: the subtab closes", ok)
  from test_pages import simulate
  simulate(core, scenario)


def test_test_submit_and_the_fixed_copy(check, core, fast, tmp_path):
  local_tab(core)
  path = tmp_path / "job.sh"
  path.write_text(SCRIPT.replace("srun /bin/true", "srun ./app $SLURM_ARRAY_TASK_ID"))
  async def scenario(user, server):
    await user.open("/")
    await see(user, "Jobs")
    panel = the_panel()
    panel.open_path(str(path))
    ok = await until(lambda: view_of(panel, path) is not None and "S03" in ids(view_of(panel, path)))
    v = view_of(panel, path)
    check("opened, checked", ok)
    click(user, "Test")
    await see(user, "Slurm accepts it; it would start at 2026-11-14 18:00:00")
    check("Test: sbatch --test-only in the script's directory, on the tab's machine; the status says it",
          fast[-1] == (["sbatch", "--test-only", str(path)], str(tmp_path), "Local")
          and status(v) == f"{path} · Slurm accepts it; it would start at 2026-11-14 18:00:00", (fast, status(v)))
    click(user, "Submit…")
    await see(user, "Submit job.sh")
    from nicegui import ui
    intro = next((label.text for label in user.find(ui.label).elements if label.text.startswith("The checks found")), "")
    check("…what the checks found, where it is submitted", intro == f"The checks found 2 errors and 1 warnings.  It is submitted in {tmp_path}.", intro)
    await see(user, "not an array: one job")
    command = next(c for c in user.find(ui.codemirror).elements if c is not v.editor)
    array = next(i for i in user.find(ui.input).elements if i.label == "Array (task ids)")
    check("Submit asks: what the checks found, where, the command", command.value == f"sbatch {path}", command.value)
    array.value = "1-4%2"
    await see(user, "an array of 4 tasks, ids 1, 2, 3, 4 (first 1, last 4), at most 2 at a time")
    check("an array range: --array in the command, how many tasks", command.value == f"sbatch --array=1-4%2 {path}", command.value)
    array.value = "1-x"
    await see(user, "not an array range: ids like 1-100, 0-9:2 (every 2nd), 1,5,7, and %50 for at most 50 at a time")
    check("…not a range: said, the command stays", command.value == f"sbatch --array=1-4%2 {path}")
    command.value = f"srun {path}"
    click(user, "Submit")
    await see(user, "the command must start with sbatch")
    command.value = f"sbatch --array=1-4%2 --job-name=edited {path}"
    click(user, "Submit")
    await see(user, "submitted job 9100 (array 1-4%2)")
    check("Submit: the command as edited, in the script's directory; the tab's job list loaded again",
          fast[-1] == (["sbatch", "--array=1-4%2", "--job-name=edited", str(path)], str(tmp_path), "Local")
          and ("reload", 10) in core.calls, (fast[-1:], core.calls[-2:]))
    # Fixed copy: the diff, written next to it, opened in its own script view
    click(user, "Fixed copy…")
    await see(user, f"Fixed copy of {path}")
    click(user, "Write job.fixed.sh")
    fixed = tmp_path / "job.fixed.sh"
    ok = await until(lambda: fixed.exists() and view_of(panel, fixed) is not None)
    await see(user, f"wrote {fixed}")
    check("Write: the copy written, said so, opened in the script view", ok and "#SBATCH --account=late" in fixed.read_text()
          and panel.subtabs.value == f"path {fixed}", list(panel.views))
  from test_pages import simulate
  simulate(core, scenario)


def test_what_test_said_stays(check, core, fast, monkeypatch, tmp_path):
  """The environment is replayed for seconds after the other findings are there: Test may have answered meanwhile"""
  import threading
  local_tab(core)
  path = tmp_path / "job.sh"
  path.write_text(SCRIPT)
  replayed = threading.Event()
  monkeypatch.setattr("slurp.checks.environment.replay_environment", lambda ctx: {} if replayed.wait(10) else {})
  async def scenario(user, server):
    await user.open("/")
    await see(user, "Jobs")
    panel = the_panel()
    panel.open_path(str(path))
    await until(lambda: view_of(panel, path) is not None and "S03" in ids(view_of(panel, path)))
    v = view_of(panel, path)
    click(user, "Test")
    await until(lambda: "Slurm accepts it" in status(v))
    said = status(v)
    check("Test answers while the environment is replayed", "Slurm accepts it" in said and "environment" in summary(v), (said, summary(v)))
    replayed.set()
    ok = await until(lambda: "environment" not in summary(v))
    check("…its answer stays when that is done", ok and status(v) == said, (status(v), summary(v)))
    click(user, "Explain")
    check("…until something else is said there", "Explain on" in status(v) and "accepts" not in status(v), status(v))
  from test_pages import simulate
  simulate(core, scenario)


class Connection:
  destination, ready, state = "daint", True, "ready"


def test_on_a_remote_tab_the_tabs_connection(check, core, fast, monkeypatch, tmp_path):
  """The checks, Test and Submit run with the tab's connection (not the TUI's tab, nor this machine); a tab that is not
  connected says so and runs nothing"""
  cluster = ClusterState("daint", "daint")
  cluster.connection = Connection()
  core.clusters[11] = cluster
  path = "/home/me/run/job.sh"
  checked = []
  def check_steps(p, text=None, known_mtime=None, progress=None):
    checked.append((p, remote.tab_name()))
    ctx = checks.make_context(SCRIPT, p)
    yield "text", SCRIPT, 1.0, ""
    yield "checked", checks.run_rules(ctx), ctx, 1.0, False
  monkeypatch.setattr(sv, "check_steps", check_steps)
  monkeypatch.setattr(sv, "mtime", lambda p: 1.0)
  async def scenario(user, server):
    from slurp.web import files
    await user.open("/")
    await see(user, "user@daint.alps.cscs.ch")
    panel = the_panel()
    files.show(panel, "script", path)
    ok = await until(lambda: view_of(panel, path) is not None and view_of(panel, path).ctx is not None)
    v = view_of(panel, path)
    check("the checks with the tab's connection", ok and checked == [(path, "daint")] and remote.tab_name() == "Local", checked)
    click(user, "Test")
    await see(user, "Slurm accepts it; it would start at 2026-11-14 18:00:00")
    check("Test with the tab's connection", fast[-1] == (["sbatch", "--test-only", path], "/home/me/run", "daint"), fast)
    cluster.connection = None
    n = len(fast)
    click(user, "Test")
    await see(user, "not connected to daint")
    check("not connected: said so, nothing runs", len(fast) == n and v.ctx is not None)
  from test_pages import simulate
  simulate(core, scenario)


def test_a_save_that_fails(check, core, fast, monkeypatch, tmp_path):
  """Save that cannot write (over quota, the connection lost): said, and the edits stay unsaved (it said "saved", and
  Done, ✕ and leaving the page no longer asked: the edits were lost)"""
  local_tab(core)
  path = tmp_path / "job.sh"
  path.write_text(SCRIPT)
  def write_script(p, text):
    raise OSError(122, "Disk quota exceeded")
  monkeypatch.setattr(sv, "write_script", write_script)
  async def scenario(user, server):
    await user.open("/")
    await see(user, "Jobs")
    panel = the_panel()
    panel.open_path(str(path))
    ok = await until(lambda: view_of(panel, path) is not None and view_of(panel, path).ctx is not None)
    v = view_of(panel, path)
    click(user, "Edit")
    v.editor.value = SCRIPT.replace("--mem=64", "--mem=8G")
    click(user, "Save")
    await see(user, "Disk quota exceeded")
    await asyncio.sleep(0.3)
    check("not written: said, not \"saved\"; the edits still unsaved", ok and v.unsaved() and "modified" in status(v)
          and not any(m.startswith("saved") for m in user.notify.messages), (user.notify.messages, status(v)))
  from test_pages import simulate
  simulate(core, scenario)


def test_a_script_that_is_not_shown_whole(check, core, fast, monkeypatch, tmp_path):
  """A script longer than 1 MB: only its beginning is read and shown; Edit and Save, and Mute in this script, wrote just
  that into the file. Now it says so, is not edited here nor copied, and is muted in the file itself"""
  from nicegui import ui
  from nicekit import emit
  local_tab(core)
  path = tmp_path / "job.sh"
  long = SCRIPT + "# filler filler filler filler filler filler\n" * 30_000 + "srun ./last\n"
  path.write_text(long)
  lacks = "it is longer than 1 MB, only its beginning is shown and checked"
  def settled(v):
    return "follow" not in summary(v) and "checking" not in summary(v)
  async def scenario(user, server):
    await user.open("/")
    await see(user, "Jobs")
    panel = the_panel()
    panel.open_path(str(path))
    ok = await until(lambda: view_of(panel, path) is not None and "S03" in ids(view_of(panel, path)) and settled(view_of(panel, path)))
    v = view_of(panel, path)
    check("its beginning, checked; the status says that it is only that", ok and long.startswith(v.editor.value)
          and "srun ./last" not in v.editor.value and status(v).endswith(f" · {lacks}") and " · ✖2" in status(v), status(v))
    click(user, "Edit")
    await see(user, f"job.sh cannot be edited here: {lacks}. Edit outside opens the file itself")
    check("Edit: refused, why", not v.editing and not v.editor.enabled and v.edit_button.visible)
    click(user, "Fixed copy…")
    await see(user, f"no copy of job.sh: {lacks}")
    check("Fixed copy: refused too", not (tmp_path / "job.fixed.sh").exists())
    entry = next(e for k, e in v.found.entries if k[0] == "S03")
    emit(next(b for b in entry.descendants() if isinstance(b, ui.button) and b.text == "Mute S03 in this script"), "click", {})
    ok = await until(lambda: "S03" not in ids(v) and settled(v))
    check("Mute S03 in this script: into the file, all the rest of it as it was", ok
          and path.read_text() == long.replace("#!/bin/bash\n", "#!/bin/bash\n# slurp: ignore S03\n"), (path.stat().st_size, len(long)))
    path.write_text(SCRIPT)
    ok = await until(lambda: v.editor.value == SCRIPT and settled(v))
    click(user, "Edit")
    check("shorter now: the status no longer says it, Edit works", ok and lacks not in status(v) and v.editing, status(v))
    path.write_text(long) # (it grows while it is edited)
    click(user, "Reload")
    ok = await until(lambda: not v.editing and settled(v))
    check("Reload while editing a file that is too long now: not edited any more, why", ok and lacks in status(v)
          and user.notify.messages.count(f"job.sh cannot be edited here: {lacks}. Edit outside opens the file itself") == 2
          and long.startswith(v.editor.value) and not v.editor.enabled and v.edit_button.visible, (status(v), user.notify.messages))
    path.unlink()
    click(user, "Check")
    ok = await until(lambda: "reading it failed" in status(v) and settled(v))
    check("a script that is gone: that it could not be read, not that it has no problems", ok
          and status(v) == f"{path} · reading it failed (No such file or directory)" and summary(v) == "reading it failed (No such file or directory)", (status(v), summary(v)))
    click(user, "Edit")
    check("…and no empty editor for it", not v.editing)
    probe = checks.run_probe
    monkeypatch.setattr(checks, "run_probe", lambda wanted: (time.sleep(1), probe(wanted))[1]) # (a slow cluster)
    path.write_text(SCRIPT)
    ok = await until(lambda: v.editor.value == SCRIPT and "checking: its paths" in status(v))
    check("it is back: shown, by itself, and what is checked, no more that it could not be read", ok and "reading" not in summary(v), (status(v), summary(v)))
    ok = await until(lambda: settled(v))
    check("…then its problems", ok and status(v).startswith(f"{path} · ✖") and "reading" not in status(v), status(v))
  from test_pages import simulate
  simulate(core, scenario)


def test_edit_while_a_changed_file_is_read(check, core, fast, monkeypatch, tmp_path):
  """The file is changed by something else, slurp sees it and reads it (a slow cluster), Edit is pressed: the editor has the old
  text, and Save asks (it held the change for its own and wrote over it)"""
  local_tab(core)
  path = tmp_path / "job.sh"
  path.write_text(SCRIPT)
  real, slow = sv.read_shown, []
  monkeypatch.setattr(sv, "read_shown", lambda p: (slow.append(1), time.sleep(1.5), real(p))[2] if slow else real(p))
  changed = SCRIPT + "srun ./added_elsewhere\n"
  async def scenario(user, server):
    await user.open("/")
    await see(user, "Jobs")
    panel = the_panel()
    panel.open_path(str(path))
    await until(lambda: view_of(panel, path) is not None and view_of(panel, path).first_shown)
    v = view_of(panel, path)
    slow.append(1)
    path.write_text(changed)
    ok = await until(lambda: len(slow) > 1)
    click(user, "Edit")
    check("the file is being read, Edit: the text as it was", ok and v.editing and v.editor.value == SCRIPT)
    await see(user, "the file was changed on disk while you edit it")
    v.editor.value = SCRIPT + "# mine\n"
    click(user, "Save")
    await see(user, "The file changed on disk")
    check("…Save asks before it writes over it", path.read_text() == changed, path.read_text())
  from test_pages import simulate
  simulate(core, scenario)


def test_submit_of_a_script_that_is_not_shown_whole(check, core, fast, tmp_path):
  """Submit's dialog says that the checks have not seen all of it, and not what they cannot know: that it never uses the task id"""
  local_tab(core)
  path = tmp_path / "job.sh"
  path.write_text("#!/bin/bash\n#SBATCH --time=01:00:00\n#SBATCH --array=1-3\n" + "# filler filler filler\n" * 50_000 + "srun ./app $SLURM_ARRAY_TASK_ID\n")
  async def scenario(user, server):
    from nicegui import ui
    await user.open("/")
    await see(user, "Jobs")
    panel = the_panel()
    panel.open_path(str(path))
    await until(lambda: view_of(panel, path) is not None and view_of(panel, path).first_shown)
    click(user, "Submit…")
    await see(user, "The checks found")
    texts = [e.text for e in user.find(ui.label).elements]
    check("it says so", any("but it is longer than 1 MB, only its beginning is shown and checked. It is" in t.replace("  ", " ") for t in texts)
          and not any("never uses" in t for t in texts), [t for t in texts if "checks" in t or "uses" in t])
  from test_pages import simulate
  simulate(core, scenario)


def test_the_poll_one_at_a_time(check, core, fast, monkeypatch, tmp_path):
  """The script view's look whether its file changed: one at a time (during a reconnect each waited minutes, a new one
  every few seconds: threads piled up)"""
  import threading
  local_tab(core)
  path = tmp_path / "job.sh"
  path.write_text(SCRIPT)
  real, stuck, calls = sv.mtime, threading.Event(), []
  async def scenario(user, server):
    await user.open("/")
    await see(user, "Jobs")
    panel = the_panel()
    panel.open_path(str(path))
    ok = await until(lambda: view_of(panel, path) is not None and view_of(panel, path).mtime is not None)
    def mtime(p):
      calls.append(p)
      stuck.wait(5) # (the connection does not answer)
      return real(p)
    monkeypatch.setattr(sv, "mtime", mtime)
    await asyncio.sleep(1.5) # (POLL is 0.3 s here: five polls due)
    n = len(calls)
    stuck.set()
    check("one look at a time while it hangs", ok and n == 1, n)
    await until(lambda: len(calls) > n + 1)
    was = disconnect(user.client)
    await asyncio.sleep(0.3)
    n = len(calls)
    await asyncio.sleep(1)
    check("its page away: it does not look", len(calls) == n, (n, len(calls)))
    await back(user.client, was)
    check("…back: it looks again", await until(lambda: len(calls) > n))
  from test_pages import simulate
  simulate(core, scenario)


def test_no_poll_while_the_tab_does_not_answer(check, core):
  """What runs by itself (a poll, a follow, Watch) only while the tab's connection is there and ready"""
  from types import SimpleNamespace as NS
  from slurp.web import files
  panel = NS(view=NS(core=core), uid=21)
  lab = ClusterState("lab", "lab")
  core.clusters[21] = lab
  states = []
  for connection in (None, NS(ready=False), NS(ready=True)):
    lab.connection = connection
    states.append(files.ready(panel))
  core.clusters[22] = ClusterState("Local")
  check("none, reconnecting or closed: no; ready: yes; this machine: yes", states == [False, False, True]
        and files.ready(NS(view=NS(core=core), uid=22)), states)


def test_right_after_a_reload(check, core, fast, monkeypatch, tmp_path):
  """The check that follows a Reload reads the file once more, on a slow cluster for seconds. What Reload read counts meanwhile: that it
  is not all of the file (Edit took it for all, and Save cut the file there), and its time (Save asked about a change that was none)"""
  local_tab(core)
  path = tmp_path / "job.sh"
  path.write_text(SCRIPT + "# filler filler filler filler filler filler\n" * 30_000)
  real, reads = sv.read_shown, []
  monkeypatch.setattr(sv, "read_shown", lambda p: (reads.append(1), time.sleep(1.5 if len(reads) == 2 else 0), real(p))[2])
  monkeypatch.setattr(sv, "POLL", 60) # (it would have the file read once more)
  async def scenario(user, server):
    await user.open("/")
    await see(user, "Jobs")
    panel = the_panel()
    panel.open_path(str(path))
    await until(lambda: view_of(panel, path) is not None and view_of(panel, path).first_shown)
    v = view_of(panel, path)
    async def reload():
      reads.clear()
      user.notify.messages.clear()
      click(user, "Reload")
      return await until(lambda: "reloaded job.sh" in user.notify.messages) and not v.first_shown
    ok = await reload()
    click(user, "Edit")
    check("a script that is not shown whole: Edit is refused, as before", ok and not v.editing
          and user.notify.messages[-1].startswith("job.sh cannot be edited here: it is longer than 1 MB"), user.notify.messages)
    path.write_text(SCRIPT)
    await reload()
    await until(lambda: v.editor.value == SCRIPT and v.first_shown)
    ok = await reload()
    click(user, "Edit")
    v.editor.value = SCRIPT + "# mine\n"
    click(user, "Save")
    done = await until(lambda: "saved job.sh" in user.notify.messages)
    check("one that nobody changed: Save writes it, without a question", ok and done and path.read_text() == SCRIPT + "# mine\n", (user.notify.messages, path.read_text()))
  from test_pages import simulate
  simulate(core, scenario)

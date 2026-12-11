"""A job's Progress in the web UI (NiceGUI's simulated browser), as the TUI's job window has it: its bar, its line
with the estimates, its age, read again while the job runs; Progress file… (the file picker, which says what the file
clicked would give), Use stdout, ?; where a job that
ended got to; for an array task, the other tasks' files guessed. The reads run with the job's tab's connection, the
file chosen is kept for the job of the tab through the core (fake_diagnostics: as the app's commands)."""
import re

import pytest

pytest.importorskip("nicegui")

from slurp.cluster import jobs  # noqa: E402
from nicekit import emit  # noqa: E402
from test_diagnostics import a_job, a_tab, buttons, dialogs, forget, labels, open_job, press, shown, stand_in_details, until  # noqa: E402


def picker(user):
  """The file picker's table (the one open)"""
  from nicegui import ui
  return [t for d in dialogs(user) for t in d.descendants() if isinstance(t, ui.table)][-1]


async def pick(user, name):
  """In the file picker: a click on the file (under the cursor: its end, what it would give), then Choose"""
  table = picker(user)
  await until(lambda: name in [r["key"] for r in table.rows])
  emit(table, "rowClick", [{}, {"key": name}, 0])
  press(user, "Choose")


def test_the_progress(check, core, monkeypatch, tmp_path):
  from slurp import jobprogress
  forget("9001")
  monkeypatch.setattr(jobprogress, "PROGRESS_EVERY", 1) # (10 s in use)
  out = tmp_path / "slurm-9001.out"
  out.write_text("".join(f"step {k}/10 done\n" for k in range(1, 4)))
  loads = stand_in_details(monkeypatch)
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = a_tab(a_job("9001", workdir=str(tmp_path), stdout=str(out)))
  async def scenario(user, server):
    from nicegui import ui
    await open_job(user, "9001")
    ok = await until(lambda: any(t.startswith("3/10 (30%): step 3/10 done") for t in labels(user)))
    line = lambda: next((t for t in labels(user) if re.match(r"\d+/\d+ \(", t)), "")
    bar = user.find(ui.linear_progress).elements.pop()
    check("a running job: its progress from its output, the estimate, the file; the bar", ok and "on same pace (since the start" in line()
          and f"from {out}" in line() and bar.value == pytest.approx(0.3) and "30%" in labels(user), (line(), bar.value))
    check("…Progress file… (not Use stdout: none chosen)", shown(buttons(user, "Progress file…")[0]) and not shown(buttons(user, "Use stdout")[0]))
    with out.open("a") as f:
      f.write("step 5/10 done\n")
    ok = await until(lambda: line().startswith("5/10 (50%)"))
    age = next((t for t in labels(user) if t.startswith("updated every")), "")
    check("read again by itself while the job runs; when, counting up", ok and age.startswith("updated every 1 s, last") and age.endswith("s ago"),
          (line(), age))
    log = tmp_path / "progress.log"
    log.write_text("".join(f"iteration {k}/100\n" for k in (10, 20, 40)))
    press(user, "Progress file…")
    await user.should_see("The progress file of job 9001: the file its progress (n/N or M%) is read from")
    table = picker(user)
    ok = await until(lambda: sorted(r["key"] for r in table.rows) == ["..", "progress.log", "slurm-9001.out"])
    check("Progress file…: the file picker, in the directory of the output", ok, table.rows)
    emit(table, "rowClick", [{}, {"key": "progress.log"}, 0])
    ok = await until(lambda: any(t.startswith("progress found: ") for t in labels(user)))
    said = [t for t in ("progress found: ", "40/100", "  (3 lines with progress in its end)") if t in labels(user)]
    check("…a file clicked: what it would give (the TUI's preview), its end", ok and len(said) == 3
          and "iteration 10/100\niteration 20/100\niteration 40/100" in labels(user), labels(user))
    press(user, "Choose")
    ok = await until(lambda: "40/100" in line())
    check("chosen: kept for the job of the tab (the app's command), read at once (loaded again), said so",
          ok and ("set_progress_file", 10, "9001", str(log)) in core.calls and jobs.PROGRESS[("Local", "9001")]["file"] == str(log)
          and len(loads) == 2 and user.notify.contains(f"progress of job 9001 from {log}") and "(chosen for this job)" in line(), (core.calls, line()))
    check("…Use stdout then", shown(buttons(user, "Use stdout")[0]))
    press(user, "Use stdout")
    ok = await until(lambda: line().startswith("5/10"))
    check("Use stdout: the output again", ok and ("set_progress_file", 10, "9001", None) in core.calls and not shown(buttons(user, "Use stdout")[0]))
    press(user, "help")
    help_text = [m.content for m in user.find(ui.markdown).elements if "# Progress of a job" in m.content]
    check("?: what the progress is, what it needs, how the estimates are made; the web's controls, no keys",
          help_text and "What it needs" in help_text[0] and "the last 64 KiB" in help_text[0] and "On current pace" in help_text[0]
          and "which shows the end of the file clicked" in help_text[0] and "**Options** (☰ Menu → Options, *Progress*)" in help_text[0] and "F3" not in help_text[0]
          and "job window" not in help_text[0], help_text)
  from test_pages import simulate
  simulate(core, scenario)


def test_the_progress_of_an_ended_job_and_an_array(check, core, monkeypatch, tmp_path):
  forget("9009", "100_1", "100_2", "100_3")
  out = tmp_path / "slurm-9009.out"
  out.write_text("".join(f"step {k}/100 done\n" for k in range(1, 29)))
  stand_in_details(monkeypatch)
  for name in ("train_task1.log", "train_task2.log", "other.log"):
    (tmp_path / name).write_text("epoch 3\nvalidation 62.5% done\n")
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = a_tab(a_job("9009", "FAILED", workdir=str(tmp_path), stdout=str(out), queued=False),
                            a_job("100_1", workdir=str(tmp_path)), a_job("100_2", workdir=str(tmp_path)), a_job("100_3", "PENDING", workdir=str(tmp_path)))
  async def scenario(user, server):
    from nicegui import ui
    await open_job(user, "9009")
    line = lambda: next((t for t in labels(user) if "the job ended" in t or "62.5%" in t), "")
    ok = await until(lambda: "the job ended" in line())
    check("a job that ended: where its file got to, how it ended; the bar there", ok and "step 28/100 done" in line()
          and "the job ended FAILED (exit code 1:0) here" in line() and f"from {out}" in line()
          and user.find(ui.linear_progress).elements.pop().value == pytest.approx(0.28), line())
    check("…no age line (it is not read again)", not any(t.startswith("updated every") and shown(e) for e in user.find(ui.label).elements
                                                           for t in [e.text]))
    await open_job(user, "100_1", page=False)
    press(user, "Progress file…")
    await user.should_see("The progress file of job 100_1: the file its progress (n/N or M%) is read from")
    await pick(user, "other.log") # (its name has neither: no digits)
    ok = await until(lambda: user.notify.contains("neither the array index 1 nor the job id"))
    check("an array task's file whose name has not its index: the others cannot be guessed", ok and user.notify.contains(
      "the name of other.log has neither the array index 1 nor the job id: the progress files of the other tasks cannot be guessed"))
    press(user, "Progress file…")
    await until(lambda: len(dialogs(user)) == 1)
    await pick(user, "train_task1.log")
    ok = await until(lambda: user.notify.contains("array 100:"))
    check("…whose name has it: the pattern kept for the array (the app's command), the files of the other running tasks found",
          ok and any(c[0] == "set_array_pattern" and c[1:3] == (10, "100") for c in core.calls)
          and jobs.PROGRESS.get(("Local", "100_2"), {}).get("file") == str(tmp_path / "train_task2.log")
          and user.notify.contains("array 100: progress files found for 1 of 1 other running tasks (1 not running); the others are "
                                   "looked for again at every reload"), (core.calls, user.notify.messages))
  from test_pages import simulate
  simulate(core, scenario)

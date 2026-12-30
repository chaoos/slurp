"""The batch scripts of the job list, against the lab's fake Slurm on this machine: none with the list; those of the
user's jobs in sight, once; all of the user's when the list shows only problems; the list keeps its place meanwhile"""
import asyncio
import os

from slurp.cluster import jobs as J
from slurp.ui.app import Slurp

LAB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "e2e", "lab")


async def until(pilot, cond, t=20):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await pilot.pause(0.05)
  return False


def lab_slurm(tmp_path, monkeypatch):
  script = tmp_path / "fakeslurm.py"
  script.write_text(open(os.path.join(LAB, "fakeslurm.py")).read())
  script.chmod(0o755)
  (tmp_path / "fakebin").mkdir()
  for name in ("sacct", "sacctmgr", "scontrol", "squeue", "sinfo", "sstat"):
    os.symlink(script, tmp_path / "fakebin" / name)
  monkeypatch.setenv("PATH", f"{tmp_path / 'fakebin'}:/usr/bin:/bin")
  monkeypatch.setattr(J, "SCRIPTS", {})
  monkeypatch.setattr(J, "NO_SCRIPT", {})
  calls = tmp_path / "slurm_calls"
  return lambda: [line.split()[3] for line in calls.read_text().splitlines() if "write batch_script" in line] if calls.exists() else []


def cell(app, jid, key="cmd"):
  return str(app.main.query_one("#jobs").get_cell(jid, key))


def test_the_scripts_of_the_jobs_in_sight(check, monkeypatch, tmp_path):
  asked = lab_slurm(tmp_path, monkeypatch)
  async def main():
    app = Slurp()
    async with app.run_test(size=(200, 22)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None and app.cluster.jobs)
      app.show_view(None)
      table = app.main.query_one("#jobs")
      ok = await until(pilot, lambda: app.screen is app.main and table.row_count > 20 and not app.cluster.checking)
      check("the list is there, its own pending jobs below what is in sight", ok and table.get_row_index("9007") > table.size.height, table.row_count)
      await pilot.pause(2.5)
      check("no script was asked for", asked() == [], asked())
      check("the pending jobs: the sbatch line meanwhile", cell(app, "9005") == "sbatch job5.sh", cell(app, "9005"))
      check("known to be missing: the three pending ones", sorted(app.cluster.scriptless) == ["9005", "9006", "9007"], app.cluster.scriptless)
      cursor = table.cursor_row
      table.scroll_end(animate=False)
      ok = await until(pilot, lambda: cell(app, "9005").startswith("srun"))
      check("scrolled there: their srun line", ok and cell(app, "9007") == "srun ./app --input in9007.dat", (cell(app, "9005"), cell(app, "9007")))
      check("each asked for once", sorted(asked()) == ["9005", "9006", "9007"], asked())
      check("the checks of the script", await until(pilot, lambda: "✖" in cell(app, "9005", "checks") or "⚠" in cell(app, "9005", "checks")), cell(app, "9005", "checks"))
      check("the list kept its place and its cursor", table.scroll_y > 0 and table.cursor_row == cursor, (table.scroll_y, table.cursor_row))
      app.action_reload()
      await until(pilot, lambda: app.cluster.loader is not None); await until(pilot, lambda: app.cluster.loader is None and not app.cluster.checking)
      await pilot.pause(1.5)
      check("a reload: still there, not asked for again", cell(app, "9005").startswith("srun") and len(asked()) == 3 and app.cluster.scriptless == {}, (cell(app, "9005"), asked()))
      check("…and its findings", any(f.rule.needs == "script" for f in app.cluster.jobs["9005"].checks), app.cluster.jobs["9005"].checks)
  asyncio.run(main())


def test_only_problems_asks_for_all(check, monkeypatch, tmp_path):
  asked = lab_slurm(tmp_path, monkeypatch)
  async def main():
    app = Slurp()
    async with app.run_test(size=(200, 22)) as pilot:
      await until(pilot, lambda: app.main is not None and app.cluster.loader is None and app.cluster.jobs)
      app.show_view(None)
      table = app.main.query_one("#jobs")
      await until(pilot, lambda: app.screen is app.main and table.row_count > 20 and not app.cluster.checking)
      check("nothing asked for yet", asked() == [], asked())
      app.job_filter = "in9006.dat"; app.populate()
      check("a filter by a command that is not here yet", table.row_count == 0, table.row_count)
      check("…finds it once the scripts came", await until(pilot, lambda: table.row_count == 1) and "9006" in table.rows, (table.row_count, asked()))
  asyncio.run(main())


def listed(app, jobs):
  """The list of these jobs, as a load leaves it"""
  cluster = app.cluster
  cluster.jobs = {job.jid: job for job in jobs}
  app.populate()
  cluster.scriptless = J.scriptless(jobs)


def waiting(jid, state="PENDING", **rec):
  r = dict.fromkeys(J.SACCT_FIELDS, "") | {"JobID": jid, "JobIDRaw": jid, "JobName": "run", "User": J.current_user(), "State": state, "NNodes": "1",
                                           "Elapsed": "00:00:00", "Timelimit": "01:00:00", "WorkDir": "/w", "SubmitLine": f"sbatch {jid}.sh"} | rec
  return J.Job(r, queued=state in ("PENDING", "RUNNING"), command=f"sbatch {jid}.sh")


def scripts_of(monkeypatch, scripts):
  """Slurm's answers -> what was asked for, fetch by fetch"""
  asked = []
  def fetch(jids):
    asked.append(list(jids))
    J.SCRIPTS.update({(J.tab_name(), J.script_id(jid)): scripts(J.script_id(jid)) for jid in jids})
  monkeypatch.setattr("slurp.ui.app.fetch_scripts", fetch)
  return asked


async def started(app, pilot):
  await until(pilot, lambda: app.main is not None and app.cluster.loader is None and app.cluster.jobs)
  app.show_view(None)
  await until(pilot, lambda: app.screen is app.main and not app.cluster.checking and app.cluster.script_worker is None)


def test_a_long_list_does_not_wait(check, monkeypatch, tmp_path):
  """The commands of the scripts that came: into their cells, without measuring the column for each (Textual does where the
  column would get narrower: a list of 22,000 rows stood still for 15 s for one screen of scripts)"""
  lab_slurm(tmp_path, monkeypatch)
  async def main():
    app = Slurp()
    async with app.run_test(size=(200, 22)) as pilot:
      await started(app, pilot)
      table = app.main.query_one("#jobs")
      jobs = [waiting(str(n)) for n in range(100, 700)]
      jobs[0].command = "x" * 60
      listed(app, jobs)
      await pilot.pause(0.3)
      app.cluster.scriptless = {}
      measured = []
      monkeypatch.setattr(type(table), "get_column", lambda self, key, real=type(table).get_column: (measured.append(key), real(self, key))[1])
      for n, job in enumerate(jobs[300:360]):
        job.command = f"srun ./a {n}"
      app.show_scripts(app.cluster, {job.jid for job in jobs[300:360]})
      await pilot.pause(0.3)
      check("60 commands: in their cells", cell(app, "459") == "srun ./a 59", cell(app, "459"))
      check("the column was not measured", measured == [], measured)
      jobs[300].command = "srun ./a " + "y" * 90
      app.show_scripts(app.cluster, {"400", "401"})
      await pilot.pause(0.3)
      check("one wider than all: the column has room for it", table.columns["cmd"].content_width == 99 and measured == [], (table.columns["cmd"].content_width, measured))
  asyncio.run(main())


def test_the_row_of_an_array(check, monkeypatch, tmp_path):
  lab_slurm(tmp_path, monkeypatch)
  scripts_of(monkeypatch, lambda jid: "#!/bin/bash\nsrun ./sim in_$SLURM_ARRAY_TASK_ID.dat\n")
  async def main():
    app = Slurp()
    async with app.run_test(size=(200, 22)) as pilot:
      await started(app, pilot)
      listed(app, [waiting("7_1", "CANCELLED"), *(waiting(f"7_{t}") for t in range(2, 9))]) # (sacct's rows come first)
      ok = await until(pilot, lambda: cell(app, "group|7").startswith("srun"), 5)
      now = cell(app, "group|7")
      app.populate()
      check("the command of the task it shows, as when the list is drawn anew", ok and now == cell(app, "group|7") == "srun ./sim in_8.dat", (now, cell(app, "group|7")))
  asyncio.run(main())


def test_many_fetches(check, monkeypatch, tmp_path):
  """More scripts than one fetch reads: the list is drawn when all are there (or every SCRIPTS_REDRAW s), and of two jobs that
  write the same file both are told, also when their scripts came one after the other"""
  lab_slurm(tmp_path, monkeypatch)
  asked = scripts_of(monkeypatch, lambda jid: "#!/bin/bash\nsrun ./sim > results.txt\n" if jid in ("101", "105") else "#!/bin/bash\nsrun ./sim\n")
  monkeypatch.setattr(Slurp, "SCRIPTS_AT_ONCE", 2)
  async def main():
    app = Slurp()
    async with app.run_test(size=(200, 22)) as pilot:
      await started(app, pilot)
      drawn = []
      app.job_filter = "sim"
      monkeypatch.setattr(app, "populate", lambda real=app.populate: (drawn.append(len(asked)), real())[1])
      listed(app, [waiting(str(n), JobName=str(n)) for n in range(100, 107)])
      drawn.clear()
      app.cluster.scripts_shown = J.time.monotonic()
      ok = await until(pilot, lambda: app.main.query_one("#jobs").row_count == 7, 15)
      check("all fetched, two at a time", ok and [len(a) for a in asked] == [2, 2, 2, 1], asked)
      check("drawn once, with all", drawn == [4], drawn)
      g05 = {jid: [f.evidence for f in job.checks or [] if f.rule.id == "G05"] for jid, job in app.cluster.jobs.items()}
      check("both jobs that write results.txt say so", {jid for jid, f in g05.items() if f} == {"101", "105"}, g05)
      app.job_filter = ""
  asyncio.run(main())


def test_none_while_the_list_is_checked(check, monkeypatch, tmp_path):
  """(that check would not know the script, and say so of the jobs that write the same files)"""
  lab_slurm(tmp_path, monkeypatch)
  asked = scripts_of(monkeypatch, lambda jid: "#!/bin/bash\nsrun ./sim\n")
  async def main():
    app = Slurp()
    async with app.run_test(size=(200, 22)) as pilot:
      await started(app, pilot)
      app.cluster.checking = object()
      listed(app, [waiting("100")])
      await pilot.pause(1.6)
      check("not yet", asked == [], asked)
      app.cluster.checking = False
      check("then", await until(pilot, lambda: cell(app, "100") == "srun ./sim", 5) and asked == [["100"]], asked)
  asyncio.run(main())


def test_scripts_nobody_waits_for_any_more(check, monkeypatch, tmp_path):
  """A browser with a filter asked for many, and closed while more were to come: the terminal shows those that came"""
  lab_slurm(tmp_path, monkeypatch)
  scripts_of(monkeypatch, lambda jid: "#!/bin/bash\nsrun ./sim\n")
  monkeypatch.setattr(Slurp, "SCRIPTS_AT_ONCE", 2)
  monkeypatch.setattr(Slurp, "SCRIPTS_REDRAW", 2)
  async def main():
    app = Slurp()
    async with app.run_test(size=(200, 22)) as pilot:
      await started(app, pilot)
      monkeypatch.setattr(app, "shown_scriptless", lambda: [])
      listed(app, [waiting(str(n)) for n in range(100, 107)])
      app.cluster.scripts_shown = J.time.monotonic()
      app.fetch_scripts(app.cluster, list(app.cluster.scriptless))
      await until(pilot, lambda: app.cluster.scripts_came)
      check("not at once: more could come", app.cluster.scripts_came == {"100", "101"} and cell(app, "100").startswith("sbatch"), app.cluster.scripts_came)
      check("a little later", await until(pilot, lambda: cell(app, "100") == "srun ./sim", 6) and app.cluster.scripts_came == set(), cell(app, "100"))
  asyncio.run(main())

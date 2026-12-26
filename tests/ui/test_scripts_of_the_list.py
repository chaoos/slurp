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

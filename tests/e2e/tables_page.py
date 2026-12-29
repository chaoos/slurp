"""The web UI over the web tests' stand-in for the app (tests/web/nicekit.py: no cluster, no holder), with long tables,
for test_web_tables.py: the tab Local with N jobs (an array, categories, long names and reasons; the batch scripts of
those in sight "come" a moment after they are asked for, with findings), an array of 400 tasks, transfers and
endpoints, a category's jobs, files in scratch; at /one a table alone, whose rows the test sends. python tables_page.py
PORT N, in XDG directories of its own"""
import asyncio
import os
import sys
import time
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "web"))

from nicegui import app, ui # noqa: E402

from categorykit import job # noqa: E402
from nicekit import FakeCore, TABS # noqa: E402
from slurp import storageview as SV # noqa: E402
from slurp.checks import engine, rules # noqa: E402
from slurp.cluster import categories as cat, details # noqa: E402
from slurp.cluster.jobs import JobProgress # noqa: E402
from slurp.state import ClusterState # noqa: E402
from slurp.transfer import endpoints as E # noqa: E402
from slurp.web import arrayview, job_checks, pages, theme # noqa: E402
from slurp.web.server import WebServer # noqa: E402

PORT, N = int(sys.argv[1]), int(sys.argv[2])
NOW = datetime.now().replace(microsecond=0)
ERROR, WARNING = (next(r for r in rules.RULES.values() if r.severity == severity) for severity in (engine.ERROR, engine.WARNING))
STATES = (("RUNNING", ""), ("PENDING", "Priority"), ("PENDING", "AssocGrpCPUMinutesLimit"), ("COMPLETED", ""), ("FAILED", ""), ("PENDING", "Resources"))


class Core(FakeCore):
  """The batch scripts come: a job's command, its findings"""
  asked = 0 # (how often scripts were asked for)
  async def fetch_scripts(self, uid, ids):
    cluster = self.cluster(uid)
    ids = [i for i in ids if i in cluster.scriptless]
    self.asked += 1
    for i in ids:
      cluster.scriptless.pop(i)
    await asyncio.sleep(1)
    for i in ids:
      for j in [cluster.jobs.get(i)] if i in cluster.jobs else [j for j in cluster.jobs.values() if j.jid.startswith(i + "_")]:
        j.command = f"srun ./app --input /scratch/me/data/in{j.jid}.dat --steps 1000 --checkpoint every-hour"
        j.checks = [engine.Finding(ERROR, "x")] + [engine.Finding(WARNING, "y")] * 3
    self.server.push(uid, "jobs")


def the_jobs():
  out = []
  for i in range(N):
    state, reason = STATES[i % len(STATES)]
    start = NOW - timedelta(minutes=i % 300)
    name = f"run{i:05d}" + ("_a_long_name_as_some_have_them_with_all_their_parameters" if i % 7 == 0 else "")
    j = job(str(1_000_000 + i), name, state, submit=(start - timedelta(hours=2)).isoformat(), end=start.isoformat(), nodes=str(1 + i % 16),
            elapsed="00:00:00" if state == "PENDING" else "01:10:00", queued=state in ("RUNNING", "PENDING"))
    j.reason, j.rec["Timelimit"], j.rec["JobIDRaw"] = reason, "1-00:00:00", j.jid
    if state == "PENDING":
      j.rec["State"] = "PENDING"
    j.command = "" if j.queued else f"srun ./app {i}"
    j.err = ("file", 3000 if state == "FAILED" else 0) if not j.queued else (None, 0)
    if state == "RUNNING":
      j.progress = JobProgress(i % 100, 100, "x", estimate={"recent": (1, time.time() + 5000 + i)} if i % 4 == 0 else {})
    out.append(j)
  for t in range(1, 41): # (an array: a row of its own)
    j = job(f"{1_000_000 + N}_{t}", "sweep", "RUNNING" if t < 9 else "PENDING", queued=True)
    j.err, j.reason = (None, 0), "" if t < 9 else "Priority"
    out.append(j)
  return out

def the_tasks(array_id):
  def task(t):
    state = "RUNNING" if t <= 30 else "COMPLETED" if t <= 330 else "FAILED" if t <= 340 else "PENDING"
    start = NOW - timedelta(hours=1, minutes=t)
    return {"state": state, "exit": "1:0" if state == "FAILED" else "0:0", "reason": "Priority" if state == "PENDING" else "",
            "submit": (start - timedelta(minutes=5)).isoformat(), "start": start.isoformat(),
            "end": "Unknown" if state in ("RUNNING", "PENDING") else (start + timedelta(minutes=20)).isoformat(),
            "elapsed": "00:20:00", "nodes": "1", "node": "nid000001" if state != "PENDING" else ""}
  return {"tasks": {t: task(t) for t in range(1, 401)}, "errors": []}

def the_details(j):
  step = {"NTasks": "8", "NNodes": "2", "Elapsed": "00:10:00", "ExitCode": "0:0", "MaxRSS": "2048M", "AveRSS": "1024M", "TRESUsageInMax": ""}
  j.steps = [dict(step, JobID=f"{j.jid}.{s}", JobName=name, State=state, SubmitLine=f"srun --cpu-bind=cores ./{name} --input in{s}.dat --steps 1000 --out /scratch/me/out")
             for s, (name, state) in enumerate((("batch", "RUNNING"), ("app", "RUNNING"), ("post", "COMPLETED"), ("check", "FAILED")))]
  return {"files": [], "sstat": {}, "nodes": [], "progress": None}

def the_files():
  now = time.time()
  files = [{"atime": now - (90 - i / 20) * 86400, "mtime": now - (95 - i / 20) * 86400, "size": 1000 * (i + 1),
            "path": f"/scratch/me/projects/ensemble/run{i:04d}/output/fields/temperature/step{i:06d}.nc"} for i in range(800)]
  return {"files": files, "total": (len(files), 10 ** 12), "by": "atime", "directory": "/scratch/me", "time": NOW, "error": "", "seconds": 3.0}


arrayview.array_overview = the_tasks
details.load_details = the_details
job_checks.ChecksSection.run = lambda self, asked=False: None # (a job's window: they ask the cluster, there is none)
core = Core([dict(TABS[0], in_tui=True)])
core.server = server = WebServer(core)
local = core.add_tab(10, ClusterState("Local"))
local.jobs = {j.jid: j for j in the_jobs()}
local.loaded, local.updated, local.since = True, NOW, NOW - timedelta(days=1)
store = local.categories = cat.Store("local")
some = [j for j in local.jobs.values() if "_" not in j.jid][1::3]
store.assign([j.jid for j in some], "project X/production runs", {j.jid: j.rec["JobName"] for j in some})
for j in local.jobs.values():
  j.category = store.category_of(j.jid)
core.sacct = {j.jid: [j] for j in some}
core.scratch_snap = {10: {"uid": 10, "directory": "/scratch/me", "by": "atime", "state": "done", "running": False, "touching": False, "seq": 1,
                          "status": (SV.LOOKING, ""), "own_status": (SV.LOOKING, ""), "aborted": None, "result": the_files()}}
for i in range(60):
  runs = [{"number": n + 1, "started": time.time() - 90000 * (5 - n), "ended": time.time() - 90000 * (5 - n) + 1744, "bytes": 1.2e9, "files": 340, "rate": 730e3,
           "result": "failed" if n == 1 else "done", "route": "relay", "runs_on": "slurp", "host": "login03", "message": "the connection broke" if n == 1 else "",
           "stats": {"files": 352, "transferred": 340, "created": 340, "total_size": 1.2e9, "to_transfer": 1.2e9, "literal": 1.2e9, "sent": 1.2e9, "received": 7000}} for n in range(3)]
  core.transfer(f"results of the ensemble {i}", local, None, state=("running", "paused", "done", "failed")[i % 4], runs=runs, runs_total=3,
                progress={"percent": 30.0 + i % 60, "rate": 12 * 2 ** 20, "eta": 125}, paths=[f"/scratch/me/projects/ensemble/run{i:04d}/output"], path="/home/me/results/of/the/ensemble")
for i in range(40):
  core.manager.endpoint_store.add(E.EndpointDef(f"b{i}", f"bucket {i}", "s3", {"provider": "Ceph", "endpoint": "https://s3.example.org", "region": "eu", "bucket": f"runs-{i}",
                                                                               "path": "/a"}, []))
pages.build(server)

@app.on_startup
async def goes_on():
  async def pump():
    while True:
      core.pump()
      await asyncio.sleep(0.5)
  app.pumping = asyncio.create_task(pump())

@app.get("/asked")
def asked():
  return core.asked

@app.get("/forget")
def forget():
  """No script is here, none was asked for"""
  core.asked = 0
  for j in local.jobs.values():
    if j.queued:
      j.command, j.checks = "", None
  local.scriptless = {j.jid.partition("_")[0]: j for j in local.jobs.values() if j.queued}
  server.push(10, "jobs")

@ui.page("/one")
def one(name: str):
  """A table with virtual scroll as slurp's, empty and out of sight: change() of its name"""
  ui.add_head_html(theme.head())
  with ui.element("div").classes("w-full") as shown:
    table = ui.table(columns=[{"name": "row", "label": "Row", "field": "row"}], rows=[], row_key="row", pagination={"rowsPerPage": 0}).classes("w-full") \
      .props('flat dense virtual-scroll hide-bottom table-style="max-height: 280px"')
    theme.row_height(table, 28)
  shown.set_visibility(False)
  app.ones[name] = shown, table

@app.get("/one/change")
def change(name: str, rows: int = None, shown: bool = None):
  if shown is not None: app.ones[name][0].set_visibility(shown)
  if rows is not None: app.ones[name][1].rows = [{"row": f"row {i}"} for i in range(rows)]

app.ones = {}
forget()
ui.run(host="127.0.0.1", port=PORT, show=False, reload=False, title="slurp",
       viewport="width=device-width, initial-scale=1, interactive-widget=resizes-content")

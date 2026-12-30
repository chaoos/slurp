"""The web UI over the fake core of its unit tests (tests/web/nicekit.py), in a process of its own, for the browser tests
of its views (test_web_views.py, test_web_pull.py): what they look like and do in a browser needs no cluster. On the tab Local: the jobs
7001 (running, with files) and 7002 (failed), the array 9600, a directory with a log, a script, Markdown files, an
HDF5 file and a core dump; on daint a long tree of categories; a transfer "long run".

python views_page.py PORT DIR: serves http://127.0.0.1:PORT/. A line on its stdin is a view to open in the page opened
last ("job 7001", "file notes.md", "guides"; VIEWS), its answer on stdout a line too ("ok", or what went wrong)."""
import asyncio
import os
import sys
import threading
import time
from datetime import datetime
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "web"), os.path.join(HERE, "..")]

LOG, SCRIPT = "train_model_on_many_nodes_2026-11-14.log", "submit_the_training.sh"
LINES = 4000 # (of the log)
DEEP = "sub/ensemble_of_the_second_production/beta_5.3" # (two directories in it, run_11 and run_12: their paths begin alike)
SCRIPT_TEXT = """#!/bin/bash
#SBATCH --job-name=training
#SBATCH --nodes=1
#SBATCH --mem=8
#SBATCH --time=01:00:00
#SBATCH --output=/a/directory/that/is/not/there/slurm-%j.out
module load gcc/13.2 openmpi
srun ./train --input data.h5 --epochs 100 --learning-rate 0.0003 --checkpoint every-10
"""
SCONTROL = """#!/bin/sh
[ "$1" = write ] && cat "$SLURP_VIEWS_SCRIPT" && exit 0
exit 1
"""


def make_files(folder):
  """The directory of job 7001, and a stand-in for Slurm's commands (the tab Local runs its own here) first on PATH"""
  from h5kit import h5_file
  work, tools = os.path.join(folder, "results_of_the_long_run"), os.path.join(folder, "bin")
  for run in ("run_11", "run_12"):
    os.makedirs(os.path.join(work, DEEP, run))
  os.makedirs(tools)
  def write(name, text):
    with open(os.path.join(work, name), "w") as f:
      f.write(text)
  write(LOG, "".join(f"step {k:>5}  loss {1 / k:.6f}  {'a long line of a log ' * (k % 7)}\n" for k in range(1, LINES + 1)))
  write(SCRIPT, SCRIPT_TEXT)
  write("notes.md", "# Run notes\n\nall **fine**\n\n## A table\n\n| step | energy | what was changed before it |\n|---|---|---|\n| 1 | 0.5 | nothing |\n\n"
        "| Partition | Max time | CPUs/node | Sockets × cores × threads | GPUs/node | Memory/node | Whole nodes |\n|---|---|---|---|---|---|---|\n"
        "| normal (default) | 1-00:00:00 | 128 | 2 × 64 × 1 | 4 | 250 GB | no |\n\n```\n"
        + "a wide line of code " * 8 + "\n```\n" + "".join(f"\n## Part {k}\n\n{'Words of this part, enough for a few lines on a phone. ' * 6}\n" for k in range(12)))
  write("plain.md", "no heading here, only words " * 30)
  for k in range(40):
    write(f"file{k:02}.dat", "x" * k * 100)
  for name in ("data.h5", "old.h5"):
    h5_file(os.path.join(work, name))
  with open(os.path.join(work, "core.4242"), "wb") as f:
    f.write(b"\x7fELF\2\1".ljust(16, b"\0") + (4).to_bytes(2, "little") + bytes(4078)) # (little endian, ET_CORE)
  for name in ("scontrol", "sacct", "squeue", "sinfo", "sstat", "sbatch", "srun", "sacctmgr"):
    with open(os.path.join(tools, name), "w") as f:
      f.write(SCONTROL if name == "scontrol" else "#!/bin/sh\nexit 1\n")
    os.chmod(os.path.join(tools, name), 0o755)
  os.environ["SLURP_VIEWS_SCRIPT"] = os.path.join(work, SCRIPT)
  os.environ["PATH"] = tools + os.pathsep + os.environ["PATH"]
  return work


def placement_lines(host):
  """What placement.sh says of a node with 128 CPUs, 4 NUMA domains, 4 tasks"""
  return [f"HOST={host}", *[f"CPU={k},{k},{k // 32}" for k in range(128)], *[f"GPU={k},0000:0{k},{k}" for k in range(4)],
          *[f"PROC=0|{k}|{100 + k}|train|{32 * k}-{32 * k + 31}|32|{' '.join(f'{c}:1' for c in range(32 * k, 32 * k + 32))}" for k in range(4)]]

def fake_core(work):
  """The fake core with its tabs and what they have -> (it, the transfers' ids)"""
  import h5kit
  import slurp.checks.placement as placement
  import slurp.web.arrayview as arrayview
  import test_connwindow
  import test_diagnostics
  import test_guides_page
  import test_page_arrayview
  import test_scratch_page
  from categorykit import with_categories
  from nicekit import TABS, FakeCore
  from slurp.cluster import details, jobs
  from slurp.cluster.details import Entry
  core = FakeCore(TABS)
  core.answers = threading.Event() # (a job's details, its diagnostics and a tab's facts have their answer once it is set: "held")
  core.answers.set()
  core.fails = False # ("fails": its diagnostics do)
  async def set_auto_refresh(on): # (as slurp's own: ui/webui.py)
    from slurp.config import update_config
    core.calls.append(("set_auto_refresh", on))
    update_config(auto_refresh=on)
  core.set_auto_refresh = set_auto_refresh
  local, daint, jureca = with_categories(core)
  core.facts[local.uid] = test_guides_page.facts() # (a uenv, no modules: the catalogue greys the module rules)
  daint.connection = test_connwindow.connection()
  for k in range(14):
    daint.categories.assign([str(8100 + k)], f"proj X/production/an ensemble with a long name {k:02}/beta 5.{k}", {str(8100 + k): f"e{k}"})
  now = datetime.now()
  tasks = {t: test_page_arrayview.task(t, now) for t in range(1, 151)}
  lab = test_page_arrayview.lab_tab(tasks)
  local.jobs, local.loaded, local.updated, local.categories = lab.jobs, True, now, lab.categories
  def array_overview(array_id):
    core.calls.append(("array_overview", array_id))
    return {"tasks": tasks, "limit": 30}
  arrayview.array_overview = array_overview
  core.scratch_snap[10] = test_scratch_page.snap(10, res=test_scratch_page.result())
  log, script = os.path.join(work, LOG), os.path.join(work, SCRIPT)
  running = test_diagnostics.a_job("7001", workdir=work, stdout=log)
  running.rec["JobName"], running.command = "train_the_large_model", "srun ./train --input data.h5 --epochs 100 --learning-rate 0.0003"
  local.jobs["7001"], local.jobs["7002"] = running, test_diagnostics.a_job("7002", "FAILED", workdir=work)
  def load_details(job):
    core.calls.append(("load_details", job.jid))
    core.answers.wait(30) # (in a worker)
    files = [Entry("stdout", log, path=log, exists=True, note="271.1 KiB, 3 min ago"), Entry("stderr", "goes to the stdout file"),
             Entry("script", script, path=script, exists=True, note="300 Bytes"),
             *[Entry("file", os.path.join(work, f"file{k:02}.dat"), path=os.path.join(work, f"file{k:02}.dat"), exists=True, note="1 KiB") for k in range(12)],
             Entry("sacct", "all accounting fields of the job and its steps", note="sacct -o ALL")]
    return {"files": files, "sstat": {}, "nodes": ["nid001", "nid002"] if job.running else [], "progress": jobs.JobProgress(37, 100, "37/100")}
  details.load_details = load_details
  watch = details.memory_watch("7001", running, tab="Local")
  watch["samples"][:] = [(time.time() - 60 * (30 - k), (2 + k % 5) * 2 ** 30, None, (3 + k % 3) * 2 ** 30, None) for k in range(30)]
  def runtime_diagnostics(job, node=None):
    core.calls.append(("runtime_diagnostics", job.jid))
    core.answers.wait(30)
    if core.fails:
      raise RuntimeError("the node does not answer")
    nodes = details.parse_memory_probe(test_diagnostics.PROBE)
    return {"nodes": nodes, "memory": details.memory_summary(job, nodes, {}), "node": node, "time": time.time()}
  details.runtime_diagnostics = runtime_diagnostics
  placement.probe = lambda job: placement.analyse({k: placement_lines(f"nid00{k + 1}") for k in range(2)})
  h5kit.Reader(core)
  opens = core.h5_open
  async def h5_open(uid, path, *a, **k): # (old.h5: as where slurp has no h5py)
    if not path.endswith("old.h5"):
      return await opens(uid, path, *a, **k)
    return {"fallback": "HDF5 \"old.h5\" {\n" + "".join(f"   DATASET \"d{n}\"\n" for n in range(100)) + "}\n", "note": h5kit.HV.FALLBACK_NOTE, "command": ["true"]}
  core.h5_open = h5_open
  facts = core.tab_facts
  async def tab_facts(*a, **k):
    await asyncio.to_thread(core.answers.wait, 30)
    return await facts(*a, **k)
  core.tab_facts = tab_facts
  reload = core.transfers_reload
  async def transfers_reload(*tids):
    core.calls.append(("transfers_reload", *tids))
    return await reload(*tids)
  core.transfers_reload = transfers_reload
  transfer = core.transfer("long run", daint, local, paths=["/data/run/with/a/long/path/of/many/parts", "/data/*.log"],
    runs=[{"number": 1, "started": time.time() - 900, "ended": time.time() - 835, "result": "done", "bytes": 10 * 2 ** 30, "files": 9}],
    progress={"bytes": 3 * 2 ** 30, "total": 10 * 2 ** 30, "files": 4, "files_total": 9, "history": [[time.time() - 60 + 2 * k, k * k * 2 ** 20] for k in range(20)]},
    log=[[time.time() - 10, "run started (relay, in slurp)"]])
  waiting = core.transfer("waits", jureca, local, paths=["/p/data"]) # (its tab is not connected)
  return core, {"": transfer.id, "waits": waiting.id}


def wizard(view):
  from nicegui import background_tasks
  from slurp.web.transferwizard import open_wizard
  background_tasks.create(open_wizard(view), name="wizard", context=view.client)

def connection(view, words):
  """daint, its connection as the terminal's footer would say it (cluster/remote.py: connection_status), beside what else is in
  the header of a page that came through a web link: its time, the links"""
  view.links.deadline, view.links.text = lambda: (5025, "w1", ""), lambda: "2 links, 1 session open"
  view.core.rows[1].update(status=words, status_login=words, level="good" if words.startswith("●") else "bad")
  view.show_cluster(11)
  view.update(view.core.tabs())
  view.links.refresh()

def job_list(view, state):
  """The job list of the tab Local while it loads ("loading"; "loading, waiting": for its connection), once the list is there and the
  jobs' files are read ("files"), without Slurm ("no Slurm"), as it is else ("")"""
  local = view.core.cluster(10)
  local.loader, local.listed, local.no_slurm = object() if state.startswith(("loading", "files")) else None, state == "files", state == "no Slurm"
  local.connection = SimpleNamespace(ready=False, state="connecting", error="") if state.endswith("waiting") else None
  local.load_started = time.monotonic()
  view.core.server.push(10, "jobs", None)

def overview(view, uid):
  """The load of a tab's overview has its answer (the fake core's runs until then)"""
  view.core.overview_done(int(uid), None)

def held(view, on):
  """A job's details, its diagnostics and a tab's facts have no answer from the cluster ("held"), until it gives them ("held no")"""
  if on == "no":
    view.core.answers.set()
  else:
    view.core.answers.clear()

def fails(view, on):
  """A job's diagnostics fail ("fails"), or no longer ("fails no")"""
  view.core.fails = on != "no"

def runs(view, tid):
  """The runs of a transfer, in its subtab"""
  view.show_transfers(tid).views[f"transfer {tid}"][2].show_mode("runs")

def asked(view, work):
  """What slurp's app was asked since the last time: its names, one a line, in the file "asked" beside the job's directory"""
  calls, view.core.calls[:] = list(view.core.calls), []
  with open(os.path.join(os.path.dirname(work), "asked"), "w") as f:
    f.write("\n".join(str(call[0]) for call in calls))

def views(work, transfers):
  """name -> what opens it: fn(view, the rest of the line)"""
  from slurp.web import catalogue, categories, guides, scratch
  from slurp.web.files import open_text
  local = lambda view: view.show_cluster(10)
  step = "".join(f"Field{k:02} the value of field {k}\n" for k in range(60))
  def output(view, name): # (a command's, run again by its button: what the file has by then)
    def run():
      with open(os.path.join(work, name)) as f:
        return f.read()
    open_text(local(view), f"output of {name}", f"output of {name}", run(), refresher=run)
  return {"jobs": lambda view, _: local(view).show_jobs(), "job": lambda view, jid: local(view).open_job(jid),
          "array": lambda view, _: local(view).open_array("9600"), "file": lambda view, name: local(view).open_path(os.path.join(work, name)),
          "step": lambda view, _: open_text(local(view), "7001 step 7001.0", "7001 · step 7001.0", step),
          "output": output, "guides": lambda view, name: guides.open_guides(local(view), *[name] * bool(name)),
          "catalogue": lambda view, rule: catalogue.open_catalogue(local(view), *[rule] * bool(rule)),
          "categories": lambda view, path: categories.open_categories(view.show_cluster(11), path), "daint": lambda view, _: view.show_cluster(11),
          "transfers": lambda view, name: view.show_transfers(name or "list"), "transfer": lambda view, name: view.show_transfers(transfers[name]),
          "wizard": lambda view, _: wizard(view), "connection": connection, "list": job_list, "overview": overview, "held": held, "fails": fails,
          "runs": lambda view, _: runs(view, transfers[""]), "scratch": lambda view, _: scratch.open_scratch(local(view)),
          "asked": lambda view, _: asked(view, work)}


async def serve(core, port):
  """The web UI (on its own thread and socket) at a port of this machine; the fake app goes on (core.pump)"""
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


async def open_view(known, line):
  """Open a view (a line: its name, what) in the page opened last, on the web UI's loop; the page counts it (window.opened) once it is drawn"""
  from nicegui import Client
  name, _, what = line.partition(" ")
  client = next(c for c in reversed(list(Client.instances.values())) if hasattr(c, "slurp_view") and c.has_socket_connection)
  with client:
    opened = known[name](client.slurp_view, what)
    if asyncio.iscoroutine(opened):
      await opened
  client.run_javascript("requestAnimationFrame(() => setTimeout(() => { window.opened = (window.opened ?? 0) + 1; }))")


async def main(port, folder):
  work = make_files(folder)
  core, transfers = fake_core(work)
  server = await serve(core, port)
  known = views(work, transfers)
  async def pumped():
    core.pump()
  def pump():
    while True:
      time.sleep(0.3)
      server.call(pumped(), 5)
  threading.Thread(target=pump, daemon=True).start()
  print("ok", flush=True)
  while line := (await asyncio.to_thread(sys.stdin.readline)).strip():
    try:
      await asyncio.to_thread(server.call, open_view(known, line), 20)
      print("ok", flush=True)
    except Exception as e:
      print(f"{type(e).__name__}: {e}", flush=True)
  os._exit(0) # (the test let go of its stdin)


if __name__ == "__main__":
  asyncio.run(main(int(sys.argv[1]), sys.argv[2]))

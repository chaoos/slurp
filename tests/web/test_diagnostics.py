"""A job's Diagnostics in the web UI (NiceGUI's simulated browser), as the TUI's job window has them: the memory row
and Query runtime diagnostics… (the node asked, the result read only, all nodes kept as a measurement), the shared
memory watch (its repeat for every view, its status, its plots), also after the job ended. The work runs with the job's
tab's connection, the shared state changes through the core (fake_diagnostics: as the app's commands); the lab's are
tests/e2e. The helpers here are also test_progress.py's and test_nodes.py's."""
import asyncio
import json
import os
import re
import time
from datetime import datetime

import pytest

from nicekit import emit

pytest.importorskip("nicegui")

from slurp.cluster import details, jobs, remote  # noqa: E402
from slurp.cluster.details import Entry  # noqa: E402
from slurp.cluster.jobs import Job  # noqa: E402
from slurp.state import ClusterState  # noqa: E402

PROBE = "\n".join(["== nid001", "NODE_KIB=527767304,401234567,350000000,40000000", "CGROUP_KIB=62914560,58720256,4194304",
                   "CPU_KIB=25165824", "CPU_PSS_KIB=17825792", "JOB_PIDS=100,101", "NODE_CPU=35,288",
                   "LOADAVG=101.5,99.0,80.2,104/2300", "JOB_CPU=20.50,72", "CGROUP_LIMIT_KIB=67108864", "MEM_EVENTS=2,40,0",
                   "PROC=100|1980.5|20971520|64|R|python|python train.py <epochs> & more"])


def a_job(jid, state="RUNNING", workdir="/w", stdout="", queued=None):
  rec = {"JobID": jid, "JobIDRaw": jid.replace("_", "00"), "JobName": "sim", "User": "me", "Account": "acct1", "Partition": "normal",
         "State": state, "NNodes": "2", "NodeList": "nid00[1-2]", "NTasks": "8", "Elapsed": "00:30:00", "Timelimit": "01:00:00",
         "Start": datetime.fromtimestamp(time.time() - 1800).isoformat(timespec="seconds"), "End": "Unknown",
         "Submit": "2026-11-16T09:59:00", "WorkDir": workdir, "StdOut": stdout, "StdErr": "", "SubmitLine": "sbatch job1.sh",
         "ExitCode": "0:0" if state in ("RUNNING", "COMPLETED") else "1:0"}
  queued = state in ("RUNNING", "PENDING") if queued is None else queued
  return Job(rec=rec, queued=queued, command="srun ./app", err=("file", 0))


def a_tab(*jobs_):
  cluster = ClusterState("Local") # (this machine: its work runs here, without a connection)
  cluster.jobs = {j.jid: j for j in jobs_}
  cluster.loaded, cluster.updated = True, datetime.now()
  return cluster


def stand_in_details(monkeypatch, nodes=("nid001", "nid002")):
  """load_details as the job window's load runs it: its progress read from the job's file (the core's), its nodes"""
  loads = []
  def load_details(job):
    loads.append(job.jid)
    progress = (jobs.record_progress(job, jobs.output_progress(jobs.progress_path(job), job=job)) if job.running
                else jobs.output_progress(jobs.progress_path(job)))
    return {"files": [Entry("stdout", job.stdout_path() or "", path=job.stdout_path(), exists=True)], "sstat": {},
            "nodes": list(nodes) if job.running else [], "progress": progress}
  monkeypatch.setattr(details, "load_details", load_details)
  return loads


def forget(*jids):
  """The shared state of earlier tests (the process keeps it, as slurp does) of these jobs"""
  for store in (details.MEMORY, jobs.PROGRESS):
    for key in [k for k in store if k[1] in jids]:
      del store[key]


async def open_job(user, jid, kind="job", page=True):
  """The job's view (page: the page opened first)"""
  from nicegui import ui
  if page:
    await user.open("/")
  table = [t for t in everything(user, ui.table) if any(c["name"] == "jobid" for c in t.columns)][0]
  emit(table, "rowClick", [{}, {"key": jid, "kind": kind}, 0]) # (a click on the job's row)


def shown(element):
  """Shown on the page: it and its ancestors visible, in no closed dialog"""
  from nicegui import ui
  return element.visible and all(a.visible and not (isinstance(a, ui.dialog) and not a.value) for a in element.ancestors())

def buttons(user, text):
  """The buttons of that label (an icon's button: its aria-label), also those hidden"""
  from nicegui import ui
  return sorted((b for b in everything(user, ui.button) if b.text == text or b.props.get("aria-label") == text), key=lambda b: b.id)

def press(user, text):
  """A click on the button of that label that is shown (the first one)"""
  found = [b for b in buttons(user, text) if shown(b)]
  assert found, f"no button {text}"
  emit(found[0], "click", {})

def labels(user, kind=None):
  from nicegui import ui
  return [e.text for e in user.find(kind or ui.label).elements]

def every_select(user):
  from nicegui import ui
  return [s for s in user.find(ui.select).elements if 300 in s.options][0]

def everything(user, kind):
  """The elements of that kind on the page, also those hidden (the simulated user finds the visible ones)"""
  return [e for e in user.client.elements.values() if isinstance(e, kind)]

def dialogs(user):
  """The dialogs open"""
  from nicegui import ui
  return [d for d in everything(user, ui.dialog) if d.value]


async def until(cond, t=5):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await asyncio.sleep(0.05)
  return cond()


def test_diagnostics_and_the_memory_watch(check, core, monkeypatch):
  forget("9001")
  stand_in_details(monkeypatch)
  measured = []
  def runtime_diagnostics(job, node=None):
    measured.append((node, remote.tab_name()))
    nodes = details.parse_memory_probe(PROBE)
    return {"nodes": nodes, "memory": details.memory_summary(job, nodes, {}), "node": node, "time": time.time()}
  monkeypatch.setattr(details, "runtime_diagnostics", runtime_diagnostics)
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = a_tab(a_job("9001"))
  async def scenario(user, server):
    from nicegui import ui
    await open_job(user, "9001")
    await user.should_see("Query runtime diagnostics…")
    ok = await until(lambda: ("memory_watch", 10, "9001") in core.calls and "0 measurements" in labels(user))
    w = details.MEMORY.get(("Local", "9001"))
    check("a running job: Diagnostics, the query, the memory row, the job's watch from the app (no repeat)", ok and w is not None
          and "Diagnostics" in labels(user) and "CPU:" in labels(user) and every_select(user).value == 0, core.calls)
    every_select(user).set_value(300) # (every 5 min)
    ok = await until(lambda: any("next in 0:00" in t for t in labels(user)))
    check("a repeat chosen: through the app's command, for every view; the first query at once",
          ok and ("set_memory_every", 10, "9001", 300) in core.calls and w["every"] == 300, (core.calls, labels(user)))
    w["busy"] = True # (the app measures it)
    ok = await until(lambda: any("0 measurements · measuring …" in t for t in labels(user)))
    w["busy"], w["due"] = False, time.monotonic() + 299
    ok2 = await until(lambda: any("next in 4:5" in t for t in labels(user)))
    check("…while the app measures it: said; then the next one counted down", ok and ok2, labels(user))
    w["every"] = 0 # (the app stopped it: the job had ended, two queries measured nothing)
    ok = await until(lambda: every_select(user).value == 0)
    check("…the repeat as the app has it now (not only as it was when the job was opened)", ok and core.calls.count(("set_memory_every", 10, "9001", 0)) == 0)
    t0 = time.time() - 600
    w["samples"] += [(t0, 2 * 1024**3, None, None, None), (t0 + 300, 3 * 1024**3, None, None, None)]
    ok = await until(lambda: "2 measurements" in " ".join(labels(user)))
    charts = everything(user, ui.echart)
    cpu = next(c for c in charts if c.options["series"][0]["color"] == "#00838f")
    gpu = next(c for c in charts if c.options["series"][0]["color"] == "#7b1fa2")
    check("the plots: the measurements of the CPU memory over time, a step line from zero, in GiB",
          ok and cpu.options["series"][0]["data"] == [[t0 * 1000, 2.0], [(t0 + 300) * 1000, 3.0]] and cpu.options["series"][0]["step"] == "end"
          and cpu.options["yAxis"]["min"] == 0 and cpu.options["yAxis"]["name"] == "GiB" and cpu.visible, cpu.options)
    check("…beside it the latest (now), the smallest and the largest; the GPU: none measured", "3.0 GiB now\nmin 2.0 GiB\nmax 3.0 GiB" in labels(user)
          and not gpu.visible and "no measurements yet" in labels(user), labels(user))
    check("…the status: since when, the watch's file", any("2 measurements · since" in t and "file " in t for t in labels(user)), labels(user))
    press(user, "Query runtime diagnostics…")
    await user.should_see("Runtime diagnostics of job 9001: on which node?")
    radio = user.find(ui.radio).elements.pop()
    check("on which node: all of them (chosen), or one of the job's", list(radio.options.values()) == ["All nodes (2)", "nid001", "nid002"]
          and radio.value == "", radio.options)
    press(user, "Query")
    ok = await until(lambda: any("measured at" in t for t in labels(user)))
    texts = [h.content for h in user.find(ui.html).elements if "Memory" in h.content]
    check("the diagnostics, read only, measured with the tab's connection (this machine here), on all nodes",
          ok and measured == [(None, "Local")] and texts and "job (its cgroup, as Slurm counts it): 60.0 GiB of 64.0 GiB limit (94%)" in texts[0]
          and any(t.startswith("job 9001 on all 1 nodes · measured at") and t.endswith("· Again: measure again") for t in labels(user)), (measured, labels(user)))
    check("…what looks wrong stands out; the cluster's text is escaped", texts and 'class="text-red-8 text-weight-bold"' in texts[0]
          and "python train.py &lt;epochs&gt; &amp; more" in texts[0], texts)
    ok = await until(lambda: ("record_memory", 10, "9001") in core.calls and len(w["samples"]) == 3)
    check("all nodes: kept as a measurement of the watch (the app's), the memory row shows it", ok and any(
      t.startswith("60.0 GiB (the job's cgroup: what Slurm counts against --mem") for t in labels(user)), labels(user))
    press(user, "Query runtime diagnostics…")
    await user.should_see("Runtime diagnostics of job 9001: on which node?")
    user.find(ui.radio).elements.pop().set_value("nid002")
    press(user, "Query")
    ok = await until(lambda: len(measured) == 2)
    ok2 = await until(lambda: any(t.startswith("nid002: 60.0 GiB") for t in labels(user)))
    check("one node: measured there, in a dialog of its own; the memory row says which node; not kept",
          ok and ok2 and measured[-1] == ("nid002", "Local") and core.calls.count(("record_memory", 10, "9001")) == 1
          and "diagnostics 9001 nid002" in labels(user), measured)
    press(user, "Again")
    ok = await until(lambda: len(measured) == 3)
    check("Again: measured again", ok)
    status = lambda: sorted(t for t in labels(user) if re.match(r"job 9001 on .* measured at|measuring on|not measured", t)) # (of both dialogs)
    done = lambda: not any(t.startswith("measuring") for t in status())
    ok, was, failed = await until(done), status(), []
    with monkeypatch.context() as m:
      m.setattr(details, "runtime_diagnostics", lambda job, node=None: failed.append(node) or 1 / 0)
      press(user, "Again")
      ok = ok and await until(lambda: failed and done())
      check("…it failed: its place, which said \"measuring …\" for good, says when what is shown was measured", ok and len(was) == 2 and status() == was, (was, status()))
      press(user, "Query runtime diagnostics…")
      await user.should_see("Runtime diagnostics of job 9001: on which node?")
      user.find(ui.radio).elements.pop().set_value("nid001")
      press(user, "Query")
      ok = await until(lambda: "not measured" in status())
      check("…the first one fails: not measured", ok and failed[1:] == ["nid001"] and set(status()) == {*was, "not measured"}, status())
      shown = lambda: [h.content for h in user.find(ui.html).elements if "Memory" in h.content or "no diagnostics" in h.content]
      before = shown()
      m.setattr(details, "runtime_diagnostics", lambda job, node=None: failed.append(node) or {"error": "srun: error: Invalid job id"})
      press(user, "Again")
      ok = await until(lambda: len(failed) == 3 and done() and any("Invalid job id" in str(x) for x in user.notify.messages))
      check("…srun says why not, as an answer: said, what was measured stays", ok and set(status()) == {*was, "not measured"} and shown() == before, (status(), shown(), user.notify.messages))
    press(user, "Query runtime diagnostics…")
    await user.should_see("Runtime diagnostics of job 9001: on which node?")
    press(user, "Query")
    ok = await until(lambda: len(measured) == 4)
    views = [lab for lab in labels(user) if lab.startswith("diagnostics 9001")]
    check("all nodes again: its dialog again (one per job and node), measured again", ok and measured[-1] == (None, "Local")
          and sorted(views) == ["diagnostics 9001", "diagnostics 9001 nid001", "diagnostics 9001 nid002"], views)
  from test_pages import simulate
  simulate(core, scenario)


def test_the_last_query_of_a_job_that_ended(check, core, monkeypatch):
  forget("9008")
  stand_in_details(monkeypatch)
  path = os.path.join(details.memory_dir(), "Local-9008.csv")
  os.makedirs(os.path.dirname(path))
  t0 = time.time() - 7200
  with open(path, "w") as f:
    f.write("time,cpu_job_bytes,gpu_job_bytes,gpu_used_bytes,gpu_total_bytes\n")
    for i, v in enumerate((1, 2, 3)):
      f.write(f"{datetime.fromtimestamp(t0 + 60 * i).isoformat(timespec='seconds')},{v * 1024**3},,,\n")
  last = {"cpu_bytes": 3 * 1024**3, "cpu_source": "PSS", "cpu_partial": False, "cpu_pss": 3 * 1024**3, "cpu_rss": None, "nodes": [],
          "gpu_bytes": None, "gpu_partial": False, "gpu_errors": ["no nvidia-smi or rocm-smi on the node"], "gpus": [], "time": t0 + 120}
  with open(details.last_path(path), "w") as f:
    json.dump(last, f)
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = a_tab(a_job("9008", "COMPLETED", queued=False))
  async def scenario(user, server):
    await open_job(user, "9008")
    ok = await until(lambda: any(t.startswith("last measured ") for t in labels(user)))
    texts = labels(user)
    check("a job that ended: its last query, with its time; nothing to query", ok
          and any(t.startswith("last measured ") and "(the job's processes, PSS" in t for t in texts)
          and any(t.startswith("last measured ") and "unavailable (no nvidia-smi or rocm-smi on the node)" in t for t in texts)
          and not any(shown(b) for b in buttons(user, "Query runtime diagnostics…")), texts)
    check("…its measurements kept, plotted, the latest one last (not now)", "3.0 GiB last\nmin 1.0 GiB\nmax 3.0 GiB" in texts
          and any(t.startswith("3 measurements · since") for t in texts), texts)
  from test_pages import simulate
  simulate(core, scenario)

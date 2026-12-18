"""The app's side of the web UI for a job's diagnostics and progress (ui/webcore_diagnostics.py): a browser's memory
watch, its repeat and its measurements by hand, a job's progress file and an array's pattern are the shared ones of the
browser's tab, kept under that tab's name, as the TUI keeps them for it (also while the TUI shows another tab), and
changed on Textual's loop."""
import asyncio
import json
import os
import threading
import time

from slurp.cluster import details, jobs, remote
from slurp.cluster.jobs import Job
from slurp.config import load_config
from slurp.state import ClusterSession
from slurp.ui.webui import WebCore


class App:
  def __init__(self, clusters):
    self.clusters = clusters


class Connection: # (the TUI's active tab: its connection, as remote.ssh_connection has it)
  destination = "other"


def a_job(jid="9001"):
  rec = {"JobID": jid, "JobIDRaw": jid, "JobName": "sim", "State": "RUNNING", "NNodes": "2", "WorkDir": "/w"}
  return Job(rec=rec, queued=True)


def on_loops(core, scenario):
  """scenario() on a loop of its own (NiceGUI's), the commands on another one (Textual's, on its thread)"""
  textual = asyncio.new_event_loop()
  threading.Thread(target=textual.run_forever, daemon=True).start()
  core.loop = textual
  try:
    asyncio.run(scenario())
  finally:
    textual.call_soon_threadsafe(textual.stop)


def test_the_tabs_shared_state(check, monkeypatch):
  monkeypatch.setattr(remote, "ssh_connection", Connection()) # (the TUI shows another tab)
  lab, other = ClusterSession("lab", "lab"), ClusterSession("other", "other")
  core = WebCore(App([other, lab]))
  for key in [k for k in details.MEMORY if k[1] == "9001"]:
    del details.MEMORY[key]
  job = a_job()
  async def scenario():
    w = await core.memory_watch(lab.uid, "9001", job)
    check("the watch of the browser's tab (not of the TUI's): under its name, its file named after it",
          details.MEMORY.get(("lab", "9001")) is w and ("other", "9001") not in details.MEMORY
          and os.path.basename(w["file"]) == "lab-9001.csv" and w["job"] is job and w["every"] == 0, (list(details.MEMORY), w))
    check("…the one the app measures for that tab (its run_memory_watches finds the tab by that name)",
          next(c for c in core.app.clusters if (c.destination or "Local") == "lab") is lab)
    check("…the same watch for every view of the job", await core.memory_watch(lab.uid, "9001", job) is w)
    before = time.monotonic()
    await core.set_memory_every(lab.uid, "9001", 300)
    check("a repeat chosen: for every view, the first query at once", w["every"] == 300 and w["misses"] == 0 and before <= w["due"] <= time.monotonic())
    due = w["due"]
    await core.set_memory_every(lab.uid, "9001", 300)
    check("…the same one again changes nothing", w["due"] == due)
    result = {"cpu_bytes": 2 * 1024**3, "cpu_source": "PSS", "cpu_partial": False, "gpu_bytes": None, "gpu_errors": [], "gpus": []}
    await core.record_memory(lab.uid, "9001", result)
    rows = open(w["file"]).read().splitlines() if os.path.exists(w["file"]) else []
    check("a query by hand (the diagnostics of all nodes) kept as a measurement, written to the watch's file",
          len(w["samples"]) == 1 and w["samples"][0][1] == 2 * 1024**3 and w["last"]["cpu_bytes"] == 2 * 1024**3
          and rows[:1] == ["time,cpu_job_bytes,gpu_job_bytes,gpu_used_bytes,gpu_total_bytes"] and len(rows) == 2, rows)
    await core.set_progress_file(lab.uid, "9001", "/w/progress.log")
    check("a progress file chosen in a browser: the one of the job of its tab, kept in the config under the tab's name",
          jobs.PROGRESS[("lab", "9001")]["file"] == "/w/progress.log" and jobs.PROGRESS.get(("other", "9001"), {}).get("file") is None
          and load_config().get("progress_files") == {"lab|9001": "/w/progress.log"}, load_config().get("progress_files"))
    await core.set_progress_file(lab.uid, "9001", None)
    check("…Use stdout: none chosen any more", jobs.PROGRESS[("lab", "9001")]["file"] is None and not load_config().get("progress_files"))
    pattern = {"dir": "/w", "name": r"train_task\{task\}\.log"}
    await core.set_array_pattern(lab.uid, "100", pattern)
    check("the pattern of an array's files: the array of the browser's tab, kept in the config",
          jobs.ARRAY_PATTERNS.get(("lab", "100")) == pattern and ("other", "100") not in jobs.ARRAY_PATTERNS
          and json.dumps(load_config().get("array_progress_patterns")) == json.dumps({"lab|100": pattern}))
    gone = ClusterSession("gone", "gone")
    check("a tab that closed: nothing", await core.memory_watch(gone.uid, "9001", job) is None and ("gone", "9001") not in details.MEMORY)
  on_loops(core, scenario)

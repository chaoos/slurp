"""Run on the nodes in the web UI (NiceGUI's simulated browser), as the TUI's job window has it: the command, the node,
Run, the presets; the output read only, in this browser, in the pager (a subtab), with Run again and Watch (the TUI's
keys as buttons); with the job's tab's connection, not the TUI's tab."""
import asyncio
from datetime import datetime

import pytest

pytest.importorskip("nicegui")

from nicekit import back, disconnect  # noqa: E402
from slurp.cluster import details, remote  # noqa: E402
from slurp.state import ClusterState  # noqa: E402
from test_diagnostics import (a_job, buttons, everything, forget, labels, open_job, press, shown,  # noqa: E402
                              stand_in_details, until)


def test_run_on_the_nodes(check, core, monkeypatch):
  forget("9001", "9002")
  stand_in_details(monkeypatch)
  runs = []
  def run_on_nodes(job, cmd, node=None):
    runs.append((job.jid, cmd, node, remote.tab_name()))
    return f"$ {cmd}    ({node or 'all nodes'}, 10:00:00)\n\n== nid001\n\x1b[31mhi\x1b[0m {len(runs)}\nold\rnew\n"
  monkeypatch.setattr(details, "run_on_nodes", run_on_nodes)
  class Connection: # (a tab's connection; the TUI shows another tab)
    def __init__(self, destination):
      self.destination, self.ready = destination, True
  monkeypatch.setattr(remote, "ssh_connection", Connection("other"))
  daint = ClusterState("daint", "daint")
  daint.connection = Connection("daint")
  daint.jobs = {"9001": a_job("9001"), "9002": a_job("9002", "COMPLETED", queued=False)}
  daint.loaded, daint.updated = True, datetime.now()
  core.rows[1] = dict(core.rows[1], in_tui=True)
  core.clusters[11] = daint
  async def scenario(user, server):
    from nicegui import ui
    await open_job(user, "9001")
    await user.should_see("Run on the nodes of the job")
    ok = await until(lambda: any(list(s.options.values()) == ["all nodes", "nid001", "nid002"] for s in user.find(ui.select).elements))
    check("a running job: the command, the node (all nodes, or one of the job's once they loaded), Run, the presets",
          ok and all(buttons(user, name) for name in ("Run", "nvidia-smi", "GPU csv", "free", "top", "uptime", "ps")))
    press(user, "Run")
    check("no command: said", user.notify.contains("enter a command first") and not runs)
    cmd = [i for i in user.find(ui.input).elements if i.props.get("placeholder") == "command, e.g. nvidia-smi"][0]
    cmd.set_value("echo hi")
    press(user, "Run")
    from slurp.web.pager import Pager
    from transferkit import view_of
    panel = view_of(user).panels[11] # (this page's: an earlier test's page that showed tab 11 may be among all objects still)
    def output(key):
      entry = panel.views.get(f"text 9001 nodes {key}")
      return "\n".join(entry[2].lines) if entry and isinstance(entry[2], Pager) else ""
    ok = await until(lambda: output("None echo hi").startswith("$ echo hi"))
    text = output("None echo hi")
    check("Run: on all nodes, with the tab's connection (not the TUI's tab); said; its output read only in the pager, "
          "without the terminal's codes", ok and runs == [("9001", "echo hi", None, "daint")] and user.notify.contains("running 'echo hi' on all nodes ...")
          and "\nhi 1\nnew\n" in text and "\x1b" not in text and panel.views["text 9001 nodes None echo hi"][0].label == "9001 · echo hi @ all nodes",
          (runs, text))
    press(user, "Run again")
    ok = await until(lambda: "hi 2" in output("None echo hi"))
    check("Run again: the same command again", ok and runs[-1] == ("9001", "echo hi", None, "daint"))
    press(user, "Watch")
    check("Watch: again every 5 s, said", "watching every 5 s" in labels(user) and buttons(user, "Stop watching"))
    ok = await until(lambda: len(runs) >= 3, 8)
    check("…it runs again by itself", ok, runs)
    was, n = disconnect(user.client), len(runs)
    panel.views["text 9001 nodes None echo hi"][2].watched() # (its time is up)
    await asyncio.sleep(0.3)
    check("…not while its page is away", len(runs) == n, runs[n:])
    await back(user.client, was)
    panel.views["text 9001 nodes None echo hi"][2].watched()
    check("…it is back: again", await until(lambda: len(runs) > n, 3), runs)
    press(user, "Stop watching")
    check("…until it is stopped", "watching every 5 s" not in labels(user) and buttons(user, "Watch"))
    press(user, "Watch")
    panel.subtabs.set_value("job 9001")
    panel.show_subtab("job 9001")
    n = len(runs)
    await asyncio.sleep(6)
    check("…not while its subtab is not shown", len(runs) == n, runs[n:])
    panel.close_view("text 9001 nodes None echo hi")
    check("closed: gone", output("None echo hi") == "")
    node = [s for s in user.find(ui.select).elements if "nid002" in s.options][0]
    node.set_value("nid002")
    press(user, "free")
    ok = await until(lambda: output("nid002 free -h").startswith("$ free -h"))
    check("a preset: its command in the field, run on the node chosen", ok and cmd.value == "free -h" and runs[-1] == ("9001", "free -h", "nid002", "daint")
          and panel.views["text 9001 nodes nid002 free -h"][0].label == "9001 · free -h @ nid002", runs)
    await open_job(user, "9002", page=False)
    sections = lambda: [e for e in everything(user, ui.label) if e.text == "Run on the nodes of the job"]
    ok = await until(lambda: len(sections()) == 2)
    check("a job that ended: no Run on the nodes", ok and not any(shown(e) for e in sections()))
  from test_pages import simulate
  simulate(core, scenario)

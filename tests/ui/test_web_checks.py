"""The app's side of the Checks in the web UI (ui/webcore_checks.py): a browser's check of a job is shared on Textual's
loop as the TUI's job window shares its own (the job's findings, kept for its views, the TUI's windows of it and the
browsers told, the job lists told when it is their job); Mute changes the config there."""
import asyncio
import threading

from slurp import findings
from slurp.cluster.jobs import Job
from slurp.config import load_config, update_config
from slurp.state import ClusterSession
from slurp.ui.webui import WebCore


class WebUI:
  def __init__(self):
    self.published = []

  def publish(self, cluster, topic, data=None):
    self.published.append((cluster.uid, topic, data, threading.current_thread().name))


class App:
  def __init__(self, clusters):
    self.clusters, self.webui, self.changed = clusters, WebUI(), []

  def jobs_changed(self, cluster):
    self.changed.append(cluster.uid)


def test_a_check_shared_and_a_rule_muted(check, monkeypatch):
  monkeypatch.setattr(findings, "_kept", {})
  textual = asyncio.new_event_loop() # (Textual's loop, on a thread of its own here)
  thread = threading.Thread(target=textual.run_forever, name="textual", daemon=True)
  thread.start()
  tab = ClusterSession("daint", "daint")
  listed = Job(rec={"JobID": "9001"})
  tab.jobs = {"9001": listed}
  app = App([tab])
  core = WebCore(app)
  core.loop = textual
  heard = []
  end = findings.listen(tab.uid, "9001", lambda checked: heard.append((checked, threading.current_thread().name)))
  async def nicegui():
    checked = findings.Checked(["a finding"], None, True, by=7)
    await core.keep_checks(tab.uid, "9001", listed, checked)
    check("a browser's check: the job's findings, kept for the job's views", listed.checks == ["a finding"]
          and findings.kept(tab.uid, "9001") is checked)
    check("…on Textual's loop: the TUI's window of the job hears it, the browsers are told, the job lists too (their job)",
          heard == [(checked, "textual")] and app.webui.published == [(tab.uid, "checks", ("9001", checked), "textual")]
          and app.changed == [tab.uid], (heard, app.webui.published, app.changed))
    copy = Job(rec={"JobID": "9001"}) # (a job view's own copy, after its reload)
    await core.keep_checks(tab.uid, "9001", copy, findings.Checked([], None, by=7))
    check("…a copy of the job: not the job lists' (theirs is another)", copy.checks == [] and listed.checks == ["a finding"]
          and app.changed == [tab.uid], app.changed)
    update_config(checks_muted=["S07"])
    await core.mute_rule("R01")
    check("Mute: the rule into the config, with those muted before", load_config().get("checks_muted") == ["R01", "S07"],
          load_config().get("checks_muted"))
  try:
    asyncio.run(nicegui())
  finally:
    end()
    textual.call_soon_threadsafe(textual.stop)

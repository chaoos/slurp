"""The fake core's part for the Checks of a job: running them, Placement, Fixed copy, What changed (nicekit.FakeCore): the commands of ui/webcore_checks.py, recorded in self.calls"""


class FakeCheckCommands:
  async def keep_checks(self, uid, jid, job, checked):
    """As the app shares a check: the job's findings, kept for the job's views, the pages told (with self.server set,
    the test's WebServer)"""
    from slurp import findings
    self.calls.append(("keep_checks", uid, jid, checked))
    if job is not None:
      job.checks = checked.findings
    findings.keep(uid, jid, checked)
    server = getattr(self, "server", None)
    if server is not None:
      server.push(uid, "checks", (jid, checked))

  async def mute_rule(self, rule_id, by="", page=None):
    """Recorded only (the config stays: the rule is still found); the app's own, which writes it and tells every
    view: core.options_mute (fake_options.py)"""
    self.calls.append(("mute_rule", rule_id))

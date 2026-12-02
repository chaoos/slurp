"""The app's side of the web UI, for the Checks of a job: running them, Placement, Fixed copy, What changed: commands of
WebCore (ui/webui.py), each an async method that runs its work on Textual's loop through self.call(...) where it changes
the app's shared state.

A job's check is shared by its views (the TUI's job window, the browsers'): the latest one is kept (slurp/findings.py)
and handed to the views of the job open now: the TUI's job windows hear it there, the browsers get the tab's topic
"checks" with (the job's id, findings.Checked). Each view runs its own check on open and on Check, with the tab's
connection; the remote work of Placement, Fixed copy and What changed runs in the browser's workers (web/job_checks.py):
it changes nothing of the app's."""

from .. import findings


def share_checks(app, cluster, jid, job, checked):
  """(on Textual's loop) A check of a job of the tab by any view: its findings on the job (as the TUI's job window sets
  them: the job list shows them while it lists that job, and its browsers are told), the check kept for the job's
  views and handed to those open now"""
  if job is not None:
    job.checks = checked.findings
  findings.keep(cluster.uid, jid, checked)
  app.webui.publish(cluster, "checks", (jid, checked))
  if job is not None and cluster.jobs.get(jid) is job:
    app.jobs_changed(cluster)


class CheckCommands:
  """(a part of WebCore: self.app, self.call, self.on_tab, self.cluster are WebCore's)"""

  async def keep_checks(self, uid, jid, job, checked):
    """A browser's check of a job (each of its parts: the first, then with the environment): shared as the TUI's job
    window shares its own"""
    await self.call(self.on_tab, uid, lambda cluster: share_checks(self.app, cluster, jid, job, checked))

  async def mute_rule(self, rule_id, by="", page=None):
    """Mute … everywhere: the rule is not reported again ("checks_muted" in the config: one setting, the TUI's too);
    every view hears of it (webcore_options.py: options_mute; by: the page's web link, page: its client id, which says
    its own answer)"""
    await self.options_mute(rule_id, True, by, page)

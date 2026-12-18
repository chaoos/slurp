"""The app's side of the web UI, for cancelling a job or an array (and keeping why), the array view: commands of WebCore (ui/webui.py), each an async method that runs
its work on Textual's loop through self.call(...) where it changes the app's shared state."""

import asyncio
import concurrent.futures

from ..cancel import answer_note
from .workers import TextualScheduler


class ForBrowser(TextualScheduler):
  """The app, for a command of one browser: the results of its workers on Textual's loop, received by the app (what
  the command does is done also when the browser's view, or its page, is gone by then); what it says goes to that
  browser (tell(message, severity, title, seconds), called on Textual's loop), not to the TUI. The TUI's code that
  takes the app (keep_reason, change_categories) takes it in the app's place: the rest is the app's own."""
  def __init__(self, app, tell, title=""):
    super().__init__(app)
    self.tell, self.title = tell, title

  def __getattr__(self, name): # (the app's: offline, jobs_changed, main, call_later, populate, …)
    if name in ("app", "node") or name.startswith("__"):
      raise AttributeError(name)
    return getattr(self.app, name)

  def notify(self, message, *, title="", severity="information", timeout=None, markup=True):
    self.tell(message, severity, title or self.title, timeout) # (as the app's: every notification names its tab)

  def notify_error(self, tab, message):
    self.tell(message, "error", tab, 10)


class CancelCommands:
  """(a part of WebCore: self.app, self.call, self.on_tab, self.cluster are WebCore's)"""

  async def cancel(self, uid, plan, reason, tell, kept=None):
    """Cancel as planned (slurp/cancel.py: a job, a step, an array or its pending tasks) on the tab, with its connection, then
    keep why with the job (reason: None, not said), as the TUI does (ui/screens/cancel.py: cancel_and_keep), also when
    the browser's view or its page is gone by then. What it says goes to the browser (tell(message, severity, title,
    seconds), called on Textual's loop: it hands it over); kept() once why is kept. -> True (scancel answered 0), False
    (it answered another code), None (it did not run, or failed: told)"""
    from .screens.cancel import cancel_and_keep
    def start(cluster):
      if cluster.destination and cluster.connection is None: # (it would run on this machine)
        tell(f"not connected to {cluster.destination}", "warning", cluster.name, None)
        return None
      answer = concurrent.futures.Future()
      def answered(res):
        if res is not None:
          message, severity, seconds = answer_note(plan, res.returncode, res.stdout, res.stderr)
          tell(message, severity, cluster.name, seconds)
        answer.set_result(None if res is None else res.returncode == 0)
      cancel_and_keep(ForBrowser(self.app, tell, cluster.name), cluster, plan, reason, answered, kept)
      return answer
    answer = await self.call(self.on_tab, uid, start)
    return None if answer is None else await asyncio.wrap_future(answer)

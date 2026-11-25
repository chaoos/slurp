"""The fake core's part for cancelling a job or an array (and keeping why), the array view (nicekit.FakeCore): the commands of ui/webcore_cancel.py, recorded in self.calls"""


class FakeCancelCommands:
  cancel_code = 0 # what scancel answers (None: it did not run: the error is told)

  async def cancel(self, uid, plan, reason, tell, kept=None):
    """As the app's: says scancel's answer, keeps why in the tab's categories (if it has them), then kept()"""
    from slurp.cancel import answer_note
    self.calls.append(("cancel", uid, plan["args"], reason))
    cluster = self.clusters.get(uid)
    if self.cancel_code is None:
      tell(f"{plan['name'] or plan['group']} failed: not connected to the cluster", "error", "", 10)
      return None
    message, severity, seconds = answer_note(plan, self.cancel_code, "", "scancel: error: Invalid job id specified" if self.cancel_code else "")
    tell(message, severity, cluster.name if cluster is not None else "", seconds)
    if self.cancel_code == 0 and reason and cluster is not None and cluster.categories is not None:
      cluster.categories.cancel_reason(plan["id"], dict(reason, **({"what": plan["keep_what"]} if plan["keep_what"] else {})))
      if kept is not None:
        kept()
    return self.cancel_code == 0

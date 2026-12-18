"""A worker asked of a receiver whose app has ended: nothing starts, no error (the scheduler's submit gives None: the
TUI's, once its loop no longer runs)"""
from slurp.cluster import remote
from slurp.cluster.workers import Scheduler


class Ended(Scheduler):
  def submit(self, body, group, exclusive, name):
    return None
  def cancel_group(self, group):
    pass


def test_a_worker_of_an_ended_app(check):
  ran = []
  worker = remote.start_worker(Ended(), lambda: ran.append(1), "g", connection=None)
  check("none, nothing ran, no error", worker is None and not ran)

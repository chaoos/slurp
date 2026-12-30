"""The job list kept from the last run (slurp/cluster/jobcache.py) comes with its jobs' categories at once: a browser
may draw a tab the terminal has not drawn yet (the categories were assigned only when the terminal drew the list). And what
the tab has of them is kept when the cluster gives no answer, as are the changes made while it could not be reached, which
go before a newer one"""
import json
import threading
import time
from datetime import datetime

import pytest
from clusterkit import Cluster

from slurp.cluster import categories as cat, jobcache
from slurp.cluster.jobs import Job, SACCT_FIELDS
from slurp.cluster.remote import run_with
from slurp.cluster.workers import ThreadScheduler
from slurp.state import ClusterSession
from slurp.ui import app as ui_app
from slurp.ui.app import Slurp
from slurp.ui.screens.categories import change_categories


def test_kept_jobs_have_their_categories(check, tmp_path, monkeypatch):
  monkeypatch.setenv("HOME", str(tmp_path / "home"))
  for var in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME"):
    monkeypatch.setenv(var, str(tmp_path / var.lower()))
  def job(jid):
    rec = dict.fromkeys(SACCT_FIELDS, ""); rec.update(JobID=jid, JobIDRaw=jid, JobName=f"n{jid}", State="COMPLETED")
    return Job(rec)
  kept = ClusterSession("Local")
  kept.jobs = {j.jid: j for j in (job("100"), job("101"))}
  kept.updated, kept.since = datetime(2026, 11, 16, 9, 12), datetime(2026, 11, 15, 9, 12)
  kept.categories = cat.Store("default"); kept.categories.assign(["100"], "proj/prod")
  jobcache.save(kept)
  app = Slurp() # (not run: what a browser finds before the terminal has drawn anything)
  jobs = app.clusters[0].jobs
  check("the kept list, with each job's category", sorted(jobs) == ["100", "101"] and jobs["100"].category == "proj/prod"
        and jobs["101"].category == "", {j: getattr(x, "category", None) for j, x in jobs.items()})


class App(ThreadScheduler):
  """What the app's work on the categories of a tab needs of it"""
  offline, load_categories, write_pending_categories = Slurp.offline, Slurp.load_categories, Slurp.write_pending_categories
  load_worker, apply_category_rules = Slurp.load_worker, Slurp.apply_category_rules

  def __init__(self):
    super().__init__(deliver_inline=True)
    self.said, self.over = [], threading.Event() # (over: a change was made, or was not)

  def call_from_thread(self, fn, *args, **how):
    fn(*args, **how)

  def notify(self, message, **how):
    self.said.append(message)

  def notice(self, cluster, message, **how):
    self.said.append(message)

  def notify_error(self, tab, message):
    self.said.append(message)
    self.over.set()

  def jobs_changed(self, cluster):
    pass


def tab_of(home):
  tab = ClusterSession("daint", "daint")
  tab.connection, tab.slurm_cluster = Cluster(home), "daint"
  return App(), tab


def load(app, tab):
  return run_with(tab.connection, lambda: app.load_categories(tab))


def has_come(tab, n):
  """The last of n changes made shortly after each other waits for its turn (or has had it already)"""
  end = time.monotonic() + 2
  while len(cat._lines.get(("made", tab.uid), ())) < n and time.monotonic() < end:
    time.sleep(0.001)


def note(app, tab, jid, text):
  """A job's notes saved -> those of the cluster's file then"""
  app.over.clear()
  change_categories(app, tab, ["job_note", jid, text], lambda *_: app.over.set())
  assert app.over.wait(20)
  path = f"{tab.connection.home}/.config/slurp/categories.json"
  with open(path) as f:
    return json.load(f)["clusters"]["daint"].get("job_notes")


def test_a_load_without_an_answer(check, tmp_path):
  """That is not "there are no categories": a job's notes were shown empty then, and what one typed took the place of those in the file"""
  no_answer = (255, b"", b"no answer from daint within 60 s")
  app, tab = tab_of(tmp_path)
  tab.connection.down = no_answer
  read = load(app, tab)
  check("the first time: they are not read yet (its windows say so), and why is said", not read and tab.categories is None and len(app.said) == 1, (tab.categories, app.said))
  app, tab = tab_of(tmp_path)
  tab.categories = cat.Store("daint") # (none in the job list kept from the last run: there may be some by now)
  tab.connection.down = no_answer
  read = load(app, tab)
  check("said also where there were none the last time", not read and len(app.said) == 1, app.said)
  app, tab = tab_of(tmp_path)
  read = load(app, tab)
  check("(no categories yet: nothing to say)", read and tab.categories.to_data() == {"categories": [], "jobs": {}} and not app.said, app.said)
  note(app, tab, "5", "why this run matters")
  for _ in range(2):
    tab.connection.down = no_answer
    read = load(app, tab)
    check("the tab keeps those it had", not read and tab.categories.job_notes_of("5") == "why this run matters", tab.categories.to_data())
    check("and says why, once", len(app.said) == 1 and app.said[0].startswith("the categories cannot be read: cannot look at ")
          and app.said[0].endswith("no answer from daint within 60 s"), app.said)
  (tmp_path / ".config" / "slurp" / "categories.json").unlink()
  read = load(app, tab)
  check("(deleted by somebody: gone)", read and tab.categories.to_data() == {"categories": [], "jobs": {}} and len(app.said) == 1, (tab.categories.to_data(), app.said))
  note(app, tab, "5", "once more")
  tab.connection.down = no_answer
  load(app, tab)
  check("another time later: said again", len(app.said) == 2 and app.said[1] == app.said[0], app.said)


def test_the_job_list_waits_once(check, tmp_path, monkeypatch):
  """(for a home that hangs: a minute) The rules of the categories would ask for the same file again; they are applied by a later load"""
  app, tab = tab_of(tmp_path)
  load(app, tab)
  run_with(tab.connection, lambda: cat.change("daint", lambda store: store.set_rule({"id": "r1", "pattern": "ci-.*", "category": "ci"})))
  load(app, tab)
  rec = dict.fromkeys(SACCT_FIELDS, "") | {"JobID": "6001", "JobIDRaw": "6001", "JobName": "ci-1", "State": "PENDING"}
  for name, answer in (("get_current_worker", "this one"), ("command_exists", True), ("slurm_accounts", []), ("annotate", None), ("scriptless", {}),
                       ("load_jobs", [Job(rec)])):
    monkeypatch.setattr(ui_app, name, lambda *_, answer=answer, **__: answer)
  asked, listed, answers = [], [], tab.connection.request
  app.jobs_listed, app.jobs_loaded = lambda *_: listed.append(len(asked)), lambda *_: None
  def hangs(requests, *a, **k):
    asked.append(requests)
    return [(255, b"", b"no answer from daint within 60 s")] * len(requests)
  tab.connection.request = hangs
  run_with(tab.connection, lambda: app.load_worker(tab, None, "me"))
  check("the list is there after one look", listed == [1], (listed, asked))
  tab.connection.request = answers
  run_with(tab.connection, lambda: app.load_worker(tab, None, "me"))
  check("the next load applies the rule", tab.categories.category_of("6001") == "ci", tab.categories.to_data())


def test_a_cluster_that_does_not_say_its_name(check, tmp_path, monkeypatch):
  """Its categories are kept by it. Asked in a moment without an answer the cluster was taken for one named "default", for good: it seemed to have
  no categories, and a change went to those of "default" """
  (tmp_path / "bin").mkdir()
  scontrol, answer = tmp_path / "bin" / "scontrol", tmp_path / "answer"
  scontrol.write_text(f'#!/bin/sh\n. "{answer}"\n')
  scontrol.chmod(0o755)
  answer.write_text("echo 'slurm_load_ctl_conf error: Unable to contact slurm controller (connect failure)' >&2; exit 1")
  cat.write_all({}) # (no connection: this machine's file, not the cluster's)
  app, tab = tab_of(tmp_path)
  run_with(tab.connection, lambda: cat.change("daint", lambda store: store.add("proj")))
  tab.connection.first, tab.slurm_cluster = tmp_path / "bin", None
  load(app, tab)
  check("the controller does not answer: said, asked again", tab.slurm_cluster is None and app.said == [
    "the categories cannot be read: the cluster does not say its name: slurm_load_ctl_conf error: Unable to contact slurm controller (connect failure)"], (tab.slurm_cluster, app.said))
  written = note(app, tab, "5", "why")
  check("a change is not made", written is None and app.said[1:] == ["changing the categories failed: the cluster does not say its name: "
        "slurm_load_ctl_conf error: Unable to contact slurm controller (connect failure)"], (written, app.said))
  answer.write_text("echo 'Configuration data as of 2026-12-30T15:00:00'; echo 'ClusterName             = daint'")
  tab.connection.down = (255, b"", b"no answer from daint within 60 s")
  load(app, tab)
  check("(nor the connection)", tab.slurm_cluster is None and len(app.said) == 2, (tab.slurm_cluster, app.said))
  load(app, tab)
  check("it does: its categories", tab.slurm_cluster == "daint" and tab.categories.paths == {"proj"}, (tab.slurm_cluster, tab.categories.to_data()))
  for error in ("Zero Bytes were transmitted or received", "Socket timed out on send/recv operation", "Communication connection failure",
                "Protocol authentication error", "Slurm backup controller in standby mode"):
    answer.write_text(f"echo 'slurm_load_ctl_conf error: {error}' >&2; exit 1")
    with pytest.raises(OSError, match=error): # (nor its controller, in other words of Slurm's)
      run_with(tab.connection, cat.cluster_name)
  answer.write_text("echo 'scontrol: not here' >&2; exit 127")
  check("no Slurm there, or not on this machine: one name for all", run_with(tab.connection, cat.cluster_name) == "default" and here(monkeypatch, tmp_path) == "default")


def here(monkeypatch, tmp_path):
  """The name of this machine's cluster, where there is no scontrol"""
  monkeypatch.setenv("PATH", str(tmp_path / "nothing"))
  return cat.cluster_name()


def test_a_change_after_those_kept(check, tmp_path):
  """A change was kept as the cluster could not be reached. It is back, the next load is still to come, and one goes on with the same notes:
  the load wrote the older ones over them"""
  app, tab = tab_of(tmp_path)
  load(app, tab)
  tab.connection.ready = False
  change_categories(app, tab, ["job_note", "5", "line 1"], lambda *_: None)
  change_categories(app, tab, ["job_note", "6", "other"], lambda *_: None)
  tab.connection.ready = True
  check("(kept)", tab.pending_categories == [["job_note", "5", "line 1"], ["job_note", "6", "other"]], tab.pending_categories)
  written = note(app, tab, "5", "line 1\nline 2")
  check("those kept, then the newer one", written == {"5": "line 1\nline 2", "6": "other"} and not tab.pending_categories, (written, tab.pending_categories))
  check("said", app.said[-1] == "2 changes to the categories made while the cluster could not be reached: written to it now", app.said)
  load(app, tab)
  check("and so it stays", tab.categories.job_notes == {"5": "line 1\nline 2", "6": "other"}, tab.categories.job_notes)


@pytest.mark.parametrize("a_load_at_once", [False, True])
def test_one_kept_while_others_wait(check, tmp_path, a_load_at_once):
  """Two changes wait for an answer, the connection is given up, and a third one is kept: it is the newest. The second wrote all that was kept by its
  turn, and then itself"""
  app, tab = tab_of(tmp_path)
  load(app, tab)
  back, answers = threading.Event(), tab.connection.request
  tab.connection.request = lambda *a, **k: (back.wait(20), time.sleep(0.02), answers(*a, **k))[2]
  for n, text in enumerate(("first", "second"), 1):
    change_categories(app, tab, ["job_note", "5", text], lambda *_: None)
    has_come(tab, n)
  tab.connection.ready = False
  change_categories(app, tab, ["job_note", "5", "third"], lambda *_: None)
  tab.connection.ready = True
  check("(kept)", tab.pending_categories == [["job_note", "5", "third"]], tab.pending_categories)
  back.set()
  if a_load_at_once:
    load(app, tab)
  while app.running("categories"):
    time.sleep(0.005)
  load(app, tab)
  check("the third is the last one", tab.categories.job_notes == {"5": "third"} and not tab.pending_categories, (tab.categories.job_notes, tab.pending_categories))


def test_two_changes_shortly_after_each_other(check, tmp_path):
  """(three jobs into a category, then one of them into another) while what was kept is still being written: the second went ahead of the first now and then"""
  app, tab = tab_of(tmp_path)
  load(app, tab)
  answers = tab.connection.request
  tab.connection.request = lambda *a, **k: (time.sleep(0.03), answers(*a, **k))[1]
  went = []
  for _ in range(8):
    tab.pending_categories = [["add", "kept meanwhile"]]
    change_categories(app, tab, ["job_note", "5", "line 1"], lambda *_: None)
    has_come(tab, 1)
    went.append(note(app, tab, "5", "line 1\nline 2")["5"])
    while app.running("categories"):
      time.sleep(0.005)
    went.append(tab.categories.job_notes_of("5"))
  check("the second is the last one", set(went) == {"line 1\nline 2"}, went)

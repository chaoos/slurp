"""overviewview (neutral, both frontends): the overview's lines: what the cluster is, its health, the SSH session, Jobs
with its counts, the site's pack and pages; when its load is due; the terminal's and the web's words"""
import types

from slurp import overviewview as OV


def cluster(**kw):
  c = types.SimpleNamespace(name="lab", destination="lab", connection=None, no_slurm=False, overview={}, login_terminal=None,
                            loaded=False, jobs={})
  c.__dict__.update(kw)
  return c

def plain(parts):
  return "".join(t for t, _ in parts)


def test_about_and_health(check):
  info = {"failed": False, "slurm": "23.11.4", "nodes": 20, "partitions": [{"name": "normal*", "avail": "up"}, {"name": "debug", "avail": "up"}], "errors": [],
          "states": {"allocated": 20}, "flags": {}, "reservations": []}
  check("about: SSH, Slurm, nodes in partitions", OV.about(cluster(), info, {}) == "SSH lab · Slurm 23.11.4 · 20 nodes in 2 partitions (normal, debug)")
  check("…a local tab: the machine slurp runs on", OV.about(cluster(destination=""), None, {}) == "the machine slurp runs on")
  d = {}
  check("health: asking (with the terminal's spinner)", OV.health(cluster(), d, None, "⠋") == [("⠋ asking the cluster …", "yellow")]
        and OV.health(cluster(), d, None, web=True) == [("asking the cluster …", "yellow")])
  d = {"info": None, "info_at": 1}
  check("…no answer: the terminal's key, the web's button", plain(OV.health(cluster(), d, None)) == "the cluster did not answer (r asks again)"
        and plain(OV.health(cluster(), d, None, web=True)) == "the cluster did not answer (reload this view to ask again)")
  from slurp import clusterinfo as CI, hostinfo as H
  machine = CI.no_slurm_info(H.parse("OS Linux\nNCPU 4\nLOAD 0.40 0.30 0.20 1/100 1\nUSERS 2\n"))
  check("…no Slurm: the machine's health (hostinfo)", OV.health(cluster(no_slurm=True), {"info": machine}, machine)
        == [("● healthy: load 0.10 per CPU, 2 users", "bold green")], OV.health(cluster(no_slurm=True), {"info": machine}, machine))
  check("…healthy", OV.health(cluster(), {"info": info}, info) == [("● healthy: all 20 nodes usable", "bold green")])
  check("level", OV.level(info) == ("good", "all 20 nodes usable") and OV.level(None) == (None, ""))


def test_due_and_reachable(check):
  check("due: never asked, or older than STALE", OV.due({}) and OV.due({"info": {}, "info_at": 0}) and not OV.due({"info": {}, "info_at": 100}, now=100 + OV.STALE))
  ready = types.SimpleNamespace(ready=True)
  check("reachable: local, or a ready session", OV.reachable(cluster(destination="")) and OV.reachable(cluster(connection=ready))
        and not OV.reachable(cluster()))
  c = cluster(overview=None)
  check("data: the tab's dict", OV.data(c) == {} and c.overview == {})


def test_the_ssh_lines(check):
  check("idle: not connected, why", plain(OV.ssh("lab", "idle", False, [], [], "never connected")) == "Not connected to lab\nnever connected")
  check("connecting: the terminal's pane on the right, the web's below", plain(OV.ssh("lab", "connecting", False, [], [])).endswith("log in on the right")
        and plain(OV.ssh("lab", "connecting", False, [], [], web=True)).endswith("log in below"))
  said = ["@@@ WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED! @@@"]
  check("a changed host key, plainly", OV.host_key_changed(said) and "ssh-keygen -R" in plain(OV.ssh("lab", None, False, [("● SSH", "")], said)))
  check("…what ssh said last", plain(OV.ssh("lab", None, False, [], ["a", "b", "c"])) == "\nssh: b | c")
  check("…a local tab: nothing", OV.ssh("", None, True, [], []) == [])
  login = types.SimpleNamespace(state="new", ready=False, wanted=False)
  check("connect_state, needs_login: as the app's", OV.connect_state(cluster(connection=login), False) == "idle" and OV.needs_login(cluster())
        and OV.connect_state(cluster(destination=""), False) is None)


def test_jobs_and_the_site(check, monkeypatch, tmp_path):
  jobs = {i: types.SimpleNamespace(queued=True, running=i < 3) for i in range(5)}
  check("Jobs with its counts once loaded", OV.jobs_text(cluster()) == "Jobs" and OV.jobs_text(cluster(loaded=True, jobs=jobs)) == "Jobs · 3 running, 2 pending")
  pack = {"name": "CSCS Alps", "version": "2026.1", "_builtin": True, "status": "https://status.cscs.ch", "docs": "https://docs.cscs.ch/"}
  parts = OV.site(cluster(), pack)
  check("the site: the pack, its links as link parts", plain(parts).startswith("CSCS Alps · pack 2026.1") and ("status.cscs.ch", "link https://status.cscs.ch") in parts
        and ("docs.cscs.ch", "link https://docs.cscs.ch/") in parts, parts)
  check("tips: the terminal's key, not in the web's", OV.tip("jobs") == "the job list (j)" and OV.tip("jobs", web=True) == "the job list")

"""What both frontends show of a tab's connection window (slurp/connview.py): its title and level, the course of a
(re)connect in words, its rows, its buttons; what a page says in place of the terminal's keys and pane"""
import time
import types
from collections import deque
from datetime import datetime, timedelta

from slurp import connview as CV
from slurp.state import ClusterState


def connection(state="ready", **kw):
  now = time.monotonic()
  fields = dict(state=state, ready=state == "ready", wanted=True, error="", exit_code=None, user="me", hostname="daint01", home="/users/me",
                groups=["csstaff", "g1"], generation=2, started_at=datetime(2026, 12, 1, 10, 0, 0), ready_at=datetime.now() - timedelta(seconds=75),
                connecting_since=now - 12, bytes_sent=2048, bytes_received=4096, commands=7, pending=[], last_answer=now - 3, latencies=[0.012, 0.02],
                latency=0.012, proc=types.SimpleNamespace(pid=4711, poll=lambda: None), control_path="/tmp/slurp/cm-daint", argv=["ssh", "-M", "daint"],
                events=deque([(datetime(2026, 12, 1, 10, 0, 1), "connected as me@daint01"), (datetime(2026, 12, 1, 10, 5, 0), "the session ended")]),
                identity="me@daint01", responding=lambda: None)
  return types.SimpleNamespace(**{**fields, **kw})


def tab(state="ready", **kw):
  cluster = ClusterState("daint", "daint")
  cluster.connection = connection(state, **kw)
  return cluster


def texts(rows):
  return {label: None if parts is None else CV.plain(parts) for label, parts in rows}


def test_title_and_buttons(check):
  parts, level = CV.title(tab())
  check("the title: the tab, its destination, its health", CV.plain(parts) == "Connection of the tab daint · ssh daint · ● healthy" and level == "good"
        and parts[1][1] == "bold green", parts)
  parts, level = CV.title(ClusterState("Local"))
  check("the local tab", CV.plain(parts) == "Connection of the tab Local · ● local" and level == "good")
  check("a lost one: bad", CV.title(tab("broken"))[1] == "bad" and CV.title(tab("connecting"))[1] == "warn")
  check("a tab of a cluster without a session at all (nobody showed it yet): not connected, not \"local\"",
        CV.title(ClusterState("daint", "daint")) == ([("Connection of the tab daint · ssh daint", ""), (" · ● not connected", "bold yellow")], "warn"))
  check("the buttons: Check…, Reconnect and Disconnect for a tab of a cluster only", CV.buttons(tab()) == {"check": True, "reconnect": True, "disconnect": True}
        and not any(CV.buttons(ClusterState("Local")).values()))
  check("Reconnect's tooltip names the key in the terminal only", CV.RECONNECT_TIP.endswith("(R)") and CV.web_words(CV.RECONNECT_TIP) == "end the session and log in again")


def test_the_course_of_a_connect(check, monkeypatch):
  monkeypatch.setattr("slurp.sites.status_page", lambda name, destination: "https://status.example.org" if name == "daint" else None)
  none = ClusterState("daint", "daint")
  check("no session", CV.status(none) == [("not connected", "dim")])
  said = CV.status(tab())
  check("connected: since when", len(said) == 1 and said[0][1] == "bold green" and said[0][0].startswith("connected since ") and said[0][0].endswith("(1 min 15 s)"), said)
  check("…no answer to the heartbeat", CV.status(tab(responding=lambda: 45.0))[0] == (
    f"connected, but no answer to the heartbeat for 45 s (given up after {CV.remote.PING_DEAD} s)", "bold red"))
  connecting = tab("connecting")
  connecting.attempts = 1
  check("connecting: for how long, which attempt", CV.status(connecting) == [("connecting for 12 s (attempt 1)", "bold yellow")], CV.status(connecting))
  connecting.login_terminal = types.SimpleNamespace(vt=types.SimpleNamespace(display=["Password:   ", "   "]))
  check("…its login printed something: it may wait for input; the terminal names its pane, a page the tab's login",
        CV.status(connecting)[1] == (" · the login may wait for input: answer it in the pane on the right (close this window)", "yellow")
        and CV.status(connecting, web=True)[1][0] == " · the login may wait for input: answer it in the tab's login (close this window)", CV.status(connecting))
  connecting.attempts = 2
  check("…a second attempt: the cluster may be down, its site's status page as a link", CV.status(connecting)[-3:] == [
    ("check its status page ", "yellow"), ("https://status.example.org", "link", "https://status.example.org"), (" (a click opens it)", "dim")], CV.status(connecting))
  check("closed", CV.status(tab("closed")) == [("disconnected (closed) · Reconnect logs in again", "bold")])
  broken = tab("broken", error="Connection refused", exit_code=255)
  broken.attempts, broken.broken_at = 2, time.monotonic() - 5
  said = CV.status(broken, delays=(0, 5, 15))
  check("failed: why, the next attempt counted down", said[0] == ("failed: Connection refused (ssh exit code 255)", "bold red")
        and said[1] in ((" · next attempt in 10 s", "red"), (" · next attempt in 9 s", "red")), said)
  broken.connection.wanted = False
  check("…not wanted: no next attempt", len([p for p in CV.status(broken) if "attempt" in p[0]]) == 0)
  other = ClusterState("other", "other")
  other.connection = connection("broken")
  check("no status page known: still the advice", CV.plain(CV.site_status(other)).endswith("check the status page of the site (its web pages, or the news of its support)"))


def test_rows(check):
  check("the local tab: one row", list(texts(CV.rows(ClusterState("Local")))) == ["Machine"] and "commands run directly, no SSH" in texts(CV.rows(ClusterState("Local")))["Machine"])
  cluster = tab()
  cluster.ssh, cluster.pre_login, cluster.pre_login_fallback, cluster.attempts = {"host": "daint", "user": "me"}, "sign", True, 0
  rows = CV.rows(cluster, None, None)
  t = texts(rows)
  check("the rows in their order, with the sections", [label for label, _ in rows] == [
    "Status", "SSH settings", "Before the login", "Logged in as", "Groups", "Session", "Destination", "Command channel", "Traffic", "Waiting", "Heartbeat",
    "SSH process", "Process", "Control socket", "Command", "TCP", "Events", "10:05:00", "10:00:01"], [label for label, _ in rows])
  check("…who, the session, the settings", t["Logged in as"] == "me on daint01 (home /users/me)" and t["Groups"] == "csstaff, g1" and t["Session"] == "number 2, started 10:00:00"
        and t["SSH settings"].endswith(" daint") and t["Before the login"] == "sign  (runs in the login pane when a login without it fails)", t)
  check("…a page names the login's terminal", texts(CV.rows(cluster, None, None, web=True))["Before the login"] == "sign  (runs in the login's terminal when a login without it fails)")
  check("…ssh -G not asked yet, the TCP connection not yet", t["Destination"] == "daint …" and t["TCP"] == "…")
  check("…traffic, heartbeat, the process", t["Traffic"] == "2.0 kB sent, 4.1 kB received, 7 commands (all sessions)" and t["Waiting"].startswith("0 commands, last answer 3 s ago")
        and t["Heartbeat"].startswith("round trip 20 ms (average 16 ms, max 20 ms of 2), every ") and t["Process"] == "pid 4711, running"
        and t["Control socket"] == "/tmp/slurp/cm-daint" and t["Command"] == "ssh -M daint", t)
  check("…the events, the newest first, coloured", rows[-2] == ("10:05:00", [("the session ended", "red")]) and rows[-1] == ("10:00:01", [("connected as me@daint01", "green")]))
  conf = {"user": "me", "hostname": "daint.alps.cscs.ch", "port": "22", "proxyjump": "ela", "identityfile": "~/.ssh/id", "serveraliveinterval": "30",
          "serveralivecountmax": "3", "connecttimeout": "none"}
  tcp = [{"local": "10.0.0.2:5000", "peer": "148.187.1.1:22", "pid": 4711, "state": "ESTAB", "bytes_sent": 1000.0, "bytes_received": 3000.0, "rtt": 12.34,
          "retrans": 2.0, "lastrcv": 1500.0, "lastsnd": None}]
  t = texts(CV.rows(cluster, conf, tcp))
  check("ssh -G's answer and the TCP connection", t["Destination"] == "daint → me@daint.alps.cscs.ch:22" and t["Proxy jump"] == "ela" and t["Identity file"] == "~/.ssh/id"
        and t["Server alive"] == "every 30 s, gives up after 3 missed" and "Connect timeout" not in t
        and t["TCP"] == "10.0.0.2:5000 → 148.187.1.1:22 (ESTAB)\n1.0 kB sent, 3.0 kB received (the whole connection, shells included)\n"
        "rtt 12.3 ms, 2 retransmissions, last data received 1.5 s ago", t)
  check("no TCP connection found; nothing known of the destination: no row", texts(CV.rows(cluster, {}, []))["TCP"] == "no TCP connection of the ssh process found"
        and "Destination" not in texts(CV.rows(cluster, {}, [])))
  cluster.login_terminal = types.SimpleNamespace(vt=types.SimpleNamespace(display=["Enter passphrase:  ", "", "  "]))
  rows = CV.rows(cluster, {}, [])
  check("the login's last lines", ("Login output", None) in rows and ("", [("Enter passphrase:", "")]) in rows)
  none = ClusterState("daint", "daint")
  check("a tab without a session: its status and destination only", [label for label, _ in CV.rows(none, {}, None)] == ["Status"])


def test_who_is_told(check):
  check("Reconnect and Disconnect, with who asked", CV.reconnect_notice("daint", "w1") == (
    "daint: reconnect asked from a browser (through web link w1): its session ends, it logs in again", "information", 6)
        and CV.disconnect_notice("daint") == ("daint: disconnected in slurp's terminal: it stays so until Connect or Reconnect", "information", 6))
  check("how long ago", [CV.ago(s) for s in (None, 5, 75, 3700)] == ["-", "5 s", "1 min 15 s", "1 h 1 min"])

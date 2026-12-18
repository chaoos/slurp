# The overview

Every tab has its **overview** as its first subtab, always there (it has no ✕): a tab shows it at the start, and when
its other subtabs close; **Overview** at the left of the subtabs shows it any time. In its
middle, a few lines about the cluster and the ways on.

![The overview of a cluster: what it is, its health, the SSH session, and Jobs, Quota, Health](../images/overview.svg)

- **The cluster** in a line: the site (when a [rule pack](checks.md) knows it), how slurp reaches it (SSH, or the
  machine slurp runs on), the Slurm version, its nodes and partitions.
- **Its health**: healthy (green), degraded (yellow) or unhealthy (red), and why: nodes down, drained or in
  maintenance, a maintenance soon. Where there is no Slurm (an ordinary Linux or macOS machine, the local tab), the
  health of the machine itself: its load per CPU, the memory available, how busy the CPUs are, the pressure (Linux
  PSI), how full `/` and `/tmp` are.
- **The SSH session**, as the status at the bottom right shows it: who you are logged in as and the round trip.
- **Transfers** from or to the tab that run, wait or are scheduled, how far they are (a click: the
  [Transfers](transfers.md) tab).
- **Jobs** opens the [job list](job-list.md) as a subtab (`j`); its label says how many of your jobs run and wait.
  Where there is no Slurm, *No Slurm available* stands there instead.
- **Quota** (`Q`) and **Health** (`C`: health with the reasons, reservations, occupancy, partitions, node
  topology, and **This login node**: the machine you are logged in to) open as windows over the overview (`Esc`
  closes them). Without Slurm, Health shows **This machine** only.

The state of a machine comes from what every Linux and macOS has, in one round trip (nothing installed, nothing as
root): the load (1, 5, 15 minutes) and per CPU, the CPUs' use over a second (user, system, iowait, steal), the
memory and swap, the pressure (Linux PSI: the share of time something waited for CPU, memory or I/O), your limits
(cgroup v2, where the site sets them), how many users are logged in and how many processes run (counts only, no
names), the busiest processes, and how full `/`, `/tmp` and `/var/tmp` are. It is degraded or unhealthy when:

| Measure | degraded from | unhealthy from |
|---|---|---|
| memory available | below 15 % | below 5 % |
| load (1 minute) per CPU | above 1.0 | above 2.0 |
| CPUs busy (user + system) | above 90 % | |
| iowait | above 20 % | |
| steal (a virtual machine's host takes it) | above 10 % | |
| memory pressure (PSI) | above 5 % | above 20 % |
| CPU pressure (PSI) | above 50 % | |
| I/O pressure (PSI) | above 30 % | |
| `/`, `/tmp` or `/var/tmp` full | 90 % | 98 % |
| swap used, while memory is low too | above 50 % | |
- For a known site, its status page and documentation (a click opens them).

Not connected, the overview shows **Connect** in its middle, with what happened to the connection (never connected,
closed, lost and why); while logging in, the login is in the pane on the right. slurp does not log in by itself at the
start: a cluster tab waits for Connect (a tab added with `+` logs in right away). Connected, **Disconnect** ends the
session. While it connects or reconnects (the session does not answer yet), it is not shown as connected: no Jobs
and no health, the state of the login with what ssh printed last (a host key that changed is said plainly: ask the
site before you remove the old key), and **Abort** gives up the login (Connect tries again). Below it, for a tab of a cluster, **SSH settings…** shows how the tab logs in:
its destination, or its full SSH settings (host, user, port, jump hosts, identity
files, more options), the blocks of your `~/.ssh/config` that apply (with file and
line) and what ssh makes of it all (`ssh -G`), with **Check** (as when adding a
tab). **Save** changes the tab; the next login uses it (**Reconnect**).

The cluster is asked in the background when the overview is shown, and again after 5 minutes; `r` asks at once.
To have the job list open from the start: **Options** (`F3`), *At the start a tab shows*: its job list
(`"start_page": "jobs"` in the [settings](settings.md)).

The [web UI](../remote/web-ui.md#the-overview-and-jobs) has the overview too, as every tab's first subtab (with
buttons for the keys, **↻ Reload** for `r`), and Health and Quota as dialogs of the page; a tab of a page starts on
what *At the start a tab shows* says.

# The web UI

`W` (**This slurp in your browser**) and its web links open slurp as a **web page**: the same slurp as in the
terminal, with its tabs, their connections and their jobs, beside the terminal (both work at the same time), and in
any number of browsers, each with its own view. How a browser gets there (the links, the token, Cloudflare) is in
[One slurp, several views](web-access.md); the terminal page (slurp's terminal in the browser) stays at `/terminal`.

The web UI needs the Python package `nicegui` 4.1 or newer (`pip install "slurp-ui[web]"`). It has no keys of its
own: what a window of the terminal reaches by a key is a button, a checkbox or a link in its view there, and the ? of
each view says so ([Help](#help)). What of the transfers stays in the terminal is said under [Transfers](#transfers).
**Quitting slurp is only in the terminal**: a browser has no Quit (it would end slurp for every view, the links and
drives too, and the page itself).

A dialog that asks for something (Notes…, Categorize…, Cancel job's why, Restart, Run array, a progress file, where
a shell opens, which node, the transfer wizard, its path picker, an endpoint's form, the Globus login, the setup of
a link, Extend lifetime…, Revoke's and Disconnect's questions, the warning before a web link ends, Map a directory…,
the SSH form, its site chooser and Browse…, the question of ✕, New and Rename of a category and Delete's question, a
rule's form, Apply now… and Delete of a rule, Options, New job script, Interactive job, the question of a touch in Old
files in scratch, those of Remove and Another port in Open on a phone, the field to paste into a terminal) closes only
by its buttons or Esc, as the terminal's windows: a
click beside it leaves it open, with what you typed. One that only shows something (a file's end, a help, ids to copy,
an endpoint's window, a link's window, the list of links, the helper's setup, a tab's connection window, the rules of
the categories, Health, Quota, Open on a phone, About slurp, a newer slurp's) closes also by a click beside it. A dialog
with a login's terminal in it (the check of an SSH connection too) gives its keys to that login, Esc too: only its
buttons close it.

## Shared, and each browser's own

The tabs, their connections and logins, the job lists (one load per tab, for every view), the categories, notes and
the reasons kept for cancelling, a job's checks, the memory watch of a job, and the settings are slurp's: a change in
one browser shows in the others and in the terminal. Each browser has its own view of them: the tab it shows (a new
browser starts on the terminal's), the subtabs it opened, the job list's sort, filter, **Only problems**, marks,
**group arrays** and opened arrays, the category chosen in a categories window with its row chosen and its marks, and
its own shells. A tab's overview and Health (one load of the cluster's state for every view), and its search of old
files in scratch (one search, joined by every view that shows it) are slurp's too; Quota, an HDF5 file and the guides
are each the page's own. A reload of the page keeps the tabs, not the subtabs opened in it; its shells come back for a
while (Options: *Browser shells*).

Tabs and subtabs move with the mouse, as a browser's own: drag one along its row and drop it where it should go (Esc
while dragging leaves it where it was). The order is the browser's own: slurp's terminal and the other browsers keep
theirs, and a reload shows slurp's order again. **Transfers** in the header, a tab's **Overview**, and the Transfers
tab's **All transfers** and **Endpoints** stay first. A finger moves no tab: it swipes their row (a touch screen of any
size). The transfers and their endpoints are slurp's too; a browser's own are whether it shows the Transfers tab, the subtabs it opened there, the sort of the list and the row
chosen in it. The links and the tabs' drives are slurp's as well ([Links](#links)); a browser's own is only the row
chosen in their list.

Notifications go to the view that caused them; those nobody caused (an automatic reconnect, `connected to …`, the
logins and losses of a tab's shell and drive links, the rules of the categories, a drive's own events, the warnings
slurp's threads log) go to the terminal and to every browser that shows their tab. What a transfer says on its own (a
run ended: `done`, `failed: …`, `paused`), what a web link says (a login, its relay lost), what someone did to a link
(made, extended, a new password, revoked) and that a [phone](phone.md) was let in or removed go to the terminal and to
every browser, whatever it shows.

## A page that was away

A page loses its connection to slurp when its computer sleeps, the network changes, or a phone is locked or shows
another app. Back within 5 minutes it goes on where it was, with what was typed as the connection went. Later it is
loaded anew, by itself, as by a reload: slurp's tabs are there, but not the subtabs opened in it, nor what was typed in
forms, nor its shells, unless *Browser shells* in [Options](#options) keeps them for longer. With edits of a script that
are not saved it is not loaded anew: it shows them, each with **Copy**, and **Reload**. (A phone may throw a page away
that is not looked at, to save memory. Such a page is loaded anew however soon you are back: with its shells, but
without those edits. Save them before you leave it.)

While slurp does not answer, the page is dimmed and says so (*slurp not reachable · reconnecting…*). It takes no taps
and no clicks then, and what is typed into a shell is not done later either. Looked at again it connects at once: what
you tap in the first second or two is done if slurp answers by then, but nothing that you tap once the page is dimmed.
After a minute in view, or sooner if it was still loading, it says what may be wrong, with
**Reload**, and shows edits of a script that are not saved: they stay in the page until it is loaded anew. When slurp
answers again but has not kept the page, the page is loaded anew by itself: it was away for longer, or it is on
[a phone that is signed in](phone.md) and slurp was started again. A page whose web link ends says *Session ended.*. One
that was away then cannot be told, as the address of its link is gone too: after a minute in view it says that its link may
have ended. (Only at the address of a link on the same machine does slurp still answer, while another web link or a phone
needs it: there the page says *Session ended.* when it is back.) Edits of a script that are not saved are shown in each
case, as above. Quitting slurp ends all web links, and a new one has another address.

Nobody looks at a page that is away, so it asks the clusters nothing: its lists, job views, followed files and
**Watch** go on when it is back, with what is due at once. News that nobody on it asked for (a run that ended, a login
through a link) is left out once it was away for a minute; warnings and errors are shown when it is back.

A terminal that asks for a password in a dialog (the check of an SSH connection, your own login of a transfer) does not
wait for a page that is away: it ends after 15 seconds. The dialog says so when the page is back; **Again** starts it
once more.

## On a phone

On a narrow screen (a phone, upright or sideways, or a narrow window of any browser) the same page is laid out for it.
How a phone gets there and stays signed in is in [slurp on your phone](phone.md).

- **The header** has two rows: **☰**, the connection (whose it is, and under that how it is), the time a web link has
  left, and the links; under them the tabs and **+**, and while a login fails the link to the site's status page. A
  finger swipes the tabs and the subtabs; a tab has its **✕** once it is chosen. **Shell on the cluster**, **Open a
  directory…** and **Map a directory…** are in **⋮** beside the subtabs, **This slurp in your browser…**, **About
  slurp** and a newer slurp in **☰**. What slurp says is shown at the top of the screen; a tap on it takes it away (over
  an open dialog the tap goes to the dialog).
- **A path that is too long** shows its end, which says which one it is: in the tab of a directory or a category, in the
  list of transfers, and in a field while you do not type in it.
- **A list has two lines for each row**: a job's name and state, under them its number, category, user (while others'
  jobs are listed), progress, when it is done at its current pace, time used and time limit, findings and error output.
  A job's steps, an array's tasks, the transfers and their runs, the endpoints, a category's jobs and old files in
  scratch look the same. A number that says little by itself has its column's name before it. The columns' names are one
  row over the list: swipe it, tap a name to sort by it; a column that is left out (a job's nodes, start, end and
  command; a task's exit code and its times) shows while the list is sorted by it. A tap on a step shows what its row
  leaves out. *finished since*, whose jobs, **group arrays** and **Only problems** are behind the button beside the
  filter field. It is coloured while one of the first three is not as usual; **Only problems** stays beside it while it
  is on. A directory's listing stays a table: its name, size and time are in sight, the rest is a swipe away.
- **A view** has the whole width, with its buttons over what is known of it. A text (a log, a file) and a directory's
  list fill the screen, and only they scroll; on a phone held sideways the page goes on where they end. The guides and
  the rule catalogue show their contents, or what you tapped there; a Markdown file its text, or its contents; an HDF5
  file its tree with the chosen group under it, or the item that you tapped. **← Contents** goes back. The long lines of a
  log or a file are swiped to the side; where a swipe up or down then ends at lines that are all too short to be seen there,
  they are back where they start. A script's long lines wrap; **Check**, **Edit**, **Test** and **Submit…** stay in its bar, the rest is in its **⋮**. A transfer's
  picture goes from top to bottom, and why **Run now** or the wizard's next step has to wait is said in a line.
- **Pull a view down to reload it**, as in any app there: from its top, until the arrow under the header is blue, then
  let go. The arrow turns until the view is loaded. This takes the place of its button, which is not shown on a phone:
  where these pages say **Reload** (or **Refresh**, **Again**, **Run again**) of a view, pull it down. While the job
  list loads, its **Abort** is there. Old files in scratch are searched again. A dialog that has such a button
  elsewhere (Health, Quota, a file or folder to choose, a job's diagnostics and placement) is pulled down the same way.
  A text or a list that is scrolled is pulled from its own top, or at the buttons over it; a script that you edit only
  at the buttons. What moves something else reloads nothing: a finger at the end of a selection, on a page that is
  zoomed in, or on edits that a page which has ended still shows. A command that you typed for a job's nodes runs again
  only after a question. In a shell a finger scrolls the lines. A tablet, and a computer whose window is narrow, have
  the buttons.
- **A dialog** comes from the bottom edge, as wide as the screen, with its buttons always in view; what does not fit
  scrolls over them. No field takes the keyboard by itself: tap it; it stays in sight, over the buttons, while you type.
  Hold a button or a field to read what it is for.
- **The phone's own back** (its button, or a finger from the edge of the screen) leaves slurp, as it leaves any page. It
  closes no dialog and no subtab.
- **A terminal** (a shell, a login, the check of an SSH connection) takes the keyboard when you tap it, and has the keys
  that a phone's keyboard lacks under it: see [Shells in the browser](#shells-in-the-browser).
- **Copy** needs a page over HTTPS, as a phone let in by its number has. Over a plain address the text is shown to copy by
  hand, and a password is not copied.

## The ☰ menu

**☰ Menu**, first in the header as the terminal's, has what the web UI has of the terminal's menu, in its order:
**Job list**, **Health**, **Quota**, **Old files in scratch**, **Interactive job**, **New job script**, **Categories**,
[**Open on a phone…**](phone.md), **Guides**, **Rule catalogue**, **Options**, **Check for updates** and **About slurp**.
The first seven, the guides and the catalogue are of the tab shown; from the Transfers tab they show that tab first;
without a tab they cannot be chosen. It has no **Quit**: slurp is quit in its terminal. The terminal menu's **Shell on the cluster**, **Open a directory…** and
**Map a directory…** are buttons beside a tab's subtabs, its **Transfer data…** and **Endpoints…** are on the Transfers
tab (**New transfer**, **Endpoints**), and **This slurp in your browser…** is in the header. A click beside the menu
closes it. On a phone the header has no room for the last one: it is in the menu there, and so is **⬆ slurp <version>**.

The header has slurp's version beside its name (as the terminal's title), **⬆ slurp <version>** while a newer slurp is
known ([Updates](#updates)), and after **+** a round **ⓘ** for [About slurp](#about-slurp).

## Tabs and connecting

The app's tabs are in the header, with the dot of their connection (● connected, ◌ connecting or not answering, ○
not connected) and ⟳ while their list loads; next to them the shown tab's connection as the terminal's footer says it
(`● SSH user@host · 21 ms`, `connection lost (…), reconnecting in 5 s`), and while a login fails the link to the
site's status page. A tab without a session shows **Connect** (its list's controls stay: *finished since* and the
scope can be set before). The login is the tab's one login, the terminal's too: it shows in the browser that asked
for it (or when it waits for input, as after an automatic reconnect asking for a passphrase or a code), in a terminal
at the login's size; type in it as in the terminal's pane. **✕** gives up the connection, **Log in again** starts a new
login after a failed one. A browser's Connect does not take the terminal's pane: the terminal shows the login only
once it waits for input.

**Adding and closing tabs.** **+** after the header's tabs opens the form of a new tab (below); **Add** adds the tab
for every view, and the browser that added it shows it with its login at once, while the terminal and the other
browsers keep showing their own tab. **✕** in a tab asks the terminal's question (what closes: its SSH session, its
job list, the shells and subtabs; transfers under way wait for it), and says who else shows the tab: *slurp's
terminal shows it now and 1 other page of the web UI shows it*. It closes in every view, with the shells and subtabs
each has open in it. While a script of that tab has unsaved changes in slurp's terminal a browser cannot close it: it
says so and asks nothing (save or close it there first). A page whose tab was closed, by itself or by another view,
goes back to the tab it showed before, as the terminal does; the last tab can be closed, and the page then says that
**+** adds one. The dialogs a page has open of a tab (its question, its SSH settings, its check, its connection
window, where a shell opens, a directory to open, Map a directory…, the setup of a link) go with it, as if closed
without an answer.

**The SSH form** is the terminal's, with its fields, placeholders and tooltips: **Name**, **SSH destination** (the
Hosts of your `~/.ssh/config` are suggested), **From a site** (**Choose…**: the clusters slurp knows, a search, how the
one chosen logs in and what it needs on the machine slurp runs on; it fills in the form, the jump host and the command
before the login follow the user typed; **Clear**), **Full SSH settings** (host, user, port, jump hosts, identity files,
more ssh options), **Run before login** (a command on the machine slurp runs on before every login, or only when the
login fails without it). A field to fill in is marked yellow, red after **Add** or **Test** when it is wrong, with why
below it; **Add anyway** goes on. **Browse…** chooses an identity file on the machine slurp runs on: a dialog with the
names of a directory (from `~/.ssh`, hidden files too), **↑ Up**, the path to type, **↻ Reload** and a filter; nothing
of a file is read or shown. **Test** runs the terminal's check in a terminal of the page: what it asks (a passphrase,
a password, a code) is typed there, Esc goes to it, and only **Again** and **Close** close it; it stays when the check
ended, with its findings. The same form edits a tab's settings (**SSH settings…** of its connection window, **Edit…**
of its row in the Endpoints), with what applies on the machine slurp runs on below it (the blocks of `~/.ssh/config`
for it, what `ssh -G` makes of it all) and **Save**: the tab's next login uses them. Save is refused when another view
saved that tab's settings since the form opened (*… were changed meanwhile*); the form stays with what was typed. What
slurp refuses is said in the form, which stays open. A reload of the page loses a form that is not added or saved.

**The connection window** of a tab opens with a click on the header's words of its connection, or on the name of the
tab's row in the Endpoints (also from the Transfers tab). It is the terminal's, without its links and drive: the
title with the connection's health, a border by it, the state and the course of a connect, what ssh makes of the
destination, the session (who is logged in where, since when, its number), the traffic, the command channel, the
ssh process on the machine slurp runs on with its TCP connection, the login's last lines while it logs in, and the
events, kept current while it is open (where it is scrolled to stays). A site's status page is a link that opens a new
browser tab. **SSH settings…** opens the form over it, **Links…** the list of links (it stays its own dialog), **Check…**
the check, **Reconnect** closes the window and shows the tab's new login in this browser, **Disconnect** ends the
session (the window stays and follows), **Close**; it only shows, so a click beside it closes it too. The local tab's
window has one row, **Links…** and **Close**.

**Who is told.** A tab added, closed or its SSH settings saved is said in the terminal and in every browser, whatever
it shows, with who did it (*from a browser (through web link …)*, *from a phone*, *in slurp's terminal*), a command typed
(Run before login, a ProxyCommand, an ssh option) in full, and written to slurp's log. Reconnect and Disconnect from a browser are
said to the browsers that show that tab and to the terminal (which says what happens to any tab, titled with it).

**On the machine slurp runs on.** A tab added or changed in a browser connects from the machine slurp runs on, with its
keys, its agent and its `~/.ssh/config`, and is kept for slurp's next start; Run before login and a ProxyCommand run
there, before every login, the automatic ones too. So the form and the window show of that machine what the
terminal's show: the Hosts and blocks of its `~/.ssh/config`, the names in its directories (Browse…), `ssh -G`, the ssh
process with its command line, pid, control socket and addresses. A key file's content never leaves it. A passphrase,
a password or a code typed in the check's terminal or in the tab's login goes to that terminal only: it is not shown,
kept or logged. A page that came through a Cloudflare web link says over these terminals, and at the login's last
lines in the connection window, that Cloudflare carries what is typed and shown there.

## The overview and Jobs

A tab's first subtab is its **Overview**, always there, as the terminal's ([The overview](../guide/overview.md)): the
tab's name, what the cluster is (its site's pack, SSH, the Slurm version, its nodes and partitions), its health once
the cluster answered (● healthy, degraded or unhealthy, and why; while it asks: *asking the cluster …*), the SSH
session as the header says it (not connected and why, *log in below* where this page shows the login, a host key that
changed said plainly), the tab's transfers while they run or wait (a click: the Transfers tab), and its buttons:
**≡ Jobs · N running, M pending** (*No Slurm available* where there is none), **◔ Quota**, **♥ Health**, **⇄ Connect**
while not connected, **⊘ Disconnect** (**⊘ Abort** before the login answered), **⚙ SSH settings…** of a remote tab, and
**↻ Reload** (asks the cluster again now). The site's pack, its status page and its documentation open in a new
browser tab. The cluster is asked when the overview is shown and again every few seconds while it is (it answers from
the tab's one load, which runs again when the last answer is 5 minutes old), never while it is hidden; the load is
the tab's, shared with the terminal and every browser.

A tab of a page starts on its overview or on its job list, as Options' *At the start a tab shows* says (the
terminal's setting). **Jobs** has a **✕**, as the terminal's: closed, the subtab shown before comes back (the
overview at last); the overview's **Jobs** and the menu's **Job list** open it again.

## The job list

As in the terminal ([The job list](../guide/job-list.md)): the same columns, rows, states (with their symbols) and
texts, arrays as one row (▸ lists the tasks under it, in this browser), the status line, **⟳ 0:42** counting down to
the next refresh (a click: automatic refreshing off or on, for every view), **Reload** (**Abort** while it loads),
*finished since* and whose jobs (both the tab's: they change the list of every view). In place of the keys: a click on
a header sorts by it, the filter field filters as `/` does (`cat:a/b`, `cat:-`), **Only problems**, the checkboxes mark
rows (the header's: all or none; a mark the filter hides stays), **Categorize…** for the marked ones, **New job
script…** (the terminal's `n` there: see [New job script](#new-job-script)). A click on a row opens the job (or the
array) in a subtab of this browser's, next to **Jobs**; ✕ closes it. Jobs itself has a ✕ too ([The overview and
Jobs](#the-overview-and-jobs)). On a phone each job has two lines instead of a row of columns, and *finished since*,
whose jobs, **group arrays** and **Only problems** are behind a button beside the filter field ([On a
phone](#on-a-phone)); **New job script** is in the ☰ menu only.

## A job

The job window's sections, in its order ([The job window](../guide/job-window.md)), each loaded with the tab's
connection; the view counts down to its own next reload (only while it is shown):

- **The bar**: Reload, **Cancel job** (with why, kept with the job as in the terminal), **Restart job**, **Run array**
  (another range, checked as you type), **Array** (its view), **Shell…** (a shell on a node of the running job, in a
  subtab of its own), **Notes…** (Markdown), **Categorize…**.
- **Its details**: a click on the array opens it, a kept reason's `job N` opens that job (an array's: the array),
  its *dependencies in the guides →* the guides there.
- **Its notes**, with their web addresses as links (they open in a new browser tab) and the paths in them that exist
  (looked up against the job's directory, your home and the job's variables, as in the terminal: they open in slurp).
- **Checks**: the findings (each with why it matters, how to fix, ⧉ to copy a fix, **Mute … everywhere**; the script
  itself is not shown, as in the terminal: the script view shows it, with **Go to line**), **Check** again, **Placement**, **Fixed copy…**
  (the safe fixes as a diff, then **Write**: the copy opens in the script view), **What changed** (against the last run that worked), **Rule catalogue**
  (a finding's rule opens the catalogue there: [The guides and the rule catalogue](#the-guides-and-the-rule-catalogue)).
  Placement's *NUMA guide* opens the guides at NUMA placement.
  A check is shared by the job's views: the latest one shows wherever the job is open.
- **Diagnostics**: **Query runtime diagnostics…** (one query, or repeated: the memory watch, shared with the terminal,
  its CPU and GPU memory over time as plots).
- **Progress**: the bar and its line, **Progress file…** to choose another file in the file picker (see below), or
  **Use stdout**.
- **Files**: each in its view, in a subtab of its own (see [Files and directories](#files-and-directories)):
  stdout, stderr and the progress file at their end, followed while the job runs; other files at their top; a
  directory in the directory window; a binary file says it is one. sacct's fields open in the pager too, with **Run
  again** and **Watch**.
- **Steps**: a click on one shows all its fields (in the pager); **Cancel** in the row of one that runs ends that step
  alone, after asking (the job goes on).
- **Run on the nodes of the job** (a running one): the command, the node, **Run**, the presets; the output in the
  pager, with **Run again** and **Watch** (a command run again shows in its subtab).

## An array

As the terminal's array window: the overview (tasks by state, node hours, queue waits, run times), **by state**
(each state's task ids, a click on one opens that task; **⧉ Copy ids**, **⧉ Copy all ids**), the tasks with their
progress (a click on a header sorts), **⊘ Cancel pending tasks** and **⊘ Cancel the whole array** (with why), Reload
and its countdown, **?** for what it shows. Copying uses the browser's clipboard where the browser lets the page (over
https and on localhost); elsewhere a dialog shows the ids (or the fix, or the screen) to copy by hand.

## Health

**Health** (the ☰ menu, the overview's **♥ Health**) is the terminal's window as a dialog of the page, one at a time
([The overview](../guide/overview.md)): the tab's health with the reasons, reservations, occupancy, the partitions and
the node topology of every partition, in the terminal's grid (labels and headers bold, titles underlined); its title
says the level and why (*♥ Health of lab · ● degraded: …*) and *as of* when, and its border has the level's colour.
It shows the last answer at once and asks the cluster again (the tab's one load: a second browser, or **↻ Reload**
while one runs, joins it); what failed is red, a tab that is not connected says so. **Close** or a click beside it
closes it; it goes when its tab is closed.

## Quota

**Quota** (the ☰ menu, the overview's **◔ Quota**) is the terminal's window as a dialog of the page
([Quota and scratch](../guide/storage.md)): *asking the filesystems (in the background) …* while the page's own ask
runs (on the cluster, with the tab's connection), then your quotas and your groups' with the terminal's columns, a bar
per usage coloured by how full it is and its share, a quota exceeded in bold red, the storage directories, the site's
own quota command's output and what failed. **↻ Reload** asks again (not while it asks). Closed, its tab closed or
its page gone, the command is stopped on the cluster.

## Old files in scratch

**Old files in scratch** (the ☰ menu) opens the terminal's window in a subtab of the page (**✂ old files in scratch**,
one per tab; a tab that is not logged in says *log in first*): the **directory** (`$SCRATCH` at first), **by** last
access or last modification, **older than** how many days, **Search**; the exclude regex; the files with the oldest
time first, red when older than the days, yellow in their last fifth ([Quota and scratch](../guide/storage.md)). The
search is the tab's one: a second view (another browser, the terminal's window) shows the search that runs or ran
instead of starting another `find`; **Search** in one view searches for all of them, **Abort** stops it for all (the
`find` is stopped on the cluster; the other views say who did it, *search aborted from a browser (through web link
…)*), and it stops when no view shows it any more. A click on a row marks it (again: not), **Select all** marks every
file listed (again: none). **Touch selected**, **Touch all listed** and **Touch all my files there** ask the
terminal's question first; a touch is written to slurp's log with who did it and said in the terminal and every
browser (*touched 3 files from a browser (through web link …)*), then the search runs again. A touch asked while
another view searched another directory touches nothing and says so.

## New job script

**New job script** in the ☰ menu, or **New job script…** above the job list, opens the terminal's dialog for the tab
shown ([Checks](../guide/checks.md)): the kind of job (serial, OpenMP, MPI, hybrid, GPU, array, chain, a long run with
checkpoints), the account and the partition (the cluster's, asked with the tab's connection; the default partition
first, each with its CPUs, GPUs and time limit; *default* leaves it to the cluster), the time, nodes, tasks per node,
CPUs per task and GPUs per node (a kind or a partition chosen fills them in, the partition's numbers under them), the
job's name (the file's name follows it, in the file's directory) and the file (first in your home there), and the script
as it will be written, which follows every field. **Create** writes it with a `logs/` directory next to it and opens it
in the script view in a subtab of this browser's ([A job script](#files-and-directories): Test, Submit…). A file that
exists is not written over, and a write that fails is said (a `logs/` that cannot be made too: then no script is left
behind): both in the dialog, which stays with what you typed. On a
local tab the dialog says that it writes **on the machine slurp runs on**. A tab that is not logged in says *log in
first*, as the terminal.

## Interactive job

**Interactive job** in the ☰ menu opens the terminal's dialog for the tab shown: the `sbatch` command of a job that
only holds its nodes (`sleep infinity`) in an editor, with its explanation and fields that write it: the account
(typed, completed from your accounts, or picked from them), the partition (as `sinfo` lists them on the cluster), the
time (completed from the terminal's limits: 30 minutes to a day), nodes, GPUs per node and the job's name. The command
stays editable and must start with `sbatch` (else it is said in the dialog, which stays). **Submit** closes it and
runs the command once, in your login directory on the tab's cluster: a second click does nothing, and it is never sent
again (not after a reconnect). Its answer (*submitted interactive job N*, why `sbatch` failed, or *submit failed: …*
when the tab's session ended meanwhile, as the terminal says it) is said in this browser, and the tab's job list loads again; once the job runs, its view has **Shell…** on its node. On a local tab
the dialog says that it runs **on the machine slurp runs on**.

## Categories

**Categories** in the ☰ menu opens the categories window of the tab shown in a subtab of the page's (**◆ Categories**);
a click on a job's category (in its view's details) opens it at that category, in a subtab of its own (**◆ category
a/b**), one per category as in the terminal, shown again when it is open. Before the job list has read the
categories, it says so (*reload the job list*) and opens nothing. It is the terminal's window ([Categories](../guide/job-list.md#categories)):

- **The tree**, with how many jobs each category has, the hidden ones marked, **not categorized** (the jobs of the job
  list in no category) at the end; a click chooses one. **New**, **Rename** (another path moves it with all it has,
  into an existing one they merge) and **Delete** (the terminal's question: its jobs go to the category it is in)
  under it.
- **The category chosen**: its numbers (its jobs by state, node, CPU and GPU hours, from the first submit to the last
  end, partitions, accounts, whether it is hidden, its rules), its notes rendered with their links (a web address
  opens a new browser tab, a path opens in slurp), and its jobs. slurp asks Slurm for them (`sacct -j`, in chunks,
  with the tab's connection) only while the subtab is shown; *asking Slurm … 4 s* counts meanwhile, and the jobs
  Slurm no longer knows are named. While the cluster cannot be reached, the numbers are those of the job list's jobs.
- **The jobs**: a click chooses a row (it is marked, and named under the table), the job's id or a double click opens
  it in a subtab (an array: its view); the checkboxes mark rows (the header's: all or none). **Categorize…** and
  **Take job out** work on the marked jobs, else on the one chosen, and say how many.
- **The bar**: **↻ Reload** (the categories read again from the cluster's file, where another slurp may have changed
  them, and the jobs asked of Slurm again), **In the job list** (this page's job list, filtered to the category:
  `cat:a/b`), **Categorize…**, **Take job out**, **Notes…** (Markdown), **Rules…**, and **Hide jobs in this category
  in the job list** (**Show …** again), with the terminal's questions and words.

The categories are the tab's, kept on the cluster: a change from any view (a browser's, the terminal's) goes to them as
they are then, and every view of the tab follows at once, its categories windows and job lists. A change to a category
that another view deleted or renamed meanwhile is not made: the page says *the category … is not there any more*,
and a window that showed it shows the category it was in. While the cluster cannot be reached a change is kept on the
machine slurp runs on and written with the next load or change, as the terminal says. What is said of a change goes to the
page that made it, as the terminal tells no other view either.

### Rules

**Rules…** opens the rules of the tab's categories in a dialog, as the terminal's: each rule with whether it is on,
its pattern, its category, which jobs it takes and how many jobs of the job list it matches now; a click chooses one
(what it does is said under the list), a double click or **Edit…** opens its form. **New…** (into the category chosen
in the window), **Edit…**, **On / off**, **Delete** (the terminal's question; the jobs it put in stay) and **Apply
now…** (the jobs of the job list in no category, or also those in another one, which move) act on the rule chosen.
The form shows what the pattern matches in the job list as you type, and what is not a rule in red; Save (or Enter
in a field) keeps it, an edit that changes nothing writes nothing. The rules run by themselves at every load of the
job list, in every view. A rule another view deleted meanwhile is said, and nothing is done to it; Save of the form of
such a rule says so, and a second Save makes it again, as the terminal's Save does.

## Options

**Options** in the ☰ menu is the terminal's dialog with its seven sections. A browser changes the settings of slurp's
work: *Light or dark in the web UI* (automatic, as the browser's system, or always light or always dark: every
browser's pages follow at once; slurp's terminal keeps its own theme; `"web_theme"` in `config.json`, `"light"` or
`"dark"`, absent: automatic), what a tab shows at the start (its overview or its job list, in the terminal and in a browser), the scrollback of shells,
**Browser shells** (how long a browser's shell runs on without its page), the progress of jobs (with the terminal's warning as
you type), the relay of links, the rules the checks do not report (a list of checkboxes, with a filter on a rule's id
or the words of its title), and what slurp remembers with **Forget** (*forgotten (on Save)*). The terminal's look (its
themes, the icons, the two Copy settings) is shown as *the terminal's: set in slurp's terminal*, with no field; the web
UI keeps its own look.

**Save** writes only what was changed in that dialog, into slurp's config as it is then; what slurp refuses (a number
out of its range) is said in the dialog, which stays with what was typed. **Cancel** and Esc close it without a change.
slurp's terminal and the other browsers are told who saved what (*options saved from a browser (through web link …):
Browser shells …*, or *from a phone*). A dialog open in another browser meanwhile takes the new values in the fields it did not change,
keeps what was typed in it, and says so. When the muted rules change (here, in another browser, in the terminal or
with **Mute … everywhere**), the open job views and script views check again.

## The guides and the rule catalogue

**Guides** (the ☰ menu, a help's **Guides**) opens the guides of the tab shown in a subtab of the page (**¶ Guides**),
with the numbers of its cluster ([Checks and the rule catalogue](../guide/checks.md)): its facts are asked once on the
cluster (*asking the cluster for its numbers …* until then), the contents beside them (on a phone the contents come first, and **Contents** goes back to them; the rule
catalogue's too). Where the terminal's guides name a key, a browser's name the control (*Interactive job in the ☰ Menu*, *New job script… above the job list*).
**Rule catalogue** (the ☰ menu, a job's or a script's Checks, a finding's rule, a help's **Rule catalogue**) opens the
catalogue of the tab in its subtab (**☑ Rule catalogue**), at a rule when one was clicked; the rules that do not apply
on the tab's cluster are greyed out, in the contents too. Its search field shows only the rules that match as you type
(a single match: shown there; none: *clear the search to show all*; its ✕ clears it). A rule's link opens the
catalogue at it, a link into the guides the guides at that heading, a web address a new browser tab; none of them
takes slurp's page away. Both are rendered sanitized by the browser.

## Help

Every view and dialog has a **?** (in its bar, or in a dialog's corner): the terminal's help of that window, in the
web's words (controls and clicks, the header, the ☰ Menu and the subtabs where the terminal names keys, its footer or
its panes), then what is true everywhere, with **Guides** and **Rule catalogue**. It is a dialog that only shows.

## About slurp

**ⓘ** in the header (and **About slurp** in the ☰ menu, on a phone only there) shows what the terminal's **? slurp**
shows: what slurp is,
its version (where it is installed from and in, Python, the libraries, cloudflared, the site packs), the machine slurp
runs on (host, system, CPUs, memory, load, up for how long, the user) and this slurp (its process, how it runs, the view:
*the web UI, in a browser*, the tab the page shows with its site pack, its config and logs). **⧉ Copy details** copies
the facts as text to the browser's clipboard; **¶ Guides** and **☑ Rule catalogue** open those of the tab shown (none
shown: they cannot be chosen); **Close** or a click beside it closes it. Anyone with the page sees them, as anyone at
the terminal.

## Updates

slurp asks PyPI for a newer version as the terminal does (at the start, at most once a day); **Check for updates** in
the ☰ menu asks now (*… is the newest*, or PyPI did not answer). While a newer slurp is known the header (on a phone:
the ☰ menu) has **⬆ slurp <version>** in every page: it opens the terminal's dialog (what changed, how slurp is
installed, the command that updates it with **Copy the command**, to run on the machine slurp runs on). Before you run
it, quit slurp in its terminal (that ends it in the background too, with its shells, links and drives, and the
browsers' pages), and start it again there after it. **Skip this version** keeps no reminder of it until a newer one:
for every view, said in the terminal with who did it.

## Files and directories

A path opens in the view that fits it, as in the terminal ([Files and node tools](../guide/files.md)), in a subtab
of this browser's on its tab (one per path: opened again, its subtab is shown); what it is, is found out with the tab's
connection. A binary file, and one that is not there (yet), is said so.

A directory opens in a subtab of this browser's, as the terminal's directory window ([Files](../guide/files.md)),
listed with the tab's connection: the path (edit it, Enter goes there; `~` is your home, a relative path is in it),
the tab's places (Home, Scratch, Project, … as set on the cluster), **❯ Shell here** (a shell of this browser's
started in the directory, in a subtab), the status line (how many entries are shown, the directory's permissions,
owner and ACL, *read-only for you* or *you cannot list this directory*, the first 20000 entries only, the search,
*following*), and the entries with their size, time, permissions, owner, what you cannot do (*no read*, *no write*)
and ACL entries. A click on a header sorts by it (again: the other way round), directories first. **Hidden files**
shows or hides the names starting with a dot, **Follow** lists it again every 2 seconds while it is shown, **↻
Reload** at once. The search field keeps the names that match (a part of them, or a pattern: `*.out`, `run_?`; its ✕:
all again); with **Subdirectories** it also looks below, in the background (a batch of directories per round trip on
the cluster, 5000 matches at most): what it found comes in as it goes, the status says how far it is, **Stop** stops
it (a new search, or leaving, too). A click on a directory (or on `../`) enters it in the same subtab, **← Back**
returns to the one before as you left it; a click on a file opens it in its view, in a subtab of its own.

**Download** (on a file's row; on a phone an icon at its right edge) saves the file on the computer of the browser
that clicked, from the cluster, of any size: it is read in parts with the tab's connection and passed on through
slurp as it comes, nothing of it is kept on the machine slurp runs on. A download that breaks off (the connection
lost) ends as failed in the browser, never as a shorter file. Directories are not downloaded. The link the browser
fetches works once, for a few minutes, only for the page that asked and through its web link.

**▤ Open a directory…** (next to **Shell on the cluster**; the terminal's `d`) asks which: the tab's places, home
first (a click opens one), or a path typed (`~/…` and relative paths are in your home); **Open** with nothing typed
opens home. Each time in a new subtab. A tab that is not logged in says so.

The file picker (**Progress file…** of a job) is a dialog with the directory's listing: a click on a directory goes
into it, a click on a file puts it under the cursor, and shows its end and what it would give (its progress found, or
none). **↑ Up**, the path (Enter goes there; a file: its directory, with the file under the cursor), **↻ Reload** (the
cursor stays on its file), a filter of the file names (a part of the name or a pattern; directories stay), **Choose**
takes the file under the cursor, **Cancel** none.

**The pager** shows a file, and a text that is not one (sacct's fields, a step's, What changed, the output of Run on
the nodes), read only, with the file's line numbers, as the terminal's file window. A file opens at its top, a job's
log (stdout, stderr, the progress file) at its end, followed while the job runs. A large file is never read as a
whole: up to 4 MiB of it is shown, and scrolling near the top or the end of what is shown reads on, 1 MiB at a time
(like `less`); the line above it says which lines and which share of the file are shown. **Top** and **Bottom** go to
the file's start and end, **Go to** to a line number (12000) or a place in the file (50%), **Next** and **Previous**
to the next or the previous match of the search field, in the text shown and then in the rest of the file (searched
on the cluster). **Follow** shows what is written to the file, each second while the pager is shown (**Stop
following**): its end stays in sight, also when the window gets lower, and one who has scrolled up stays there.
**Reload** reads it again, **Download** brings it to this computer. A text that can be run again has
**Run again** and **Watch** (again every 5 s while it is shown). A click on a word that names a file or a directory
(relative to the job's directory or the file's) opens it. What is selected in the text, to copy it, stays selected while
one scrolls and while lines come (up to 2000 lines); a click, and one with `Shift` further on, select all between them.

**A Markdown file** (`.md`, `.markdown`, `.mdown`, `.mdx`) is shown rendered (its first MiB), with its contents beside
it (a click on a heading goes there; on a phone: **Contents**) and **Reload**. A web address in it opens in a new browser tab, a link to a
heading of it goes there, a link to a path (relative to the file's directory) opens that path in slurp; no link takes
slurp's page away.

**A job script** (a file with `#SBATCH` lines, or `#!` and `srun`) opens in the script view, in a subtab of this
browser's named by the file, as in the terminal ([Checks and the rule catalogue](../guide/checks.md)): its text at
once, then the findings of the checks as they come (the script, its paths and programs on the cluster, then the quota
and its environment replayed on the login node), each entry as in a job's Checks and with **Mute … in this script**
(a `# slurp: ignore` comment), the lines of the findings marked. **Check** runs them again; **Explain** writes after
every `#SBATCH` line what Slurm makes of it. **Edit** makes the script editable right there, checked as you type (the
text, then its paths on the cluster); **Save** writes it (asking first if something else changed the file meanwhile)
and checks it fully, **Done** stops editing, **Reload** reads the file again (while editing: into the editor). Done,
Reload and ✕ ask before unsaved changes are lost, and the browser asks before the page goes with them (an iPhone's
browsers do not: **Save** first). **Edit outside**
opens your `$VISUAL` or `$EDITOR` in a shell of this browser's. **Test** asks Slurm whether it accepts the script and
when it would start (`sbatch --test-only`); **Submit…** shows the `sbatch` command to edit, with an **Array** range
written into it, submits it in the script's directory and loads the tab's job list again; **Fixed copy…** writes a
copy with the safe fixes next to the script and opens it. A change of the file (saved elsewhere) is checked again by
itself. All of it runs with the connection of the tab the browser shows.

**An HDF5 file** opens in the HDF5 view, in a subtab of its own, as the terminal's
([Files and node tools](../guide/files.md)): read in slurp's process over the tab's connection, only what is looked
at. The line of the file (its size, the reads over SSH), the tree (a click shows an item, the arrow opens a group: its
members are listed then, 5000 at most, the rest counted), an item's description and attributes, a scalar's value, a
string named `*.md` rendered (sanitized, its links never take the page away), a dataset in pages of 200 rows × 50
columns (**Rows ↑**, **Rows ↓**, **Cols ←**, **Cols →**, never past the end; values shortened as the terminal's), the
selection field with numpy slicing (**Apply**). On a phone the item takes the tree's place, a group's is under it, and
**Contents** goes back to the tree. A click on an external link opens its file in a subtab of its own, at
the link's target. **↻ Reload** opens the file again (e.g. while a job writes it). The file is closed with its subtab,
its tab and its page. Without h5py on the machine slurp runs on, `h5dump -H`'s text is shown in the pager instead
(**Run again**), as in the terminal.

**A core dump** (an ELF core file) opens in the core view: what it is from (the program, its command line and its
directory, read with `gdb --batch`), its size and date. **Open with GDB** shows the GDB command, editable (with the
program, if it is still there), and runs it in a shell of this browser's, in a subtab of its own, where the terminal
runs it in its shell pane.

## Transfers

**Transfers** is always the first tab in the header ([Transfers](../guide/transfers.md)), also while there are no
transfers yet, labelled as the terminal's (`⇅ Transfers · 1 running · 42 %`, `· 2 waiting`). The header says what
runs (`· ⇅ 1 · 42 % · 12.0 MiB/s`) after a tab's connection, on every tab, as the terminal's status line; while a
browser shows Transfers, it says `Transfers` in place of a tab's connection. A new browser
starts on the terminal's cluster tab, or on Transfers while the terminal shows its own. Its subtabs: **All
transfers**, **Endpoints**, and one for each transfer this browser opened (✕ closes the subtab, the transfer goes on;
it follows the transfer's name and goes when the transfer is deleted, in any view). A reload of the page loses the
subtabs a browser opened there (and a wizard that is open: what was set in it), and the browser starts again as a
new one.

**All transfers** is the terminal's list: the same columns, rows and texts, the bar or `comparing` in Progress. A
click on a header sorts by it (again: the other way), for this browser only, starting from the order the terminal
kept. A click chooses a row (the first one at the start): the note under the list describes it (its state and why,
its paths in full), and the bar above the list acts on it, where the terminal has keys: **Pause** (a transfer job:
asked first, as in the terminal), **Continue**, **Run now**, **Edit…**, **Delete** (asked first). What they say goes
to the browser that clicked. The transfer's name (or **Open**) opens it in a subtab. **Reload** asks again now;
**⟳ 0:42** counts down to the next automatic reload, which the views share: one view's reload (the terminal's Reload
too) counts for the others.

### A transfer

A transfer's subtab is the terminal's transfer window ([Transfers](../guide/transfers.md)), in its order: its state
in big, its name, the cards of its two endpoints, the picture of how its data flows (the route's lines and *your
login* under it), *in sync?*, its buttons, its progress and the rate over time, what happens if slurp closes, the
errors of its last run, its runs, its check and its log. It is drawn each second while it is the subtab shown, and
counts down to the same shared automatic reload (**Reload** asks again about this transfer only). On a phone its buttons
are right under its name, the picture goes from top to bottom, and why **Run now**, **Continue** or **Check again** is
off is said in a line under it (elsewhere: in its tooltip).

- **The cards**: what each endpoint is and its state. A path is a link: it opens in the tab of its cluster, in this
  browser (a pattern, or a file that cannot be shown: its folder, searched for it; a path that is not there yet: the
  nearest folder that is); the address of an S3, SMB or WebDAV endpoint is copied, a Globus collection's folder opens
  in Globus's web app in a new browser tab. The button its state needs: **Connect** and **Log in in its tab** show the
  tab and its login in this browser; **Open its tab** opens a tab that was closed again, as the transfer kept it, and
  shows its login here (the terminal keeps showing what it shows); an endpoint that is no tab: **Edit…** (its form,
  while its secrets are missing), **Log in** (Globus) or **Connect** (it is tested).
- **The buttons**, each shown when the terminal shows it, with the terminal's questions and messages (said to this
  browser): **Pause**, **Continue**, **Run now**, **Establish connection** and **Disconnect** (your login of a direct
  route), **Edit…** (the wizard), **Its job** (the job's view in the tab of the cluster that runs it, also when the
  job is not in that tab's list), **Reload**, **Verify**, **Copy as a command**, **Delete**, and **Check again** over
  the check. A Verify or a check another view started shows here too.
- **Runs** (*ran 3 times (3 done) · last: …*) shows the list of its runs in the subtab, the last one first; a click on
  one shows that run (when and how long, how it ended, what it copied, where it ran, rsync's statistics, its errors,
  its events). **← Back** returns: from a run to the list, from the list to the transfer.

**Your login of a direct route** (**Establish connection**, **Run now** while it is not open, the wizard's **Log in
now…**) opens in a dialog with a terminal of this browser's own: the login runs on the cluster that runs rsync, with
the connection of its tab; answer there what the other cluster asks (slurp keeps nothing of it). Its keys are the
login's, Esc too: **Close** ends it, **Again** starts it once more; logged in, the dialog closes itself.

### New transfer and Edit…: the wizard

**New transfer** (above the list) and **Edit…** (the list's bar, a transfer's view) open the terminal's wizard as a
dialog of the page: its five steps as buttons over their panels (**1 Source**, **2 Destination**, **3 Options**,
**4 Route**, **5 Summary**; a step can be gone to once those before it are complete, editing: every step), **Next →**
and **← Back**, **Add** on the last step (it runs on **Run now**) or **Save**. A button that waits says in its
tooltip what is missing (on a phone: in a line over the buttons). Added or saved, the transfer opens in its subtab.
**Cancel**, Esc or the page gone stop a check that runs; a Save that is refused (the transfer runs by now, is being
checked, or was deleted in another view) is said, and the wizard stays as it is.

- **Source and destination**: the endpoint from a list (the machine slurp runs on, the tabs, the defined endpoints, with why one
  is not connected), which follows slurp while the wizard is open (a tab that connects or closes, an endpoint that
  is added). Its state, and the button it needs: **Connect** (a tab's login is started; an endpoint is tested),
  **Log in in its tab** (the tab's one login, in a dialog over the wizard: **Close** leaves the login as it is and
  the wizard as it was), **Edit…** or **Log in** of an endpoint (its form, the Globus login: over the wizard too).
  The sources are typed (Enter adds one; `~` and relative paths are in that end's home) or picked with **Browse…**,
  and counted on their end; the destination shows what goes where, and the places of its tab as buttons.
- **The path picker** (**Browse…**): a folder of that end, listed by slurp with that end's own connection, whatever
  tab the browser shows (a tab's folder, a bucket with rclone, a collection through Globus): **↑ Up**, the path to
  type, **Reload** (the marks stay), a tab's places. For the sources the checkboxes mark files and folders, a click
  on a folder goes into it, a click on a file toggles its mark: **Choose the marked**, **Choose this folder**, or a
  pattern (`*.h5`: the list shows its matches) and **Choose the pattern**. For the destination: **Choose this
  folder**, and **New folder…** (made, shown to be writable, then gone into).
- **Options** and **Route** as in the terminal: the check's steps and the routes as they come (✓, !, ✗ with why;
  the recommended one is chosen when the check is done), how a direct route logs in (**Log in now…**: your login,
  see above), where it runs, a transfer job's partition, time limit and account with `sbatch --test-only` and the
  check from a node (a refusal is a warning: **Next** goes on, **Run now** checks again), the agreement before the
  secrets of an endpoint go to a cluster, and the picture of the flow.

### Endpoints

The **Endpoints** subtab is the terminal's list: the machine slurp runs on, the cluster tabs and the defined ones (S3, SMB,
WebDAV, Globus), each with what it is, where, its state and how many transfers use it. A click chooses a row, the note
under the list describes it, and the bar above acts on it: **Connect** (a tab: this browser shows the tab and its
login), **Disconnect**, **Test**, **Edit…**, **Globus link…** (a tab's link to its site's collection), **Delete**
(asked first; refused while a transfer uses it, and for a tab); **New endpoint…**, **Reload** and the shared countdown beside
them. Its name (or **Open**) opens its window, a dialog: its settings, its secrets only as *in the keyring* or
missing, what its server says of itself, its connection, the transfers that use it, the course of its tests; **Copy
address**, **Test**, **Edit…**, **Disconnect**.

**New endpoint…** asks which kind, then shows the terminal's form for S3, SMB, WebDAV or a Globus collection
(**Search**, the collection chosen, **Test**); **Edit…** the same form on one that is there. **Test** asks slurp, which
adds the secrets the keyring has; a **Save** that is refused leaves the form open and says why. A URL with a user or
a password in it is refused: they have their own fields. The **Globus login** is a dialog too: Globus's login page
is a link that opens in a new browser tab, the code it shows is pasted back into the dialog; where slurp has no
Globus app yet, its Client UUID is asked first.

Secrets: what is typed into a secret's field (S3 keys, an SMB or WebDAV password, the Globus code) goes through the
web link to slurp and into the keyring of the machine slurp runs on; the page never gets it back, and it is not
logged. A secret that is stored never comes to a browser: a form says only that the keyring has it (empty keeps it).
A page that came through a Cloudflare web link says in these dialogs, and over the terminal of your login of a
direct route (a password or a one-time code is typed there), that Cloudflare carries what is typed there.

A cluster is a tab: **New endpoint… → SSH** opens the form of a new tab (as **+**), the name of a tab's row its
connection window and **Edit…** of a tab's row its SSH settings ([Tabs and connecting](#tabs-and-connecting)). A
transfer's **Open its tab** shows the tab in this browser.

## Links

The terminal's links ([Shells and drives on your own machine](links.md), the web links of
[One slurp, several views](web-access.md)) are made, shown and ended in a browser too, with the terminal's windows,
texts and questions. They are slurp's, the same in every view. What someone does to a link (made, extended, a new
password, revoked) is said in the terminal and in every browser, whatever it shows, with who did it (*in slurp's
terminal*, *from a browser (through web link …)*, *from a phone*), and written to the log of links (there with the
phone's name). A browser may do what the
terminal may: also make a web link, which gives all of slurp as the link it came through did.

**In the header**, on every tab: **This slurp in your browser…** (the setup of a web link; on a phone it is in the ☰
menu; not there where slurp cannot make one), **⏱ 59:12**, the time left of the web link that ends first (marked in its
last five minutes; a click opens that link's window), and what the terminal's footer says of the shown tab's links and
its drive (`⇄ 2 links, 1 session open  ⛁ ~/mnt/daint`, red while the drive does not answer; `⇄ Links` while there is
nothing; on the Transfers tab: of the web links). A click on these words opens the list.

**Making a link.** **Shell on the cluster** and **Shell…** of a running job ask where: **In slurp**, or **From your
own terminal…** (it cannot be clicked, and says why, where the machine slurp runs on cannot make links). **⏏ Map a
directory…** (next to Shell on the cluster) has **Make a link…** for a drive on your own machine. Each opens the
terminal's setup, as does **This slurp in your browser…**: the relays, the fields of the one chosen and the box that
says what it means (typing `ssh-j.com` or `direct://host:port` into the custom relay's field picks that choice),
**Logins**, **Expires after**, **Login with** a password or your public key, **Read only** for a drive; for a web
link also Cloudflare, which has no logins and no password, and asks before cloudflared is downloaded. **Create link**
makes the link; what slurp refuses is said in the dialog, which stays open with what was typed. Then the link's
window opens (also when the setup was closed while slurp still made the link). A reload of the page loses a setup
that is not created yet.

**A link's window** shows its state, counted each second (Started, Valid, Relay, Logins, Host key, Sessions), what
its relay means if a third party runs it, and, once the relay is ready, the commands for your own machine, each with
**Copy**. **The link's password and the token in a web link's URL are dots in the page.** They are never text in it,
nor in a tooltip or a notification. Only two buttons send the real one, to the browser that clicked: **Copy** puts the
real password, command or URL on its clipboard and says only what it copied, and **Open on my computer** hands it the
helper's link (a web link's has its token) for the slurp helper, shown nowhere. A browser that does not let the page
write its clipboard (it does over https and on localhost) is told so, and the secret is not shown instead: open slurp
at such an address, or copy it in slurp's terminal. On a page that came through a Cloudflare web link, a note in the
window says that Cloudflare carries what Copy and Open on my computer send, and can read it. The link the page came through says
**◀ this page came through this link**. **New password** (the old one stops working), **Extend lifetime…** (how much
longer, from 1 hour to 1 week), **Revoke** (asked first) and **Close** (the link stays) are the terminal's; what they
did is said by slurp to every view. Revoke of the link the page came through warns that this may end this page, and
every other page that came through it: such a page then says *Session ended.*

**The slurp helper** ([The slurp helper](helper.md)) in a link's window: **Open on my computer** hands the helper's
link to the browser the page is in, which starts the helper on its computer (nothing happens where the helper is not
set up; a browser that did not take the link, or did not answer, is said so in the helper's box); **Copy helper link** to open it by hand; **Set up the helper…** shows how, for Windows and Linux, with
**Copy the setup command** and **Download the setup** (the setup file, as a download of this browser).

**Before a web link ends**, five minutes ahead, the pages that came through it show the terminal's warning (the
terminal shows it too): **Not now**, **Its window**, **Extend lifetime…**. A relay that ends its tunnel (pinggy's free
hour) is said the same way, and cannot be extended. The countdown is in every browser.

**The list** (a click on the header's words) is the links' part of the terminal's connection window: first the drive
of the tab shown, then the table of that tab's links and the web links, each with its sessions under it (a drive
link: its folders), their health, times, relay or client, logins and traffic. The link the page came through is
marked **◀ this page**; a web link's row counts the pages of the web UI open through it (*2 pages of the web UI
open*, in the terminal's table too). A click chooses a row, the note under the table says what it is, and the bar
above acts on it: **Open** (or a click on a link's id) opens the link's window over the list, **Disconnect** ends the
session chosen, after the terminal's question. A page knows the link it came through, not which session is its own:
for a session of that link the question warns that disconnecting it may end this page. On the Transfers tab the list
has the web links only, and no drive.

**A tab's drive** ([Shells and drives on your own machine](links.md)) is mounted **on the machine slurp runs on**, not on the browser's computer:
the list's section (*Drive of daint · On the machine slurp runs on (host)*) and the window **⏏ Map a directory…**
say so. The section shows its state, where its files come from and sshfs's messages, with the buttons that fit:
**Mount…** (the window), **Unmount**, **Remount**, **Force unmount** (asked first). The window: **Directory** (the
tab's places, or a path of the cluster typed in), **Mount at** (a path on the machine slurp runs on), **Read only**,
**Keep mapped** (checked at first: mounted again whenever slurp starts and the tab is connected, until you unmount it or
close the tab), **Mount here** or **Unmount**; while it is mounted the fields cannot be changed, and on the local tab it is not
possible (its files are there already). How a mount went is told to the browser that asked, and to the terminal.

What a page is told of links and drives is shown at its bottom left, clear of the buttons of their dialogs (on a phone
at the top of the screen, as all that slurp says).

## Shells in the browser

**Shell on the cluster** (next to the subtabs) opens a shell on the tab's login node in a subtab of this browser's
(asked where, as in the terminal: **In slurp**, or **From your own terminal…**, a link: see [Links](#links)),
**Shell…** of a running job one on a node of the job. They are this browser's own,
not the terminal's: **Start again** after it ended, **ⓘ Help** (copying and pasting, the keys a browser keeps for
itself, **Copy the screen**), ✕ closes it. A shell stays a while after its page lost the connection (a reload, a closed
browser tab, a locked phone; the same browser tab gets it back, as it was): *Browser shells* in [Options](#options) (5
minutes; 0: 15 seconds). With less than the 5 minutes that a page is kept, the shell's subtab says then that it ended,
with **Start again**; after them the page is loaded anew, without it. It ends with its tab, its web link, or slurp.

**On a touch screen** (a phone, a tablet) each terminal of the page, also the one of a login or of the check of an SSH
connection, has a bar with the keys that the screen's keyboard does not have: `Esc`, `Tab`, `^C`, the arrows (held down they
go on), `|` `/` `-` `~`, and `Ctrl`, which is for the next key: tap it, then `d` (or an arrow: a word further). **Paste**
pastes the clipboard; where the browser does not let the page read it, a field to paste into opens. **Copy**, in a shell,
copies what is seen of it, also scrolled back, as **Copy the screen** does; a line that is wider than the terminal stays one
line. A terminal takes the keys when it is tapped, not by itself: the keyboard would cover the page. While the keyboard is
there, the terminal and its bar have all the room it leaves. A finger scrolls the lines above the screen, and in a
full-screen program (`less`, `vim`, `htop`) what the mouse wheel would. A tab's login keeps its 100 columns, as slurp's
terminal shows the same one: its frame scrolls, with the line it is at in sight. An Android keyboard is asked for no
suggestions there (a passphrase is typed in a terminal too; Firefox does not pass that on to it), and each letter goes to
the terminal at once, also of a word that the keyboard still puts together.

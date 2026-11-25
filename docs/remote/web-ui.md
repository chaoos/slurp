# The web UI

`W` (**This slurp in your browser**) and its web links open slurp as a **web page**: the same slurp as in the
terminal, with its tabs, their connections and their jobs, beside the terminal (both work at the same time), and in
any number of browsers, each with its own view. How a browser gets there (the links, the token, Cloudflare) is in
[One slurp, several views](web-access.md); the terminal page (this very screen in the browser) stays at `/terminal`.

The web UI needs the Python package `nicegui` 4.1 or newer (`pip install "slurp-ui[web]"`). It has no keys of its
own: what the job list, the job window and the array window reach by a key is a button, a checkbox or a link there.
The file windows, transfers, the categories window, the guides and the rest of the terminal's windows follow; until
then a file of a job opens as plain text.

A dialog that asks for something (Notes…, Categorize…, Cancel job's why, Restart, Run array, a progress file, where
a shell opens, which node) closes only by its buttons or Esc, as the terminal's windows: a click beside it leaves it
open, with what you typed. One that only shows something (a file's end, a help, ids to copy) closes also by a click
beside it.

## Shared, and each browser's own

The tabs, their connections and logins, the job lists (one load per tab, for every view), the categories, notes and
the reasons kept for cancelling, a job's checks, the memory watch of a job, and the settings are slurp's: a change in
one browser shows in the others and in the terminal. Each browser has its own view of them: the tab it shows (a new
browser starts on the terminal's), the subtabs it opened, the job list's sort, filter, **Only problems**, marks,
**group arrays** and opened arrays, and its own shells.

Notifications go to the view that caused them; those nobody caused (an automatic reconnect, `connected to …`, a
web link's logins and losses, the rules of the categories, a drive's own events, the warnings slurp's threads log)
go to the terminal and to every browser that shows their tab.

## Tabs and connecting

The app's tabs are in the header, with the dot of their connection (● connected, ◌ connecting or not answering, ○
not connected) and ⟳ while their list loads; next to them the shown tab's connection as the terminal's footer says it
(`● SSH user@host · 21 ms`, `connection lost (…), reconnecting in 5 s`), and while a login fails the link to the
site's status page. A tab without a session shows **Connect** (its list's controls stay: *finished since* and the
scope can be set before). The login is the tab's one login, the terminal's too: it shows in the browser that asked
for it (or when it waits for input, as after an automatic reconnect asking for a passphrase or a code), in a terminal
at the login's size; type in it as in the terminal's pane. **✕** gives up the connection, **Log in again** starts a new
login after a failed one. A browser's Connect does not take the terminal's pane: the terminal shows the login only
once it waits for input. Tabs are added and closed in the terminal (without tabs the page says so).

## The job list

As in the terminal ([The job list](../guide/job-list.md)): the same columns, rows, states (with their symbols) and
texts, arrays as one row (▸ lists the tasks under it, in this browser), the status line, **⟳ 0:42** counting down to
the next refresh (a click: automatic refreshing off or on, for every view), **Reload** (**Abort** while it loads),
*finished since* and whose jobs (both the tab's: they change the list of every view). In place of the keys: a click on
a header sorts by it, the filter field filters as `/` does (`cat:a/b`, `cat:-`), **Only problems**, the checkboxes mark
rows (the header's: all or none; a mark the filter hides stays), **Categorize…** for the marked ones. A click on a row
opens the job (or the array) in a subtab of this browser's, next to **Jobs**; ✕ closes it.

## A job

The job window's sections, in its order ([The job window](../guide/job-window.md)), each loaded with the tab's
connection; the view counts down to its own next reload (only while it is shown):

- **The bar**: Reload, **Cancel job** (with why, kept with the job as in the terminal), **Restart job**, **Run array**
  (another range, checked as you type), **Array** (its view), **Shell…** (a shell on a node of the running job, in a
  subtab of its own), **Notes…** (Markdown), **Categorize…**.
- **Its details**: a click on the array opens it, a kept reason's `job N` opens that job (an array's: the array).
- **Its notes**, with their web addresses as links (they open in a new browser tab).
- **Checks**: the findings (each with why it matters, how to fix, **Copy** of a fix, **Go to line**, **Mute … everywhere**),
  the checked script read only with the lines of the findings marked, **Check** again, **Placement**, **Fixed copy…**
  (the safe fixes as a diff, then **Write**), **What changed** (against the last run that worked), **Rule catalogue**.
  A check is shared by the job's views: the latest one shows wherever the job is open.
- **Diagnostics**: **Query runtime diagnostics…** (one query, or repeated: the memory watch, shared with the terminal,
  its CPU and GPU memory over time as plots).
- **Progress**: the bar and its line, **Progress file…** to choose another file (or **Use stdout**).
- **Files**: a file opens at its end, read only and plain; a directory lists its entries; a binary file says it is
  one. sacct's fields of the job and its steps open the same way.
- **Steps**: a click on one shows all its fields.
- **Run on the nodes of the job** (a running one): the command, the node, **Run**, the presets; the output read only.

## An array

As the terminal's array window: the overview (tasks by state, node hours, queue waits, run times), **by state**
(each state's task ids, a click on one opens that task; **⧉ Copy ids**, **⧉ Copy all ids**), the tasks with their
progress (a click on a header sorts), **⊘ Cancel pending tasks** and **⊘ Cancel the whole array** (with why), Reload
and its countdown, **?** for what it shows. Copying uses the browser's clipboard where the browser lets the page (over
https and on localhost); elsewhere a dialog shows the ids (or the fix, or the screen) to copy by hand.

## Shells in the browser

**Shell on the cluster** (next to the subtabs) opens a shell on the tab's login node in a subtab of this browser's
(asked where, as in the terminal), **Shell…** of a running job one on a node of the job. They are this browser's own,
not the terminal's: **Start again** after it ended, **ⓘ Help** (copying and pasting, the keys a browser keeps for
itself, **Copy the screen**), ✕ closes it. A shell stays a while after its page goes (a reload of the same browser
tab gets it back, as it was): *Browser shells* in Options (5 minutes; 0: it ends with its page). It ends with its tab,
its web link, or slurp.

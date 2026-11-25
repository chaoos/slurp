# The web UI

`W` (**This slurp in your browser**) and its web links open slurp as a **web page**: the same slurp as in the
terminal, with its tabs, their connections and their jobs, beside the terminal (both work at the same time), and in
any number of browsers, each with its own view. How a browser gets there (the links, the token, Cloudflare) is in
[One slurp, several views](web-access.md); the terminal page (this very screen in the browser) stays at `/terminal`.

The web UI needs the Python package `nicegui` 4.1 or newer (`pip install "slurp-ui[web]"`). It has no keys of its
own: what the job list, the job window, the array window and the file windows reach by a key is a button, a checkbox
or a link there.
The Transfers tab is there with its list (see [Transfers](#transfers)); a transfer's own view, the wizard and the
endpoints follow, as do the categories window, the guides and the rest of the terminal's windows.

A dialog that asks for something (Notes…, Categorize…, Cancel job's why, Restart, Run array, a progress file, where
a shell opens, which node) closes only by its buttons or Esc, as the terminal's windows: a click beside it leaves it
open, with what you typed. One that only shows something (a file's end, a help, ids to copy) closes also by a click
beside it.

## Shared, and each browser's own

The tabs, their connections and logins, the job lists (one load per tab, for every view), the categories, notes and
the reasons kept for cancelling, a job's checks, the memory watch of a job, and the settings are slurp's: a change in
one browser shows in the others and in the terminal. Each browser has its own view of them: the tab it shows (a new
browser starts on the terminal's), the subtabs it opened, the job list's sort, filter, **Only problems**, marks,
**group arrays** and opened arrays, and its own shells. The transfers and their endpoints are slurp's too; a
browser's own are whether it shows the Transfers tab, the subtabs it opened there, the sort of the list and the row
chosen in it.

Notifications go to the view that caused them; those nobody caused (an automatic reconnect, `connected to …`, a
web link's logins and losses, the rules of the categories, a drive's own events, the warnings slurp's threads log)
go to the terminal and to every browser that shows their tab. What a transfer says on its own (a run ended: `done`,
`failed: …`, `paused`) goes to the terminal and to every browser, whatever it shows.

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
- **Its notes**, with their web addresses as links (they open in a new browser tab) and the paths in them that exist
  (looked up against the job's directory, your home and the job's variables, as in the terminal: they open in slurp).
- **Checks**: the findings (each with why it matters, how to fix, **Copy** of a fix, **Go to line**, **Mute … everywhere**),
  the checked script read only with the lines of the findings marked, **Check** again, **Placement**, **Fixed copy…**
  (the safe fixes as a diff, then **Write**: the copy opens in the script view), **What changed** (against the last run that worked), **Rule catalogue**.
  A check is shared by the job's views: the latest one shows wherever the job is open.
- **Diagnostics**: **Query runtime diagnostics…** (one query, or repeated: the memory watch, shared with the terminal,
  its CPU and GPU memory over time as plots).
- **Progress**: the bar and its line, **Progress file…** to choose another file in the file picker (see below), or
  **Use stdout**.
- **Files**: each in its view, in a subtab of its own (see [Files and directories](#files-and-directories)):
  stdout, stderr and the progress file at their end, followed while the job runs; other files at their top; a
  directory in the directory window; a binary file says it is one. sacct's fields open in the pager too, with **Run
  again** and **Watch**.
- **Steps**: a click on one shows all its fields (in the pager).
- **Run on the nodes of the job** (a running one): the command, the node, **Run**, the presets; the output in the
  pager, with **Run again** and **Watch** (a command run again shows in its subtab).

## An array

As the terminal's array window: the overview (tasks by state, node hours, queue waits, run times), **by state**
(each state's task ids, a click on one opens that task; **⧉ Copy ids**, **⧉ Copy all ids**), the tasks with their
progress (a click on a header sorts), **⊘ Cancel pending tasks** and **⊘ Cancel the whole array** (with why), Reload
and its countdown, **?** for what it shows. Copying uses the browser's clipboard where the browser lets the page (over
https and on localhost); elsewhere a dialog shows the ids (or the fix, or the screen) to copy by hand.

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

**Download** (on a file's row) saves the file on the computer of the browser that clicked, from the cluster, of any
size: it is read in parts with the tab's connection and passed on through slurp as it comes, nothing of it is kept on
the machine slurp runs on. A download that breaks off (the connection lost) ends as failed in the browser, never as
a shorter file. Directories are not downloaded. The link the browser fetches works once, for a minute, only for the
page that asked and through its web link.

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
following**); **Reload** reads it again, **Download** brings it to this computer. A text that can be run again has
**Run again** and **Watch** (again every 5 s while it is shown). A click on a word that names a file or a directory
(relative to the job's directory or the file's) opens it.

**A Markdown file** (`.md`, `.markdown`, `.mdown`, `.mdx`) is shown rendered (its first MiB), with its contents beside
it (a click on a heading goes there) and **Reload**. A web address in it opens in a new browser tab, a link to a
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
Reload and ✕ ask before unsaved changes are lost, and the browser asks before the page goes with them. **Edit outside**
opens your `$VISUAL` or `$EDITOR` in a shell of this browser's. **Test** asks Slurm whether it accepts the script and
when it would start (`sbatch --test-only`); **Submit…** shows the `sbatch` command to edit, with an **Array** range
written into it, submits it in the script's directory and loads the tab's job list again; **Fixed copy…** writes a
copy with the safe fixes next to the script and opens it. A change of the file (saved elsewhere) is checked again by
itself. All of it runs with the connection of the tab the browser shows.

**A core dump** (an ELF core file) opens in the core view: what it is from (the program, its command line and its
directory, read with `gdb --batch`), its size and date. **Open with GDB** shows the GDB command, editable (with the
program, if it is still there), and runs it in a shell of this browser's, in a subtab of its own, where the terminal
runs it in its shell pane.

## Transfers

**Transfers** is always the first tab in the header ([Transfers](../guide/transfers.md)), also while there are no
transfers yet, labelled as the terminal's (`⇅ Transfers · 1 running · 42 %`, `· 2 waiting`). While a browser shows it,
the header says `Transfers` and what runs (`⇅ 1 · 42 % · 12.0 MiB/s`) in place of a tab's connection. A new browser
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

Not there yet: **New transfer** and **Edit…** (the wizard), a transfer's own view (its subtab shows its name, its
state and the picture of how its data flows), *your login* of a direct route, and **Endpoints**. Each says so; they
are in slurp's terminal.

## Shells in the browser

**Shell on the cluster** (next to the subtabs) opens a shell on the tab's login node in a subtab of this browser's
(asked where, as in the terminal), **Shell…** of a running job one on a node of the job. They are this browser's own,
not the terminal's: **Start again** after it ended, **ⓘ Help** (copying and pasting, the keys a browser keeps for
itself, **Copy the screen**), ✕ closes it. A shell stays a while after its page goes (a reload of the same browser
tab gets it back, as it was): *Browser shells* in Options (5 minutes; 0: it ends with its page). It ends with its tab,
its web link, or slurp.

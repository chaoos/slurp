"""The web UI's wording of the help of each view (helptexts.py: the terminal's, VIEW_HELP), of what is true everywhere
and of About slurp: controls and clicks, never keys; the web's layout (the header, its ☰ Menu, the subtabs with ✕,
the ? of each view), never the terminal's (the pane on the right, the footer). Each text is a draft for Roman
(tasks/m5-maps/HELP-DRAFTS.md). A view without an entry here shows the terminal's text, marked as not yet reworded."""

REFRESH = """It refreshes by itself every 60 s (`"refresh_seconds"` in the config): **⟳ 0:42** at the right of its bar counts
down to it; a click there switches automatic refreshing off (**⟳ off**) and on again, for the job list, the job view
and the array view (kept).""" # (the job list's, the job's and the array's: the terminal's says it in each)
RELOAD = "**↻ Reload** (on a phone: pull the view down)" # (web/pull.py)

WEB_HELP = { # view key (helptexts.VIEW_HELP's, or helptexts.WEB_VIEWS') -> (title, Markdown)
  # ---- the job list and a job
  "MainScreen": ("Job list", f"""
Your queued and running jobs and those that ended recently, of the tab's cluster.
{REFRESH} {RELOAD} reloads at once.

- **Columns:** a click on a header sorts by it (again: the other way). **Progress** comes from `n/N` lines in the
  output (or `M%`, 0 to 100, in lines without one); **Done: current pace** estimates the end at the recent rate (the
  job view too; at the average rate since the start while there are too few updates for that).
  **Checks** shows errors ✖ and warnings ⚠ the checks found for the job; **Err** marks error files that are not empty.
- **Arrays** with ten or more tasks are one row: its state is the mix of the tasks' states (`30R 10PD 100CD`).
  **▸** lists the tasks under it, a click on its row opens the array view. **group arrays** switches grouping off and
  on.
- **Loading:** the list shows as soon as Slurm answers; commands, error files, progress and checks follow (spinners).
  **↻ Reload** reloads; while a load runs, **⊘ Abort** is there instead (on a phone too) and aborts it. **finished
  since** chooses how far back ended jobs are listed (or a time typed beside it, `3d12h`), the list next to it whose
  jobs (yours, an account's, all your accounts').
- **☰ Menu** at the left of the header has what slurp does for the tab: the job list, Health, Quota, old files in
  scratch (what the purge would take), Interactive job, New job script, Categories, Open on a phone, the guides, the
  rule catalogue, Options, Check for updates, About. Beside the subtabs (on a phone: in **⋮** there): **Shell on the cluster** (in
  this page, or from your own terminal), **Open a directory…** (home, scratch, project, … or a path), **Map a
  directory…** (the login directory as a drive, on the machine slurp runs on or on yours); at the right of the header
  (on a phone: in ☰ Menu) **This slurp in your browser…** (from anywhere, through a link).
- **Categories**, like folders (`project X/production runs`): the checkbox of a row marks it (the header's: all or
  none), **Categorize…** puts the marked jobs in a category, an existing one or a new one. The **Category** column
  shows it (sort by it with a click); the filter with `cat:project X` lists only that category (`cat:-`: the jobs in
  none). The Categories view (☰ Menu → Categories) has the tree, the numbers of each (node hours, …) and its jobs, also old ones.
- **Kept list:** the list of the last load is kept on the machine slurp runs on. When the cluster cannot be reached
  (or before it answers after a start) that one is shown, and the status line says it may be outdated; categorizing
  still works, the changes go to the cluster with the next load.
- **New job script…** writes a new job script from a template; **Only problems** shows only the jobs with problems;
  the filter field filters by any text.
- **On a phone** a job has two lines: its name and its state, under them the rest. The columns' names over the list are
  swiped, a tap on one sorts by it; the nodes, the start, the end and the command of a job show while it is sorted by
  them. **finished since**, whose jobs, **group arrays** and **Only problems** are behind the button beside the filter
  field (coloured while one of the first three is not as usual; **Only problems** stays beside it while it is on);
  **New job script** is in ☰ Menu.
"""),
  "JobScreen": ("Job view", f"""
Everything about one job.
{REFRESH} {RELOAD} reloads at once.

- **Category:** a click on it opens the categories view at that category, in a subtab of its own.
- **Cancel job** asks why (a list of the usual reasons, or your own words); the reason is kept with the job and shown
  here (**Cancelled because**) and in the categories view.
- **Notes…**: notes of the job, in Markdown (what this run was for, what came out); shown rendered under its
  details. Kept on the cluster with the categories, so slurp on the login node sees them too.
- **Array** (a task of an array): a click on it opens the view of the array, in a subtab of its own.
- **Buttons:** ↻ Reload (the job, its files and progress from the cluster again), Cancel job, Restart job (the
  original submission, another array range, or an edited command; with the environment and script it was submitted
  with, if the cluster kept them), Run array, Array (the view of its array, in a subtab of its own), Shell… (a running
  job: on which of its nodes, in slurp or your own terminal), Notes…, Categorize… (the job in a category).
- **Info:** state (with the pending reason or exit code), account, partition, nodes, times, node hours, the command.
- **Checks:** what is wrong or could be better with the script and the job, most severe first; open an entry for why
  it matters and how to fix it, and its rule in the catalogue. **☑ Check** runs all checks again: first the record,
  paths, quota and logs, then (a few seconds later) the script's environment: its setup replayed on the login node
  after a fresh login, the programs found and their libraries. **Placement** (running jobs) shows where tasks and
  threads run; **Fixed copy…** writes a copy of the script with the safe fixes; **What changed** (failed jobs)
  compares with the last run that worked; **Rule catalogue** opens the catalogue. Under them the script they checked,
  the lines with findings marked.
- **Diagnostics** (running jobs): **Query runtime diagnostics…**, on a node of the job or all of them: its memory, CPU
  and GPU use and load, I/O, local disks and busiest processes, in a window over the job (**↻ Again** measures
  again); the CPU and GPU rows show its memory (MiB/GiB, as `free -h` and `nvidia-smi`). Repeated memory queries with
  plots (every 1 to 60 min: the list above the plots).
- **Progress:** the latest `n/N` (or `M%`) line with an estimate of the end (a job that ended: where its file got to
  and how it ended); its **?** explains what it needs and how the estimates are made; **Progress file…** picks another
  log file.
- **Files:** output, error, script, working directory and files the job names; a click opens one.
- **Steps** of the job: a click opens one with all its fields. **Cancel** in its row ends a step that runs (after
  asking): the job goes on with the rest of its script. For a running job **Run on the nodes of the job** (a command on
  every node, or one: **Run**).
"""),
  "ArrayScreen": ("Array view", f"""
One job array as a whole.
{REFRESH} {RELOAD} reloads at once.

- **Overview:** what it is, how many tasks in which state, node hours, queue waits and run times.
- **By state:** the task ids of every state (ended ones also by exit code, pending ones by reason), compressed for
  copying (**⧉ Copy ids**; **⧉ Copy all ids**: all of them); a click on an id opens that task's job view, in a subtab
  of its own.
- **Tasks:** every task with its progress bar; a click on a header sorts, a click on a task opens it (in a subtab).
- **⊘ Cancel the whole array** or **⊘ Cancel pending tasks** (after asking). **↻ Reload** reloads.
"""), # (the array view's own help since M3, in the words of the others now)
  "CancelScreen": ("Cancel a job", """
Cancelling cannot be undone; the dialog shows the `scancel` command. It also asks **why** (you may also not say):
submitted twice (name the one that stays: a searchable list of the job list's jobs, those that look the same
first, ★; a click selects one), the program hangs, wrong resources or account, a job it depends on failed (with how
Slurm does that for you: `--dependency=afterok`, and **Dependencies in the guides**), a bug, wrong input, replaced by a
newer job, too slow, out of memory or quota, waits too long, a problem of the cluster, not needed any more, a test, or
your own words. **Details** add to any of them. **Do not cancel** leaves the job as it is.

The reason is kept with the job, on the cluster (next to the categories): the job view (and the array view) show it,
with the other job as a link, and the categories view has a column for it.
"""),
  "RestartScreen": ("Restart job", """
How to submit the job again: as it was submitted (with its original environment and script, if the cluster kept
them: the two checkboxes), only the array ids that failed, or a custom command (editable). **Submit job** submits it.
"""),
  "RunArrayScreen": ("Run array", """
Submits the array again with another range (start, stop, step). It says which ids that is (the first and the last:
with a step the last is not always stop) and warns when the range covers tasks that are running, queued or
completed. **Submit array** submits it.
"""),
  "NotesScreen": ("Notes", """
Notes of a category or a job, in Markdown: `# headings`, `**bold**`, `- lists`, `` `code` ``, `[links](https://…)`.
The categories view (under the numbers of the category) and the job view (under its details) show them
rendered, with web addresses and the paths in them that exist on the cluster (`/scratch/…/out.log`, `~/input.dat`,
`$SCRATCH/run`, `logs/run.out` from the job's directory, also with `:line` or in `code`) as links: a click opens the
page in a new browser tab, or the file or directory in slurp. **Save** keeps them with the categories (on the
cluster); empty: no notes.
"""),
  "CategorizeScreen": ("Categorize", """
Put the jobs in a category: pick one in the tree, or type a new one (`a/b` makes b in a, and a if it is new), then
**Put in the category**. An array goes in as a whole, with all its tasks. **Take out of its category** leaves them in
none.
"""),
  "PlacementScreen": ("Placement", """
Where the tasks and threads of the running job are, node by node and NUMA domain by NUMA domain: **bound** are the
CPUs a task may run on, **now** where its threads are at the moment; letters are tasks, `#` means several tasks share
a CPU, `·` none. The GPUs of each domain and who uses them are listed under it. Problems (shared cores, unbound
tasks, tasks spread over domains, GPUs of another domain) are named at the top and become findings of the job's
checks. **↻ Refresh** (on a phone: pull it down) asks the nodes again. The **NUMA guide** (the link under the map)
explains the background.
"""),
  "DiagnosticsScreen": ("Runtime diagnostics", """
What a running job does now on a node (or all its nodes), measured over one second by a step of the job (`srun
--overlap`): **↻ Again** (on a phone: pull it down) measures again.

- **Memory:** the job's cgroup (what Slurm counts against `--mem`) and its limit, with the page cache in it;
  out-of-memory kills (red) and how often it hit its limit; its processes' PSS and RSS; the node as `free` shows it;
  swap.
- **CPU:** how many of the job's CPUs are busy (yellow: most are idle), the node's use and load average.
- **GPUs:** the used memory of all GPUs of the node, the job's processes' where known; per GPU its memory, how busy it is (yellow: hardly), memory bandwidth,
  temperature, power and its limit, clock (`nvidia-smi`; `rocm-smi` on AMD).
- **I/O** of the job (read and written per second), the **local disks** (`/tmp`, `/dev/shm`, which counts as memory,
  `$TMPDIR`), and its **busiest processes** (CPU %, memory, threads, state: `D` waits for I/O).

Memory in binary units (MiB, GiB), as `free -h` and `nvidia-smi` show it.
"""),
  "NodeChoiceScreen": ("On which node", """
The node of the job to query: all of them (the default) or one, a click selects one; **Query** measures there, **Cancel**
does nothing.
"""),
  "FilePickScreen": ("Choose a file", """
A directory of the cluster, to choose a file from (the progress file of a job, …), or of the machine slurp runs on (an
identity file of an SSH connection: nothing of it is shown). A click goes into a directory, or selects the file;
**↑ Up** goes up; the path at the top can be typed, to go there (`~` is your home); **↻ Reload** (on a phone: pull it
down) lists the directory again (new files, ones gone; the file selected stays); the filter keeps the files whose
names contain what you type, or match a pattern (`run_123*.log`, `step_??.out`, `*.[oe]*`); directories stay listed,
and the filter stays when you change directory. Under the list: the end of the file selected, and (the progress file)
whether slurp finds progress in it (`n/N` or `M%`). **Choose** takes it, **Cancel** does not.
"""),
  # ---- the files of a tab, scripts
  "FileScreen": ("Text file", """
A text file (or command output) of the cluster, read in parts. Where it opens depends on where it is opened from:
a job's output, error and progress file (the job view, the job list's Err) at its end, followed while the job
runs; everything else (the directory view, a path in a text, files of the script) at its top, not followed.

- **A large file works like `less`:** it is never read as a whole. A window of it (4 MB at most) is shown;
  scrolling past its top or bottom reads the part before or after (1 MB each, the farthest part goes). **Top** /
  **Bottom** the file's start and end, **Go to** a line (`12000`) or a place in it (`50%`), typed in the field beside
  it. The line above the text says which lines and how far into the file; the line numbers are the file's (counted on
  the cluster for a part in the middle).
- The search field searches (in the part shown, then the rest of the file, on the cluster), **Next** / **Previous**
  the next and previous match.
- **Follow** shows what is appended, like `tail -f` (**Stop following** ends it); a command's output has **Run again**
  (on a phone: pull it down from its top; a command you typed is asked about first) and **Watch** (it runs again every
  5 s).
- Paths and `file:line` references in the text open with a click.
- **↻ Reload** (on a phone: pull it down from its top) reads it again; **Download** saves the file on this computer.
"""),
  "DirScreen": ("Directory", """
A directory of the cluster.

- The path at the top is a field: type a path there to go to it (`~` is your home). The buttons next to it go to your
  home, scratch, project, … (`$SCRATCH`, `$PROJECT`, `$STORE`, `$WORK`, those set on the cluster).
  **Shell here** opens a shell in a subtab that starts in this directory (your login shell, on the cluster).
- A click opens an entry: folders here (**← Back** goes back), files in a subtab of their own (the directory stays),
  in the matching view (text, Markdown, HDF5, core dumps, batch scripts in the script view with their checks). A file
  open already: its subtab. **Download** in a file's row (on a phone an icon at its right edge) saves it on this
  computer.
- The columns: size, time, the permissions as `ls -l` shows them (a `+` when there are extended ACL entries), owner
  and group, **You**: what you cannot do (**no read** in red: you cannot read the file or list and enter the
  directory; **no write** in yellow), as the cluster answers for you (groups and ACLs count), and the extended ACL
  entries (`u:bob:r-x`: user bob, `g:` group, `m:` mask, `d:` default for new entries). The line above them shows
  the same of the directory itself.
- A click on a header sorts by that column; **Hidden files** shows hidden files.
- The search field searches by name: a part of the names or a pattern (`*.out`, `run_?`), any case. Here, as you type;
  with **Subdirectories** in all directories below, in the background: the results come in as they are found (with
  their paths from here), the view stays usable, and it stops at 5000. **Stop** stops a search that runs; an empty
  field shows the directory again.
- `../` (the first row) goes to the parent; **Follow** lists it again every few seconds; **Reload** (on a phone: pull
  the view down) reloads.
"""),
  "OpenDirScreen": ("Open a directory", """
Which directory of the tab's cluster to open, in a new subtab (each time another one): your home (the default),
your scratch, project, … (`$SCRATCH`, `$PROJECT`, `$STORE`, `$WORK`, those set on the cluster), or a path typed in the
field below (`~/…` and relative paths are in your home). **Open** opens it, **Cancel** does not.
"""),
  "MarkdownScreen": ("Markdown", """
A Markdown file, rendered, with its table of contents beside it (click a heading to go there; on a phone:
**Contents**). Links to other files open them; web addresses open in a new browser tab. **↻ Reload** (on a phone:
pull it down from its top) reads it again.
"""),
  "CoreScreen": ("Core dump", """
A core dump: which program crashed, with which signal, when, on which node (from the ELF notes, read with GDB), and
how likely it belongs to the job. **Open with GDB** suggests the command (editable) and runs it in a shell subtab.
"""),
  "GdbCommandScreen": ("GDB", "The GDB command for the core dump, editable; **Run in a shell** opens it in a shell subtab."),
  "ScriptScreen": ("Batch script", """
A batch script with the findings of the checks below it.

- Every finding opens to show why it matters, how to fix it (with a snippet to copy: ⧉ beside it), the rule in the catalogue,
  **Go to line**, and Mute (**Mute … everywhere**, or **Mute … in this script** with a `# slurp: ignore` comment).
- **Explain** writes after every `#SBATCH` line what Slurm makes of it: units, per node, the paths of the logs,
  IGNORED after the first command.
- **Check** runs all checks: the script, its paths, programs and quota on the cluster at once, then its
  environment a few seconds later: the setup lines (module loads, sources, exports; never the job's commands) replayed
  on the login node after a fresh login (in the job's uenv, `--uenv` and `--view`, if it has one), the programs found
  and their shared libraries (`ldd`). Opening and saving the script run it too; while you edit, Check checks the
  edited text, saved or not.
- **Edit** makes the script editable right here: the checks follow as you type (the script, and its paths and programs
  on the cluster), Go to line jumps into it, **Save** saves, **Reload** reads the file into the editor again (asking
  about unsaved changes), **Done** stops editing (asking about unsaved changes, as does closing the subtab; leaving
  the page, the browser asks, but not an iPhone's: save first). Save asks before it overwrites a file that something
  else changed meanwhile. **Edit outside** opens your own `$VISUAL`/`$EDITOR`, in a shell subtab: also for a script
  that is longer than 1 MB or not all UTF-8, which is not edited here (the status says so).
- **Reload** (on a phone: pull the view down, while you edit at the buttons over the text) reads the script from the
  file again and checks it, also while you edit (the editor gets the file, and you go on editing).
- **Test** asks Slurm whether it accepts it and when it would start (`sbatch --test-only`). **Fixed copy…** writes a
  copy with the safe fixes. **Submit…** shows the `sbatch` command to edit (after naming the errors found); **Array**
  makes it an array job (`1-100`, `0-9:2`, `1,5,7`, `%50`: at most 50 at a time), written into the command's
  `--array`. **Rule catalogue** opens the catalogue.
- On a phone **Explain**, **Edit outside**, **Fixed copy…** and **Rule catalogue** are in **⋮**.
"""),
  "SubmitScriptScreen": ("Submit a job script", """
The `sbatch` command that submits the script, in its directory: edit it as you like (more options, a dependency,
`--begin`, …); the first word stays `sbatch`. **Array (task ids)** makes it an array job: task ids like `1-100`,
`0-9:2` (every 2nd), `1,5,7`, and `%50` for at most 50 at a time. The range writes the command's `--array` (the rest of
the command stays as you edited it); empty: one job, or the array the script asks for itself. It says how many tasks
that is and which ids, the first and the last (with a step the last is not always the end: `1-100:2` ends at 99, said
in yellow), and warns when the script never uses `$SLURM_ARRAY_TASK_ID` (every task would do the same). **Submit** is
red when the checks found errors; **Cancel** does not submit.
"""),
  "FixPreviewScreen": ("Fixed copy", """
The fixes that are safe to make automatically, as a diff against the original: line endings, ignored `#SBATCH` lines
moved up, job ids in log names, thread and binding settings, `module purge`, `wait`, … **Write** (with the copy's
name) saves them as a copy (the original stays) and opens it. Fixes that need your decision (memory units, time
limits, paths) are not made.
"""),
  "ConfirmScreen": ("Confirm", "Confirm the action named with its button, or **No**."),
  # ---- shells
  "ShellChoiceScreen": ("Shell", """
Where the shell opens: **In slurp** (a subtab with a terminal, in this page), or **From your own terminal…** (a link:
an ssh command and a password for the terminal on your machine, through a relay).
"""),
  # ---- transfers
  "TransfersScreen": ("Transfers", """
The transfers of data between the tabs (clusters, or the machine slurp runs on): the first subtab of the **Transfers**
tab, at the left of the header's tabs. Each row: its name, from where and to where (each tab with a dot for its
connection, and its path, a long one shortened in the middle: /very/long/…/in/its/path; several sources: the first
and +n), what moves the data (rsync, rclone, Globus), its route and where it runs, its state, how far it is, its rate
and the time left, and when it runs next (or when it ran last). A click selects a row; the lines below say more of it
(why it waits, how it failed, its full paths). **Endpoints** (the subtab beside it) lists where data can come from
and go to. **Open** (or a click on its name) opens its subtab with everything about it. A click on a column's header
sorts the list by it (▲), another click the other way (▼); by State the running ones come first. **Reload** (on a
phone: pull the list down) asks again now (also automatically, counted down at the right of the bar as in the other
views; a click there turns it off and on): the runs on the clusters and at Globus, and the S3, SMB, WebDAV and Globus
endpoints.

**New transfer** sets one up in a wizard. For the row selected: **Pause** (a transfer job is cancelled for it: slurp
asks first), **Continue** (rsync goes on where it stopped: what is there is not copied again), **Run now**,
**Edit…** (its settings, in the wizard), **Delete** (its settings and history; the files stay).
"""),
  "TransferScreen": ("A transfer", """
One transfer: its state at the top, in big (RUNNING with how far and how long, PAUSED, WAITING and for what, QUEUED,
DONE, FAILED and why, …), the source and the destination as cards (the endpoint, its state, e.g. ● connected or
○ needs login, its paths, and a button for what it needs: Connect, Open its tab), whether both sides are in sync
(● in sync, ● not in sync with what is left, ○ not known: from the newer of the last check and the last run that ended
well, and when), how the data flows (a picture: the tabs as boxes with their connections, slurp between them for the
relay; on the arrow push, pull, relay or the same filesystem; under each box what runs there; while it runs a dot
moves along the arrows), the paths on the cards (links: a click opens one in the tab of its cluster, a folder as a
directory view, a file in its view, a file that cannot be shown or a pattern such as `*.log` as its folder searched
for it, a destination not there yet as the nearest folder that is), how far it is (bytes, rate, time left, files; for
the relay also the rate through slurp), the file it copies now, its rate over time, what happens if slurp closes (in
slurp: it stops as paused and Continue goes on; detached on the cluster or as a transfer job: it goes on without
slurp), the errors rsync reported for single files, **Runs** (how many times it ran, how they ended, the last one; a
click: the list of its runs), what the check found (**Check again** checks it anew as it is set up: what remains,
both sides, the routes; not while a run goes on), and its log.

**Pause** stops the run; rsync keeps the half-copied file in `.slurp-partial` and the next run goes on from it.
**Continue** is there only for a transfer paused mid-run: it goes on where it stopped. A transfer runs when you click
**Run now**, which waits until every endpoint it needs is connected (its tooltip names what is missing; on a phone a
line under it).
A transfer job is cancelled for it (it loses its place in the queue): slurp asks first, and **Continue** submits a
new one. **Edit…**, **Its job** (the job view of its transfer job), **Copy as a command** (the rsync line of a run, or
its `sbatch --wrap`, to put into scrontab or cron yourself: slurp has no schedules), **Delete**. A transfer is
idempotent: running it again copies only what is missing or changed, and nothing is ever deleted on the destination.
With an S3 endpoint (rclone): **Verify** (`rclone check`: is everything of the sources on the destination, the
same?), and a file half copied when it was paused starts over at Continue.
"""),
  "TransferRunsScreen": ("Runs of a transfer", """
Every run of the transfer, the last first (the history keeps the last 50): its number, when it started and ended, how
long it took, how it ended (done, done with errors, paused, failed, interrupted), how much it copied, how many files,
its rate, the route and where it ran (its job, the host), and why it ended so. A click opens a run's details;
**← Back** goes back to the transfer.
"""),
  "TransferRunScreen": ("A run of a transfer", """
One run: when it started and ended and how long it took, how it ended and why, what it copied (of how much), its
average rate, the route and where it ran (its transfer job, the login node, its folder on the cluster), the sources and
the destination, its options, rsync's statistics (files, how many it copied, sizes, bytes sent and received), the
errors rsync reported for single files, and the events of the run. **Its job**: the job view of its transfer job.
**← Back** goes back to the list of runs.
"""),
  "TransferWizard": ("Transfer data", """
Sets up a transfer in five steps; **Next →** waits until a step is complete (its tooltip says what is missing; on a
phone a line over it). The steps at the top can be clicked: any step whose steps before it are complete. Editing a
transfer (**Edit…**), every step is a click away and the buttons are **Cancel** and **Save**: Save keeps the changes
(nothing starts now) once every step is complete; its tooltip says what is missing. An endpoint that is not connected
does not hold it up: its paths stay as they are (they can be changed once it is connected), the options, the route
and where it runs can be changed, and the check is not run again (what the last one found stays; Run now checks
first).

1. **Source**: an endpoint (the machine slurp runs on, or a tab, with its state; **Connect** or **Log in in its tab**
   when it needs it) and one or more files or folders there (**Browse…**: the checkboxes mark several; or type a path),
   or patterns such as `/path/to/dir/*.h5` (typed, or in Browse… the pattern field, which shows its matches, and
   **Choose the pattern**): each match is copied. Braces as bash's: `run_{1..1000..20}`, `{in,out}/*.h5`,
   `step_{001..100}` (one line, all its paths; at most 10,000; no `$(…)`, no variables). Each is copied into the
   destination folder under its own name. Each shows what it holds, counted on its tab in the background (its size,
   files, folders, links), and in all.
2. **Destination**: an endpoint and a folder there (created if it is not there), with its home, scratch, project, …
3. **Options**: how rsync copies, the same at every run: checksums (they read every file on both sides at every run,
   also when nothing changed: the estimate counts it), compression (used only on the relay), a speed limit in MB/s.
4. **Route**: slurp checks both sides and changes nothing: rsync on both, the paths, what remains to copy (an rsync
   dry run), the room there (free space, quota, a scratch that is purged). Each route is a choice that shows what its
   check found, as it comes: ✓ passed (its speed, an estimate; the recommended one is chosen), ! only with the
   temporary key, ✗ failed (why): the same filesystem (a marker file, removed at once), direct (one cluster logs in to
   the other by itself), the relay through slurp (always possible). Any route will do (also one that failed, or is not
   checked yet: **Run now** checks first and runs only if it passes). For large transfers it suggests Globus or a
   similar service, where both sites offer it. A picture shows how the data flows (push, pull, relay through slurp,
   the same filesystem, where rsync runs), the bandwidth measured under its arrows and the estimate below it (with
   checksums: their time too). A direct route as a transfer job is checked from a node of its partition too (srun):
   refused there, it says so (Next goes on: Run now checks again). As a transfer job: its account (a list of yours
   there to choose from; a field where none can be found), and its batch script tested with `sbatch --test-only` as
   soon as it is chosen and when its partition, time limit or account change: when and where it would start, or
   Slurm's error (a warning: Next goes on, Run now says it again). Below: where it runs (in slurp; detached on the
   cluster's login node; as a transfer job where the site has a transfer partition, e.g. xfer). A direct route asks,
   under the routes, **how it logs in**: by itself; with a **temporary key** (made on the cluster that runs rsync, only
   its public half on the other: rsync only, expiring; with rrsync there only in the transfer's folder, one way); or
   **with your login now** (a password, a one-time code: **Log in now…** opens a terminal on that cluster, the
   connection stays open there until 2 hours unused; not as a transfer job). Each with what it means; the picture shows
   it. slurp never copies your own keys or passwords to a cluster.
5. **Summary**: a name, everything chosen, the estimate, what happens if slurp closes; **Add**: the transfer is
   added and runs each time you click **Run now**.
"""),
  "TransferLoginScreen": ("Your login to the other cluster", """
A terminal on the cluster that runs rsync of a direct route, on the login node slurp is connected to (rsync runs
there too): it logs in to the other cluster. Answer what that one asks (a password, a one-time code, a host key);
slurp keeps nothing of it. Once logged in, the connection stays open on that login node until it has been unused for
2 hours (or **Disconnect** in the transfer's subtab), and the window closes by itself (✓ connected).

- **Again**: log in once more (after a typo, a code that expired).
- **Close**: stop.

While it is open, root on that cluster, and your own programs on that node, could use the connection too.
"""),
  "PickPathsScreen": ("Choose paths", """
A folder of a tab: a click goes into a folder (**↑ Up**: the one above), the path at the top can be typed, to go
there, the buttons go to home, scratch, project, … To copy: the checkboxes mark files and folders (a click on a file
marks it too), **Choose the marked** takes them; **Choose this folder** takes the folder shown; a pattern in the field
below (`*.h5`, `run_??.out`) shows its matches in the list, and **Choose the pattern** takes it: each match is copied.
Choosing the destination: **New folder…** makes a folder in the one shown (its name, then **Create**) and goes into
it, for **Choose this folder** (on a tab, Globus, S3, SMB or WebDAV; on S3 a folder is there once files are in it).
"""),
  "EndpointsScreen": ("Endpoints", """
Where transfers take data from and put it: the machine slurp runs on, every tab (a cluster tab is an endpoint by
itself, as long as it is open), S3 buckets, SMB shares, WebDAV folders and Globus collections. Each row: its name, its
kind, where it is (a tab linked to a Globus collection: which), its state (● connected, ○ needs login, connecting,
needs you, tab not open; Globus: not set up until you log in, expired or needs consent: log in again) and how many
transfers use it. A click selects a row; for it: **Connect** logs in (a tab: in its tab; Globus: the Globus login if
there is none, then a test), **Disconnect**, **Test**, **Edit…** (a cluster tab: its SSH settings; a Globus
endpoint: its collection; S3, SMB, WebDAV: its settings and secrets), **Globus link…** (a cluster tab: the Globus
collection of its site), **Delete** (refused while transfers use it; its keys leave the keyring too; a tab goes away
when it is closed). An S3 endpoint is "not set up" while the keyring lacks one of its keys. S3, SMB and WebDAV:
rclone moves the data; secrets are kept only in the system keyring. **New endpoint…** adds one. **Open** (or a click
on its name) opens its window: a tab's connection window, or the window of an S3, SMB, WebDAV or Globus endpoint.
"""),
  "EndpointScreen": ("An endpoint", """
The window of an S3, SMB, WebDAV or Globus endpoint, as a tab's connection window: its border says its state (green:
connected, yellow: not tested or connecting, red: failed or not set up). **Settings**: its address and what its form
holds; its secrets only as there (✓) or missing (✗) in the keyring, never their values. **Server**: what its server
says of itself without a change: WebDAV its software (the Server header, Nextcloud's or ownCloud's product and version)
and WebDAV classes; S3 its software and the bucket's region; SMB the protocol it speaks (SMB 2.1, 3.0, …), signing,
encryption and its other offers, the logins it takes, Samba; its space where the server tells (total, used, free);
Globus what Globus knows of the collection (owner, organization, GCS version, storage). Asked when the window opens and
after each test. **Connection**: its state, its last test (when, how long it took), what reaches it (rclone on the
machine slurp runs on, as a remote of its environment; or Globus, and whether you are logged in and gave consent).
**Used by**: the transfers that use it. **Course of its tests**: each test, with its result. **Test**, **Edit…**,
**Disconnect**, **Copy address** (s3://…, //server/share, the URL, the collection).
"""),
  "RcloneEndpointScreen": ("An S3, SMB or WebDAV endpoint", """
An endpoint rclone moves data to and from. **S3** (AWS or S3-compatible: Ceph, MinIO, a site's object store): the
provider, the endpoint URL (empty: AWS), the region, the bucket, and its keys (access key, secret key; a session token
for temporary keys). **SMB** (a Windows or Samba share): the server, the share, your user, the domain, the port, and
the password. **WebDAV** (Nextcloud, ownCloud, SharePoint, …): the URL, the vendor, your user, and a password or a
token. Each has a name and its folder (where Browse… starts). The secrets go only to the keyring of the machine slurp
runs on: editing, an empty field keeps the one there. **Test** lists the folder; with **as a destination** it also
writes a marker object (`.slurp-test-…`) and deletes it, and says when it cannot (no right to write). rclone moves the
data (it must be installed on the machine slurp runs on, and for a tab's files on that cluster). **Save** keeps it,
**Cancel** does not.
"""),
  "NewEndpointScreen": ("New endpoint", """
Choose the kind of the new endpoint, then **Next** for its settings (**Cancel** closes it). A cluster is added as a
tab (**+** in the header): every open tab is an endpoint by itself. A kind that cannot be made here says why (Globus
needs the Python package globus-sdk and a keyring); the kinds this version cannot make yet are not offered.
"""),
  "GlobusLoginScreen": ("Log in to Globus", """
One Globus login for all collections. The first time, step 1: the Globus app slurp logs in as (Globus lets programs
log in only as a registered app): **Open the Globus developers page**, register "a thick client or script that will be
installed and run by users on their devices" (redirect https://auth.globus.org/v2/web/auth-code), and paste its Client
UUID (**Use it**; kept in slurp's settings; **Another app…** changes it). Then the login: **Open the login page** (or
copy its link, ⧉ beside it, into another browser), log in there with your institution, allow slurp, and paste the code Globus
shows into the field, then **Log in**. slurp keeps the login (a refresh token) only in the keyring of the machine
slurp runs on. Collections that need a consent to their data (mapped collections of Globus Connect Server 5) are asked
for in the same login.
"""),
  "GlobusEndpointScreen": ("A Globus collection", """
A Globus endpoint: its name, its collection (**Search** by name at Globus, or paste its id; a click on a result selects
it), and its folder (where Browse… starts; empty: your home there). Linking a tab: the collection of its site (the
site's suggestion, where its rule pack names one), and which folder of the tab is which folder in the collection (the
paths of transfers under the folder of the tab map to it); **Remove the link** unlinks it. **Test** asks Globus for the
collection and lists the folder. **Log in to Globus** when there is no login yet (search and Test need it). Globus
moves the data between collections itself: not through the machine slurp runs on, and on without slurp.
"""),
  # ---- links and drives
  "LinksList": ("Links and drives", """
The links of the tab shown and the web links, with their sessions and health, and the tab's drive on the machine slurp
runs on (its state; **Mount…**, **Unmount**, **Remount**, **Force unmount**). The header's words of the links open it.

- A click selects a row; the note under the table says what it is. **Open** opens the window of the link selected (a
  click on its id too): its commands, a new password, more time or Revoke. **Disconnect** ends the session selected
  (after asking).
- **Health** is as for the SSH login: healthy (a heartbeat's round trip), slow or unstable (reconnects in the last 10
  minutes), no answer or relay lost. A drive lists the folders its clients mounted, one row each, with their
  reconnects. The link this page came through is marked **◀ this page**; revoking it, or disconnecting a
  session of it, may end this page, and slurp warns first.
- On the Transfers tab it lists the web links, without a drive. **Close** (or a click beside it) closes it.
"""),
  "LinkScreen": ("Link", """
A shell or drive of the cluster for your own terminal or file manager, through a relay: when it started and how long
it is still valid (until when; its relay's end if that comes first, e.g. pinggy's hour), its state, logins, the
password and slurp's host key, and the commands for your machine (Linux, macOS, Windows, PuTTY/WinSCP, ssh config),
each with ⧉ beside it to copy it. **New password** (the old one stops working), **Extend lifetime…** (how much longer: 1 hour, 2, 4, 8,
12 hours, a day, two, a week; added to its end), **Revoke** (no more logins, sessions end).
A web link through Cloudflare or Tailscale, or on the same machine, has only its address (no password): Revoke ends the tunnel, the address with it.

**On your Windows computer** (password links): the slurp helper opens the link with one click. **Open on my
computer** hands it to this browser, which starts the helper; **Copy helper link** for Win+R (from a terminal). The
helper asks for the password, then maps the drive, opens the web view or a terminal, and keeps it in its tray icon.
**Set up the helper…** sets it up once on your computer.
"""),
  "ExtendScreen": ("Extend the lifetime of a link", """
How much longer the link takes logins (**Longer by**): 1 hour, 2, 4, 8 or 12 hours, a day, two days or a week, added
to its end (to now, if it has ended; not a web link: one that ended stays so, its URL opens nothing any more). It says
until when. A shell's or a drive's sessions that are open go on either way (this is about new logins); a web link
ends with its browsers.
"""),
  "WebEndingScreen": ("A web link ends soon", """
A web link (slurp in your browser) ends in a few minutes; the header counts down to it (⏱, at its right).

- **It ends then** (its time limit): a browser that is open loses slurp at once, a reload or a new browser gets
  nothing. **Extend lifetime…** keeps it usable (how much longer: 1 hour to a week).
- **Its relay ends the tunnel** (the free pinggy relay keeps one for an hour): slurp opens a new one, with a new
  address, so a browser on the old one loses slurp. That cannot be extended; a relay without a time limit (Cloudflare,
  your own) avoids it.

**Its window** shows the link. You are warned once per deadline (again after an extension).
"""),
  "HelperSetupScreen": ("The slurp helper", """
The program on your own computer that opens links with one click and the password: a tab for **Windows** (a tray
program) and one for **Linux** (a Python script, with dialogs and notifications). **Download the setup** gives
`slurp-helper-setup.cmd` or `slurp-helper-setup.sh` to run; **Copy the setup command** is the same to paste into
PowerShell or a terminal. What it installs (in your user, no admin or root), what it needs, and how to remove it: in
the window.
"""),
  "LinkSetupScreen": ("Link setup", """
How a link for your own terminal works: the relay (public ssh-j.com, or your own SSH server), how many logins it
allows and how long, password or your public key, and for drives read only. A public relay sees only encrypted
traffic, but anyone who has the command and the password can log in until the link expires. Web links can also
go through **Cloudflare**: a public https address that opens in any browser, nothing to install, no password (the
address is the key; Cloudflare can read what passes). Through **Tailscale** a link stays in your tailnet: a shell or
a drive listens on the machine's tailnet address; a web link gets an address there (a Tailscale Service, the machine's
name, or its tailnet address: **Way**). Tailscale must be installed and logged in on the machine slurp runs on. On the **same
machine** (a browser on the machine slurp runs on) a web link is its address at localhost: no ssh, no password, no relay;
the link window's **Open** opens it in a browser tab here. **Create link** makes it and opens its window.
"""),
  "DriveScreen": ("Map a directory", """
A directory of the cluster as a drive (**Map a directory…**): **on the machine slurp runs on** (sshfs through the
tab's session, optionally read only; the list of links shows its state), or **on your own machine** (**Make a
link…**: a link with commands for sshfs, SSHFS-Win, WinSCP).

On the machine slurp runs on, **Directory** is the one of the cluster: choose it in the list (your home, scratch,
project, …: `$SCRATCH`, `$PROJECT`, `$STORE`, `$WORK`, those set on the cluster), or type a path next to it (`~/…` and
relative paths: in your home; the list then says Other). **Mount at** is an empty or new directory there. Both are
remembered for the tab; while it is mounted they stay as they are (**Unmount** first). **Keep mapped** (checked at
first): slurp mounts it again whenever it starts and the tab is connected, until you unmount it or close the tab; while
slurp does not run it is not there (it goes through slurp's session). **Mount here** mounts it.
"""),
  # ---- tabs, their connections, the SSH form
  "ConnectionScreen": ("Connection window", """
The SSH session of the tab: its state and the course of a (re)connect, the logged-in user and login node, the
resolved destination (and the tab's full SSH settings), traffic and round-trip times, the ssh process and its TCP
connection, and a log of events. **Check…** tries the connection from scratch, as in the add dialog: precisely what is
wrong, with ssh's verbose log.

- **⇄ Reconnect** logs in again; **⊘ Disconnect** ends the session until you click **Connect** (overview, job list).
  When the login fails, the cluster may be down or in maintenance: a site's status page (from its rule pack, e.g.
  status.cscs.ch) shows as a link here and in the header; a click opens it in a new browser tab.
- **SSH settings…**: how the tab logs in. **Links…**: the tab's drive on the machine slurp runs on (state,
  Mount/Unmount/Remount/Force unmount) and its links (shells and drives made for your own terminal: their state and
  sessions, health; a new password, more time or Revoke). The web link this page came through is marked **◀ this
  page** there; revoking it, or disconnecting a session of it, may end this page, and slurp warns first.
"""),
  "AddClusterScreen": ("A new SSH connection", """
A new tab, as the forms of the endpoints. **Name**: the tab's name, shown everywhere (empty: the destination; no two
tabs with one name). The best way to reach it: an **SSH destination**, a Host of your `~/.ssh/config` with the
cluster's user, jump hosts and keys (suggested as you type; ssh, scp and your other tools use it too), or
`user@host`; blank: the machine slurp runs on.

**From a site** (a new tab): **Choose…** opens a window with the clusters slurp knows how to log in to (from its site
packs: CSCS Alps, JSC, LUMI, CINECA, BSC, LRZ, NERSC, OLCF, … and yours), to search; **Clear** takes the choice back. It
fills in the form: the name, the full settings (host, jump host, key), the command before the login; fill in your
user. Below it: how the site logs in, what it needs on the machine slurp runs on (✔ found, ✖ not, and where to get
it), what to do once. Everything stays to see and change before **Add**. The fields the site needs from you (your
user) have a yellow border until filled in; **Add** or **Test** without them turns them red, with what to fill in
below each.
**Add** and **Test** with fields marked: they turn red, the buttons become **Add anyway** and **Test anyway**
(red), and clicked again they go on: the marks are advice (the command before the login may make the key).

The fallback, **Full SSH settings**: host, user, port, jump hosts (ProxyJump), identity files (only these are tried),
and more ssh options, one `Key=Value` per line. They are kept with the tab. An identity file must be a private key on
the machine slurp runs on: one that is not there, a directory or a `.pub` file is marked red at once, said below it
(Add and Test: **… anyway**, as above). **Browse…** chooses one there (from `~/.ssh`; its content is not read or
shown).

**Run before login** (both ways): a command on the machine slurp runs on, before every login of the tab, e.g. one that
signs your key for the day (`cscs-keygen`, `step ssh login`, `tsh login`). It runs in the tab's login: answer it there
(a password, a one-time code); when it ends, the SSH login follows as usual, with what it exported
(`eval "$(ssh-agent -s)"` in it: the login uses that agent). **only when the login fails without it**: first a login
without the command that asks nothing; only if it fails, the command and the login again (a certificate still valid
is not made anew).

**Test** tries the connection in a window with a terminal, as the tab's login goes: what needs no login (what ssh
makes of the settings, the keys, the host name, the port and the server), the command before the login if there is
one, and the login itself, where you answer what it asks (a host key, a passphrase, a password, a code). Then whether
it works, or what is wrong, precisely, with the end of ssh's verbose log. **Cancel** closes it; **Add** adds the tab,
tested or not; its login shows in the tab, in this page.

From a tab's overview or its connection window (**SSH settings…**) the same dialog shows the tab's settings, filled
in, with the blocks of your `~/.ssh/config` that apply (with their file and line) and what ssh makes of it all (`ssh
-G`); **Save** changes the tab (a new name renames it at once; the rest: the next login uses it, **⇄ Reconnect**).
"""),
  "SiteClusterScreen": ("Choose a cluster to log in to", """
The clusters of the site packs (built in, and yours in `~/.config/slurp/rules/`): the cluster, its site, its host,
how it logs in (directly or through a jump host; the command before the login, or a key) and the pack's version.
The search field: every word must match the cluster, its site, its host or the pack (`juwels booster`, `cscs`, `lumi`;
`jülich`, `juelich` and `julich` are the same). A click selects a row; below the list, how the one selected logs in,
what it needs on the machine slurp runs on and what to do once. **Choose** takes it: it fills in the form, to see and
change before **Add**. **Cancel** does not.
"""),
  "SshCheckScreen": ("Check of a connection", """
The check of an SSH connection, in a terminal, as the tab's login goes:

1. what needs no login: what ssh makes of the destination and settings (`ssh -G`), the keys (there, permissions, a
   passphrase), the host's name, the port, and the server's greeting; when one of these fails, it stops there;
2. the command before the login (Run before login), if there is one: answer it here (with "only when the login fails
   without it": first a login without it that asks nothing; the command only if that fails);
3. the login itself (`ssh -v`, its verbose log to a file): answer what it asks, a new host key (yes: it is kept, as
   at any login), a passphrase, a password, a one-time code.

Then the verdict and the findings (the server's methods, the keys tried, a changed host key, …) with the end of ssh's
log. What you type goes to the terminal while it runs; then **Again** checks once more, **Close** closes (and ends a
check that runs).
"""),
  # ---- the categories and their rules
  "CategoriesScreen": ("Categories", """
Your jobs in categories, like folders (`project X/production runs`): the tree (with how many jobs each has, the
ones in the categories in it counted too), and for the one selected its numbers and its jobs.

- **Numbers:** jobs (arrays once, with their tasks), by state, how many of those that ended completed; node, CPU
  and GPU hours (from Slurm's accounting: nodes, CPUs, GPUs times run time); from the first submit to the last end;
  partitions, accounts. Slurm is asked for the jobs themselves (`sacct -j`), so old jobs count too, as long as its
  accounting keeps them.
- **Jobs:** a double click (or a click on its id) opens a job (an array: its view), in a subtab of its own; a click
  selects one. The checkbox of a job marks it (the header's: all of them or none), as in the job list.
  **Categorize…** puts the marked jobs (else the one selected) in a category, **Take job out** takes them out of theirs.
- **not categorized** (at the end of the tree): the jobs of the job list (queued, and those finished since …) that
  are in no category, with their numbers; **Categorize…** sorts them in.
- **New** (in the category selected), **Rename** (another path moves it, with all it has), **Delete** (its jobs go to
  the category it is in). **In the job list** filters the job list to the category (`cat:` in the filter).
  **Reload** (on a phone: pull the view down) reads the categories and asks Slurm again.
- **Notes…**: notes of the category, in Markdown (what it is for, how the runs differ, links); shown under its
  numbers. A rename takes them along, a delete removes them.
- **Hide jobs in this category in the job list**: the job list leaves out its jobs (and those of the categories in
  it) and counts them in its status line (*3 hidden jobs*); the tree marks it *hidden*. **Show jobs in this category
  in the job list** shows them again. `cat:` in the job list's filter shows them all the same.
- **Rules…**: rules that put jobs in a category by their name (`ci-[0-9]+` into `CI`), when the job list loads; the
  category selected lists its own, with how many jobs of the job list each matches.
- They are kept on the cluster (`~/.config/slurp/categories.json` in your home there), per Slurm cluster: slurp on
  your own machine and slurp on the login node see the same.
"""),
  "NameScreen": ("Category name", """
The name of a category: `a/b` is b in the category a (made too, if it is new). Renaming to another path moves it
with all it has; into a category that exists, the two are merged.
"""),
  "RulesScreen": ("Rules of the categories", """
Each rule puts jobs in a category by their name, when the job list loads (**↻ Reload** of the job list, or by
itself). The list shows for each whether it is on, its pattern, its category, which jobs it takes, and how many jobs of
the job list it **matches now** (with how many of them are not in its category yet); under it, for the rule selected (a
click selects one): in its category already, in no category, in another one.

- **New…**, **Edit…** (or a double click), **Delete** (the jobs it put in stay), **On / off**.
- **Apply now…**: the rule on all the jobs of the job list now, whatever it has looked at: the ones in no category,
  or also those in another category (moved).
- Each job is looked at once by a rule: one you take out of its category by hand is not put back. Of several rules,
  the first that matches a job has it. A rename of a category takes its rules along, a delete removes them.
"""),
  "ApplyRuleScreen": ("Apply a rule now", """
The rule on all the jobs of the job list now (queued, and those finished since …), whatever it has looked at before.
It says how many jobs it matches: in its category already, in no category, in another one.

- **Put the … in no category in …:** only those in no category.
- **Also move the … in another:** those in another category too (shown only if there are any).
- **Cancel**: nothing changes.
"""),
  "RuleFormScreen": ("A rule of the categories", """
- **Job names that match:** a regular expression for the **whole** name: `ci-[0-9]+` takes `ci-1234` (not
  `ci-1234-b`), `ci-.*` all that start with `ci-`, `(train|eval)_.*` either.
- **Category:** where they go (`a/b`: b in a; made if it is new).
- **Which jobs:** **new jobs only** (submitted from now on: the jobs of the job list now are left), **jobs in no
  category** (those of the job list now, and the new ones), or **all jobs** (also moved out of another category).
- **On:** off keeps the rule but it does nothing.

Under the form: how many jobs of the job list it matches now, a few of their names, and what it takes of them. A
changed pattern, category or scope looks at the jobs again. **Save** saves.
"""),
  # ---- Options
  "OptionsScreen": ("Options", """
The settings slurp keeps in `config.json` (the path is shown at the bottom), to see and change; **Save** writes what
you changed here.

- **Appearance:** the theme of a terminal and the one of the terminal page in a browser (or the same): shown here,
  changed in slurp's terminal; this page keeps the browser's own look. **At the start a tab shows** its overview (the cluster at a
  glance; no subtab open) or its job list.
- **Shells:** how many lines a shell keeps above its screen (scrolled back with the mouse wheel or a finger), and how many
  minutes a shell of the web UI keeps running after its page lost the connection (a reload, a closed browser tab, a
  locked phone), so that the same browser tab gets it back (0: 15 seconds).
- **Copying:** for a terminal and for the terminal page in a browser: when copying cannot be confirmed (no clipboard
  tool on the machine slurp runs on; on the terminal page always), ask how to get the text, or only send it (OSC 52)
  without asking: shown here, changed in slurp's terminal; this page copies with the browser's clipboard.
- **Links:** the relay of links for your own terminal and browser.
- **Progress of jobs:** how much of the end of a job's file is read for its progress (KiB, of it the last lines), and
  over how many progress values the current pace goes. More finds progress further back in a file that writes much
  else, and smooths the pace; but every running job's file is read that far at each reload and every 10 s in the job
  view: high values make slurp slow (it warns), over SSH most of all.
- **Checks:** the rules not to report.
- **What slurp remembers:** drives on the machine slurp runs on, progress files and patterns, the tabs of the next
  start (with their subtabs, which open again when a tab is connected); **Forget** removes them (on Save).
"""),
  # ---- the job wizard
  "NewScriptScreen": ("New job script", """
A commented job script for a kind of job (serial, OpenMP, MPI, hybrid, GPU, array, chain, long run with checkpoints)
with the numbers of the chosen partition: nodes, tasks per node, CPUs per task, GPUs. Change the fields, the preview
follows. **Create** writes the file (never over an existing one) and a `logs/` directory next to it, and opens it in
the script view with its checks.
"""),
  "InteractiveJobScreen": ("Interactive job", """
An `sbatch` command for a job that only holds nodes (`sleep infinity`), for shells on them from its job view. The
fields (account, partition, time, nodes, GPUs, name) write the command, which stays editable; **Submit** submits it.
Cancel it when you are done: it is charged all the time it runs.
"""),
  # ---- the overview, Health, Quota, old files in scratch, HDF5
  "OverviewScreen": ("Overview", """
The first subtab of every tab, always there (it has no ✕): what a tab shows at the start, and when its other subtabs
are closed; **Overview** at the left of the subtabs shows it any time. It shows the cluster (its site, the Slurm
version, its nodes and partitions), its health (healthy, degraded or unhealthy, and why), the SSH session, and the
ways on: **Jobs** (with how many run and wait; *No Slurm available* where there is none), **Quota** and **Health**
(everything about the nodes and partitions); a line about the transfers from or to the tab while they run or wait (a
click: the Transfers tab). Below them the site's status page and documentation (a click opens them in a new browser
tab). Not connected: **Connect**, and what happened to the connection (slurp does not log in at the start; a tab
added with **+** logs in right away); connected: **Disconnect**. While it connects or reconnects (its session does not
answer yet) it is not shown as connected: no Jobs and no health, what ssh printed last (a host key that changed: said
plainly), and **Abort** gives up the login. **SSH settings…**: how the tab logs in, its destination or full SSH
settings, what `~/.ssh/config` and `ssh -G` make of it, **Test**; saved, the next login uses them. **Reload** (on a
phone: pull the view down) asks the cluster again (it does by itself after 5 minutes). *At the start a tab shows* in
**Options** (☰ Menu → Options) can open the job list instead.
"""),
  "ClusterInfoScreen": ("Health", """
The state of the cluster (a window; **Close** or a click beside it closes it): health (nodes down, drained, in
maintenance, not responding, with the reasons), reservations, occupancy (busy and idle nodes, running and pending jobs
and why they wait), the partitions, and the node topology of every partition (CPUs, sockets × cores × threads, NUMA
domains, GPUs, memory), and **This login node**: the machine you are logged in to (its load, CPU use, memory,
pressure, your limits, how many users, the busiest processes, how full / and /tmp are). Without Slurm only **This
machine**: its health is then the overview's. The title says healthy, degraded or unhealthy and why. **Reload** (on a
phone: pull it down) asks again.
"""),
  "QuotaScreen": ("Quota", """
Your quotas (and those of your groups where they use space or have a limit) on every filesystem: space and files,
used, soft limit, limit, and a bar coloured by how full it is (lfs quota, quota, mmlsquota, beegfs-ctl, zfs, ceph:
those that are there); also what the site's own quota commands say (its site pack's), and under it the space of
the filesystems your directories are on (df: the whole filesystem, not your quota). A full quota (space *or* files)
makes writes fail. **Reload** (on a phone: pull it down) asks again, **Close** (or a click beside it) closes the
window.
"""),
  "ScratchScreen": ("Old files in scratch", """
Your files in `$SCRATCH` (or the **directory** typed) with the oldest access (or modification: **by**) time: the ones
a purge deletes first. Older than the days in **older than**: red, close to it: yellow. An exclude regex (the field
below them) leaves paths out.

- A click on a row selects it (again: not), **Select all** selects all listed (again: none); **Touch selected / Touch
  all listed / Touch all my files there** set their access time to now (after asking). Many sites do not allow keeping
  files this way: move what you keep to permanent storage.
- **Search** (on a phone also: pull the view down) searches again (**Abort** stops it; the tab has one search, shown by
  every view of it).
"""),
  "H5Screen": ("HDF5 file", """
An HDF5 file, read in place (only the parts you look at are fetched).

- The tree: groups and datasets (a click shows one, its arrow opens a group: its members are listed then); beside it
  the one shown: attributes, shape, type, and the data in pages of 200 rows (**Rows ↑**, **Rows ↓**) and of columns
  (**Cols ←**, **Cols →**). An external link opens its file in a subtab of its own. On a phone a group is shown under
  the tree, any other item in its place: **Contents** goes back to the tree.
- The selection field takes numpy slicing like `0:10, 3` (**Apply**). A string dataset named `*.md` is rendered as
  Markdown.
- **Reload** (on a phone: pull the view down) reads it again.
"""),
  # ---- the documents and the updates
  "GuidesScreen": ("Guides", """
How to use the cluster well, with this cluster's numbers: Slurm basics, job scripts, common mistakes, arrays and
dependencies, software, filesystems and quotas, NUMA placement, GPUs, failed jobs. Rule ids are links into the
rule catalogue; the contents beside it go to a section (a click; on a phone they come first, and **Contents** goes
back to them); web addresses open in a new browser tab.
"""),
  "RuleCatalogueScreen": ("Rule catalogue", """
All rules of the checks, by category: what each finds, why it matters, how to fix it, often with an example.
The contents beside it go to a rule (a click; on a phone they come first, and **Contents** goes back to them); rule
ids in the text are links. Findings everywhere link here.

The search field at the top shows only the rules that contain all its words (in the id, title, texts or example; an id
like E01 or a word like memory, uenv, error), as you type; a single match is shown at once; its **✕** shows all
again.

Some rules are about one software stack: environment modules (E01, E04) or uenv (E05 to E08). Those that do not
apply on this tab's cluster (it has no modules, or no uenv) are greyed out, here and in the contents.
"""),
  "PhonesScreen": ("Open on a phone", """
slurp on your phone, through your tailnet: the same slurp as here, as long as it runs. The phone needs the Tailscale app,
logged in to your tailnet and switched on. The machine slurp runs on needs Tailscale too, with you as its operator, and
the tailnet MagicDNS and HTTPS certificates; if something is missing, it is said here.

1. Scan the QR code with the phone's camera and open the link. The code is good for two minutes and for one phone.
2. Tap **Open slurp** there: the phone shows a number.
3. Type the number here. The phone opens slurp.

From then on the phone opens slurp by its address (a bookmark, or an icon on its home screen), without a code, until you
**Remove** it here. A phone signed in can do all that you can do here, so remove one that you lost, and what it let in:
**Remove** says what that was. A phone that was let in through a web link stays signed in when that link ends. While a
phone is signed in, slurp opens its way in by itself when it starts. Only one slurp on a machine lets phones in.

- **Without the camera**: open the address on the phone. It shows a number at once.
- **An icon on an iPhone's home screen** signs in for itself: it asks for a number once more, and has its own entry here.
- **Another port** (only when another program has taken the one of the phones' address): the phones must then open the
  new address; they stay signed in. An icon on a home screen must be made again.
"""),
  "UpdateScreen": ("A newer slurp", """
slurp asks PyPI (`slurp-ui`) at the start, at most once a day, whether there is a newer version (☰ Menu → **Check for
updates** asks now); then the header (on a phone: ☰ Menu) has **⬆ slurp <version>**, which opens this. It says what
changed (the changelog), how slurp is installed (pipx, uv tool, pip, or a git checkout) and the command that updates it (⧉ beside it
copies it), to run on the machine slurp runs on. Before you run it, quit slurp in its terminal, and start it again there
after it: one that runs on meanwhile takes parts of the new version, and can end with an error. **Skip this version**: no
reminder until a newer one. No check at all: `"update_check": false` in the config.
"""),
}

WEB_EVERYWHERE = """
The tabs in the header are clusters (**+** adds one, **✕** in a tab closes it), and **Transfers** at their left. Under
them the subtabs of the tab: **Overview** (always there), **Jobs** and every view opened from it, each with **✕** to
close it (the subtab shown before comes back); beside them **Shell on the cluster**, **Open a directory…** and **Map a
directory…**. **☰ Menu** at the left of the header has what slurp does for the tab; at its right the links and the
drive of the tab (a click: their list), **This slurp in your browser…**, and the state of the tab's connection (a
click: the connection window). **ⓘ** in the header (on a phone **About slurp** in ☰ Menu) is about slurp in general:
how it works, its version, the machine it runs on. A reload of this page keeps the tabs (they are slurp's), not the
subtabs opened in it; its shells come back for a while (Options: Browser shells). A page that lost its connection (a
locked phone, a computer that slept) goes on where it was within 5 minutes; later it is loaded anew.

On a phone the same is laid out for its screen: what is beside the subtabs is in **⋮**; **This slurp in your
browser…**, **About slurp** and **⬆ slurp <version>** are in **☰ Menu**; a tab has its **✕** once it is chosen; a finger
swipes the rows of tabs. **Pull a view or a window down** to load it again (it has no **Reload** button there): from
its top, until the arrow is blue, then let go. In a shell a finger scrolls the lines.
"""
WEB_ABOUT = """
slurp shows the jobs, files and nodes of Slurm clusters, in a terminal or in a browser. It runs on one machine
(**the machine slurp runs on**, below) and reaches each cluster from there: that machine itself (a local tab) or over SSH (a tab per destination,
one SSH connection each, with its jump hosts and keys from your `~/.ssh/config`).

- **Tabs** in the header are clusters: **+** adds one (blank for the machine slurp runs on, or `user@host` / an
  alias), **✕** closes one. Under them the **subtabs** of the tab: **Overview**, **Jobs**, and every view opened from
  it (its **✕** closes it).
- **The job list**: your queued, running and recently ended jobs, with progress, estimates and the findings of the
  checks. A click opens a job: details, steps, logs that follow as they grow, nodes, placement, a shell.
- **Checks** look at job scripts and finished jobs for mistakes (memory, time, paths, MPI, GPUs, …); the rule
  catalogue lists them, the guides explain the background with the numbers of the tab's cluster (☰ Menu → Rule catalogue, ☰ Menu → Guides).
- **Shells and drives**: a shell on the cluster in a subtab of this page (**Shell on the cluster**), or from your own
  terminal; your files as a drive on the machine slurp runs on or on yours (**Map a directory…**). **Links** (an ssh
  command and a password, through a relay) bring shells, drives and this slurp itself (**This slurp in your
  browser…**) to your own computer; the links' words at the right of the header list them.
- **Sessions**: slurp keeps running in the background (like tmux); `slurp` again attaches to it, from another
  terminal or a browser: this page is one of its views. It is quit in slurp's terminal, not in a browser.
- **Help**: the **?** of each view explains that view; this page (**ⓘ** in the header, on a phone
  **About slurp** in ☰ Menu) is about slurp in general. **☰ Menu** at the left of the header has what slurp does for the
  tab, and **Options**, the settings.
"""

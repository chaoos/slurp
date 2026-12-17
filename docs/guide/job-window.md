# The job window

Open a row to inspect accounting fields, steps, output and error files, the
batch script, and files referenced by the job. A click on its **Category**
opens the categories window at that category, in a subtab of its own.
**Notes…** (`o`) annotates the job in Markdown (what the run was for, what
came out); the window shows them rendered under its details, and they are
kept on the cluster with the categories. Web addresses and the paths in the
notes that exist on the cluster (absolute, `~/…`, `$SCRATCH/…`, relative to
the job's directory, also with `:line`) are links: a click opens the page, or
the file or directory in slurp. The same goes for the notes of categories. For a
task of an array, a click on its **Array** line opens the array window in a
subtab of its own. **Node hours (total)** is nodes ×
elapsed time (for a running job so far, with the most it can take by its time limit). **Cancel job** asks why:
submitted twice (slurp proposes the jobs that look the same, to name the one that stays), the program hangs, wrong
resources or account, a job it depends on failed (with how `--dependency=afterok` does that for you, and the guide),
a bug, wrong input, replaced by a newer job, too slow, out of memory or quota, waits too long, a problem of the
cluster, not needed any more, a test, or your own words. The reason is kept with the job on the cluster and shown
in its window (**Cancelled because**, the other job as a link), the array window and the categories window; you
may also not say. In **Steps**, **Cancel** in the row of a step that runs (or `x` on it) ends that `srun` alone, after
asking (`scancel <job>.<step>`): the job goes on with the rest of its script. The batch script itself ends only with
**Cancel job**. **Restart job** asks for confirmation; restart lets you use the original submission,
retry eligible array IDs, or edit a custom command (in a bash editor). If
the cluster keeps them, restart also offers the environment the job was
submitted with (`sacct --env-vars`: uenv, loaded modules, all variables; sbatch
then runs under `env -i` with exactly these, without the old job's `SLURM_*`)
and the batch script as submitted (`scontrol write batch_script` /
`sacct --batch-script`, saved as `.slurp-restart-<job>.sh` next to the job), so
the job runs again as it ran before even if the file on disk changed. For an
array task, **Run array** submits the array again with another range (start,
stop, step) and warns when the range covers tasks that are running, queued or
completed.

The progress shows the latest `n/N` line (or `M%`: a number from 0 to 100,
with or without decimals, in a line without `n/N`), and estimates when the job reaches
`N` **on current pace** (the rate of the last few `n/N` lines: 6, or as set in **Options**, `F3`), with the remaining time and the time of day;
while there are too few lines for that, **on same pace** (the average rate since the job started). The
times are the timestamps of the lines if they have one, else the times slurp
saw a new `n`. The **?** next to **Progress file…** explains it all in the window: what the progress is and
what it needs (a file with progress lines, best the output, written unbuffered), how much of the file is read, and
how the two paces are worked out. A job that ended keeps its progress: the last line of its
progress file (where it got to) and how it ended ("the job ended FAILED (exit
code 1:0) here"). **Progress file…** picks another (log) file for this job, in
a window with the directory listing (start: the directory of the output; type
a path, filter the files by a part of the name or a pattern like
`run_123*.log`, `Backspace` the directory above); for the file under
the cursor it shows its end and whether slurp finds progress in it (`40/100`
or `40%`). **Use stdout** goes back. For a task of an array, the
progress files of the other tasks are guessed from the name of the chosen one:
the index of the task (or its job id) in the name marks the task, other digits
(dates, times) may differ; the newest match is used, and tasks whose file is
not there yet are looked for again at every reload. Only the end of the file is
read (64 kB), every 10 seconds while the job runs (the window shows when it was
last read); a chosen file is also listed among the job's files as `progress`.

For a running job, **Query runtime diagnostics…** asks on which node (all of
them, the default, or one) and opens a subtab with what the job does there now (one per job and node: asked
again, it measures again),
measured over one second, with **Again** (`r`):

- **Memory**, in binary units (MiB, GiB) as `free -h` and `nvidia-smi` show it:
  the job's cgroup on its nodes, the memory Slurm counts against `--mem` and the
  out-of-memory killer acts on, with its limit and how much of it is page cache;
  out-of-memory kills (red) and how often it hit its limit; where there is no
  cgroup, the PSS of its processes (shared memory counted once), else their RSS.
  Then the processes' PSS and RSS, each node as `free` shows it (used = total −
  available, available, buff/cache), and swap.
- **CPU**: how many of the job's CPUs are busy (yellow when most are idle), and
  the node's use and load average.
- **GPUs**: the used memory of all GPUs of the node, the memory of the job's
  processes where known (`nvidia-smi --query-compute-apps`; where the driver does
  not report it per process, `[N/A]`, the used memory of the GPUs they run on),
  and per GPU its memory, how busy it is (yellow: hardly),
  memory bandwidth, temperature, power and its limit, and clock; `rocm-smi` on AMD.
- **I/O** of the job (read and written per second), the **local disks** (`/tmp`,
  `/dev/shm`, which counts as memory, `$TMPDIR`), and its **busiest processes**
  (CPU %, memory, threads, state: `D` waits for I/O).

The job window's memory row shows the memory of the last diagnostics.
The diagnostics and the memory queries are the script `src/slurp/scripts/memory_probe.sh`,
run on every node of the job as a step (`srun --overlap --input=all … bash -s`)
with the script on stdin, so nothing is copied to the cluster. Every query is
kept: the dropdown next to it repeats it every 1, 5, 15, 30 or 60 minutes (also
while the window is not shown), two sparklines plot CPU memory (the job's) and
GPU memory (all GPUs of its nodes) over time (bars from zero, with the largest value and the time span), and the
measurements are appended to
`~/.local/share/slurp/memory/<tab>-<job>.csv`. This query is on demand; the fields are empty until
requested. GPU usage is the used and total memory of every GPU of the nodes
(`nvidia-smi`, or `rocm-smi` on AMD nodes), with the memory of the job's
processes on them where they are known. Completed and failed jobs show CPU peak memory from Slurm
accounting, and GPU peak memory when the accounting database reports it.

![The window of a running job: Cancel and Restart, the accounting, the checks of its script, and its current memory on the GPUs of its node](../images/job-details.svg)

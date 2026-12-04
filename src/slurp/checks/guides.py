"""The guides (F1): how to use a Slurm cluster well, with this cluster's numbers. Links: rule:R01 opens the rule in
the catalogue, #anchor goes to a heading of the guides. web=True: for a page of the web UI, where the terminal's words
name its keys or its job window (WEB_WORDS)."""


from . import engine as checks
from ..codetext import code_markdown

def topology_table(facts):
  if not facts or not facts.partitions:
    return "_The partitions of this cluster are not known (sinfo did not answer)._\n"
  rows = ["| Partition | Max time | CPUs/node | Sockets × cores × threads | GPUs/node | Memory/node | Whole nodes |",
          "|---|---|---|---|---|---|---|"]
  for p in sorted(facts.partitions.values(), key=lambda p: (not p.default, p.name)):
    rows.append(f"| {p.name}{' (default)' if p.default else ''} | {checks.time_text(p.max_minutes)} | {p.cpus} | "
                f"{p.sockets or '?'} × {p.cores or '?'} × {p.threads} | {p.gpus or '-'} | {checks.mem_text(p.mem_mb) if p.mem_mb else '?'} | "
                f"{'yes' if p.exclusive else 'no'} |")
  return "\n".join(rows) + "\n"

def rule_list(prefix):
  return "\n".join(f"- [{r.id}](rule:{r.id}) **{r.title}.** {code_markdown(r.implies)}" for r in checks.RULES.values() if r.id.startswith(prefix))

# the guides' words that name the terminal's keys or windows, and the web's
WEB_WORDS = [("(or *Interactive job*, `i` in the job list)", "(or ☰ Menu → *Interactive job*)"),
             ("(`n` in the job list)", "(**New job script…** above the job list, or ☰ Menu → New job script)"),
             ("**Quota** (`Q`) shows yours, **Old files in scratch** (`X`) what the purge would take.",
              "**Quota** (☰ Menu → Quota) shows yours, **Old files in scratch** (☰ Menu → Old files in scratch) what the purge would take."),
             ("job window", "job view")]

def guides_markdown(facts=None, cluster="", web=False):
  text = guides_text(facts, cluster)
  for terminal, words in WEB_WORDS if web else ():
    text = text.replace(terminal, words)
  return text

def guides_text(facts, cluster):
  site = (facts.site if facts else {}) or {}
  p = facts.partition() if facts else None
  domains = site.get("numa_domains") or (p.sockets if p else 0) or 2
  cores = p.cores_per_node if p and p.cores_per_node else 64
  per = max(cores // max(domains, 1), 1)
  gpus = p.gpus if p else 0
  docs = site.get("docs")
  accounts = ", ".join(facts.accounts) if facts and facts.accounts else "(none found)"
  return f"""# Guides

How to use {cluster or 'the cluster'} well. The numbers on these pages are this cluster's{f' ({site["name"]})' if site.get('name') else ''}.
slurp checks your scripts and jobs against the [rule catalogue](rule:); every finding links to its rule.
{f'The site documentation: {docs}' if docs else ''}

## Slurm in five minutes

- **sbatch job.sh** submits a batch script: it waits in the queue, then runs on the first node of its allocation. Its
  output goes to a file (`--output`). This is how almost all work should run.
- **srun program** inside the script starts the parallel part: one copy per task, on all nodes of the job. Without
  srun, only the first node works ([B01](rule:B01)).
- **salloc** (or *Interactive job*, `i` in the job list) holds nodes for interactive work; shells on them open from the
  job window. Give it a short time and cancel it when done ([B10](rule:B10)).
- **squeue --me** lists your queued jobs, **sacct** finished ones, **scancel** cancels: slurp shows all of that.
- A job asks for **nodes**, **tasks** (processes, e.g. MPI ranks), **CPUs per task** (threads), **GPUs**, **memory**
  and **time**. It gets exactly that, and is charged for it, whether it uses it or not.

Your accounts here: {accounts}. Every job is charged to one (`--account`, [R06](rule:R06)).

## Writing a job script

1. The first line is `#!/bin/bash -l` ([S02](rule:S02)).
2. All `#SBATCH` lines come right after it, before any command: later ones are ignored ([S03](rule:S03)).
3. Write units: `--mem=4G` (not 4: that is 4 MB, [R01](rule:R01)), `--time=02:00:00` (2:00 is two minutes,
   [R02](rule:R02)). `#SBATCH` lines do not expand `$VARIABLES` or `~` ([S05](rule:S05)).
4. Give logs the job id: `--output=logs/%x_%j.out`, and create `logs/` before submitting: a missing log directory
   makes the job fail without any message ([P01](rule:P01), [B05](rule:B05)).
5. Set up the environment in the script: `module purge`, then exact versions ([E01](rule:E01)).
6. Stop on errors: `set -eo pipefail`, and `cd dir || exit 1` ([S07](rule:S07)).
7. Ask for realistic time: short jobs start sooner, because the scheduler fits them into gaps (backfill, [U01](rule:U01)).
8. Make it work on its own: set up the whole environment in the script ([G01](rule:G01)) and name its directory once
   at the top ([G18](rule:G18)), so that it runs the same after a fresh login, from any directory.

**New job script** (`n` in the job list) writes such a script for the usual kinds of jobs, with this cluster's numbers.
Opening a script in the file browser shows its problems; **Explain** shows what Slurm makes of every line, **Test**
asks Slurm whether it accepts it and when it would start.

## Common mistakes

{rule_list("B")}

And the ones about the requests:

{rule_list("R")}

## Reproducible, portable jobs

A job script should run the same for anyone, any time: log in, `sbatch job.sh`, done. The usual ways it does not:

- **It needs a prepared shell** ([G01](rule:G01)): modules, a uenv or a Python environment loaded before `sbatch`,
  which the job inherits. After a fresh login it fails. Put the setup in the script; `#SBATCH --export=NONE`
  enforces it (then `export SLURM_EXPORT_ENV=ALL` after the setup, for the srun steps). slurp compares the
  environment the job was submitted with against what the script sets up, and its checks replay the setup after
  a fresh login.
- **It only works from one directory** ([G18](rule:G18)): `./sim`, `input.dat`, `logs/…` are relative to wherever
  `sbatch` runs. Name the directory once: `#SBATCH --chdir=/path/to/run` (logs are opened before the script runs,
  so a `cd` inside does not move them). `$0` does not help: it is Slurm's copy of the script ([G19](rule:G19)).
- **Failures look like successes** ([G02](rule:G02)): `echo done` after `srun` makes a crashed run COMPLETED.
  Use `set -eo pipefail`.
- **Hard-coded counts** ([G04](rule:G04)): `srun -n 128` breaks when the request changes; let srun take the
  allocation, or use `$SLURM_NTASKS` and `$SLURM_CPUS_PER_TASK`.
- **Runs that overwrite each other** ([G05](rule:G05)): one directory per run, or the job id in the file names.
- **No record** ([G06](rule:G06)): print `module list`, the code's git commit, the node and the date into the log.
- **Submitted from inside a job** ([G03](rule:G03)) or **interactive commands** in the script ([G09](rule:G09)).

## Arrays and dependencies

- **Arrays** run one script many times: `#SBATCH --array=1-100%10` (100 tasks, at most 10 at once). Each task has its
  `$SLURM_ARRAY_TASK_ID`: use it to pick the input ([B03](rule:B03)), and give each task its log with `%A_%a`
  ([G07](rule:G07)). Arrays are much better than thousands of separate jobs or srun in a loop ([B14](rule:B14)).
- **Dependencies** chain jobs: `sbatch --dependency=afterok:<jobid> next.sh` starts `next.sh` when the first succeeded.
  `afterany` starts it whatever happened. If the first fails, an `afterok` job waits forever; add
  `--kill-on-invalid-dep=yes` ([B12](rule:B12)). `first=$(sbatch --parsable a.sh)` gives the id for the next one.

## Software: modules, stacks, Python

- **Modules** set up compilers and libraries: `module avail`, `module spider name`, `module load name/version`. Load the
  same ones you built with, in every job script, with versions ([E01](rule:E01), [P05](rule:P05)).
- **Site stacks** ({'uenv on Alps: `--uenv=` and `--view=` in the script' if 'uenv' in site.get('options', []) else 'uenv, spack, EasyBuild'}) give consistent sets of
  software; use them before building your own.
- **Python**: create environments once, not in the job ([E02](rule:E02)); on parallel filesystems many small files make
  every start slow ([P07](rule:P07)): containers or squashfs images are faster.
- The checks of the job window and the script view load the script's modules on the login node (as after a fresh
  login) and check that every program is found and finds its shared libraries.

## Filesystems and quotas

- **$HOME**: small, backed up: sources, scripts, small results. Not for job output, logs included ([Q03](rule:Q03),
  [Q07](rule:Q07): `--output` and `--error` on scratch).
- **$SCRATCH**{f" ({facts.env.get('SCRATCH')})" if facts and facts.env.get('SCRATCH') else ''}: big and fast, not backed up{f', files unused for {site["scratch_purge_days"]} days are deleted' if site.get('scratch_purge_days') else ''}
  ([Q04](rule:Q04), [Q05](rule:Q05)). Run jobs here, and start the programs of large runs from here: with many
  ranks all read the program at the same moment, which scratch takes and home does not ([P09](rule:P09); or
  `srun --bcast`).
- **Project / store**: permanent; copy what you keep there.
- **Quotas** count space *and* files. When either is full, writes fail: `Disk quota exceeded` ([Q01](rule:Q01)).
  **Quota** (`Q`) shows yours, **Old files in scratch** (`X`) what the purge would take.
- Parallel filesystems hate many small files: pack them (HDF5, tar), avoid tens of thousands in one directory
  ([Q06](rule:Q06)).
- The node's `/tmp` is local and wiped after the job: copy results back ([B07](rule:B07)).

## NUMA placement

A node of this cluster's default partition{f' ({p.name})' if p else ''} has **{cores} cores in {domains} NUMA domains**
({per} cores each){f' and {gpus} GPUs' if gpus else ''}. Every domain has its own memory (and, on GPU nodes, its own
GPU): a core reaches its own domain's memory fast, the others slower. Placement means: keep each task and its
threads inside one domain, next to its memory and its GPU.

Partitions:

{topology_table(facts)}

**Recipes** for one node:

| Job | Tasks/node | CPUs/task | Binding |
|---|---|---|---|
| Pure MPI | {cores} | 1 | `srun --cpu-bind=cores` |
| Hybrid MPI + OpenMP | {domains} | {per} | `srun --cpu-bind=cores`, `OMP_PLACES=cores`, `OMP_PROC_BIND=close` |
| OpenMP only | 1 | {cores} | `OMP_PLACES=cores`, `OMP_PROC_BIND=spread` |{f'''
| GPU | {gpus} | {max(cores // gpus, 1)} | `--gpus-per-task=1`, `srun --cpu-bind=cores` |''' if gpus else ''}

Always:

```bash
#SBATCH --hint=nomultithread                     # one thread per core
export OMP_NUM_THREADS=$SLURM_CPUS_PER_TASK      # threads = CPUs of the task (R09)
export OMP_PLACES=cores OMP_PROC_BIND=close      # bound, next to each other (N02)
export SRUN_CPUS_PER_TASK=$SLURM_CPUS_PER_TASK   # srun does not inherit --cpus-per-task (N04)
srun --cpu-bind=cores ./app
```

Check it: **Placement** in the job window of a running job draws its nodes, NUMA domain by NUMA domain, with
where every task may run and where its threads are, and names the problems ([N05](rule:N05)): shared cores, tasks
spread over domains, unbound tasks, GPUs used from the wrong domain ([N03](rule:N03)).

## GPUs

- Request them: `--gpus-per-node`, or better `--gpus-per-task=1` so that each task sees its own GPU ([N03](rule:N03)).
- Build for the GPUs of the cluster{f' ({site["cuda_arch"]})' if site.get('cuda_arch') else ''} ([P06](rule:P06)).
- Watch them: **Query runtime diagnostics…** in the job window shows GPU memory; `nvidia-smi` on the node (Run on the nodes).
- Idle GPUs are expensive: a GPU job that does not use them should not ask for them ([R07](rule:R07)).

## When a job fails

1. The **state** says a lot ([U03](rule:U03)): `OUT_OF_MEMORY` (more `--mem`), `TIMEOUT` (more `--time` or checkpoints,
   [U06](rule:U06)), `NODE_FAIL` (resubmit), `FAILED` (the program's exit code).
2. The **end of the logs**: the job window looks for known errors in them ([U05](rule:U05)): missing modules and
   libraries, quota, crashes, MPI.
3. **No log at all**: the log directory did not exist ([P01](rule:P01)), or the script was rejected.
4. **What changed** (failed jobs, job window): compares the script and the command line with the last run of the
   same job that worked.
5. Crashes leave **core dumps**: the job window lists them, GDB opens them.

## Being a good neighbour

- Login nodes are shared: no heavy computing there ([B09](rule:B09)); use an interactive job.
- Ask for what you use: idle cores, GPUs and hours are taken from others ([U01](rule:U01), [U02](rule:U02)).
- Few big files rather than many small ones; arrays rather than floods of tiny jobs.
"""

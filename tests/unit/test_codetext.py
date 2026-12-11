"""The code in the rules' plain words (codetext): options, variables, assignments, commands with their arguments,
paths and Slurm's log patterns, as inline code in Markdown (else OMP_PLACES=cores OMP_PROC_BIND's _ is emphasis)."""
from slurp.checks import engine as c
from slurp.codetext import code_markdown, code_pieces


def test_the_code_in_words(check):
  cases = {
    "export OMP_PLACES=cores OMP_PROC_BIND=close, and srun --cpu-bind=cores (with --hint=nomultithread to use one thread per core).":
      "`export OMP_PLACES=cores OMP_PROC_BIND=close`, and `srun --cpu-bind=cores` (with `--hint=nomultithread` to use one thread per core).",
    "Always write the unit: --mem=4G, --mem-per-cpu=2000M.": "Always write the unit: `--mem=4G`, `--mem-per-cpu=2000M`.",
    "Use the task id: input=inputs/case_${SLURM_ARRAY_TASK_ID}.dat.": "Use the task id: `input=inputs/case_${SLURM_ARRAY_TASK_ID}.dat`.",
    "Start the script with #!/bin/bash -l (or #!/bin/bash).": "Start the script with `#!/bin/bash -l` (or `#!/bin/bash`).",
    "(mkdir -p run_$SLURM_JOB_ID && cd run_$SLURM_JOB_ID), %j in #SBATCH lines": "(`mkdir -p run_$SLURM_JOB_ID && cd run_$SLURM_JOB_ID`), `%j` in `#SBATCH` lines",
    "or the default slurm-%j.out in $HOME.": "or the default `slurm-%j.out` in `$HOME`.",
    "literal counts (-n 128, -np 64)": "literal counts (`-n 128`, `-np 64`)",
    "cd /path/to/run || exit 1": "`cd /path/to/run || exit 1`",
    "no code here: MPI and OpenMP, 4 MB, 1/2 of it, H100/GH200.": "no code here: MPI and OpenMP, 4 MB, 1/2 of it, H100/GH200.",
  }
  for text, want in cases.items():
    got = code_markdown(text)
    check(f"{text[:50]} …", got == want, got)
  check("what is between backticks stays code, once", code_pieces("run `a_b c` now") == [("run ", False), ("a_b c", True), (" now", False)])
  check("the rest goes through words() (the catalogue's links)", code_markdown("see R01 for --mem", lambda s: s.replace("R01", "[R01]"))
        == "see [R01] for `--mem`")


def test_the_catalogue_writes_code_as_code(check):
  md = c.rules_markdown()
  n02 = md.split("### N02 ", 1)[1].split("### ", 1)[0]
  check("N02's fix: its exports and srun as inline code",
        "**How to fix:** `export OMP_PLACES=cores OMP_PROC_BIND=close`, and `srun --cpu-bind=cores`" in n02, n02)
  check("…its rule ids still links", "[E01](rule:E01)" in md.split("### E06 ", 1)[1].split("### ", 1)[0])

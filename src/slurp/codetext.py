"""The pieces of a text that are code (an option, a variable, an assignment, a command with its arguments, a path), for
the texts that say them in plain words (the rules' what, why and how to fix, the findings): code_pieces splits a text
into them, code_markdown writes them as Markdown's inline code (else Markdown takes OMP_PLACES=cores OMP_PROC_BIND's
underscores for emphasis). What is already between backticks stays code."""
import re

COMMANDS = r"""\#SBATCH|export|srun|sbatch|salloc|sbcast|sacct|mpirun|mpiexec|nvcc|ulimit|source|cd|mkdir|rm|cp|sed|dos2unix|set|dirname|unset|python|module\ (?:load|swap|use|unload)|conda\ activate|uenv\ (?:start|run|view)"""  # (escaped: the pattern is verbose)
# an argument of a command, or the value of an option or an assignment: no blank, not ending with a sentence's mark
VALUE = r"""[^\s,;()]*[^\s,;().:]"""
QUOTED = r"""'[^'\s]*'|"[^"\s]*\""""
ARG = rf"""(?:-{{1,2}}[\w-]+(?:=(?:{VALUE})?)?|[A-Za-z_][\w]*=(?:{VALUE})?|{QUOTED}|"?\$[^\s,;)]*[^\s,;).]|\S*[=/$%~]\S*[^\s,;().:]|\.{{1,2}}/\S*[^\s,;().:]|\d+(?![\w.:])|[\w-]+\.(?:sh|py|txt|out|err|log|dat|h5|toml|yaml|json)\b|\|\|\ exit(?:\ \d+)?|&&\ (?:{COMMANDS})|pipefail)"""
LOG_PATTERN = r"""[%][AajJxNnstu]"""  # (Slurm's patterns in a log's name)
CODE = re.compile(rf"""
  (?<![\w$-])(?:{COMMANDS})(?:\ +{ARG})+                        # a command with its arguments: srun --cpu-bind=cores
  | (?<![\w!])\#!/[^\s,;)]+(?:\ -\w+)?                                 # a first line: #!/bin/bash -l
  | (?<![\w])\#\ slurp:\ ignore(?:\ [A-Z]\d\d)+                  # a mute comment
  | (?<![\w-])\#SBATCH\b | (?<![\w-])module\ purge\b             # (alone)
  | (?<![\w%.-])[\w.-]*{LOG_PATTERN}(?:[\w.%-]*[\w%])?           # a log's name or pattern: slurm-%j.out, %A_%a
  | (?<![\w-])-{{1,2}}[A-Za-z][\w-]*(?:=(?:{VALUE})?)?(?:\ (?:(?=["$])"?\$[^\s,;)]*[^\s,;).]|\d+(?![\w.:])))?  # an option: --mem=4G, -n $SLURM_NTASKS, -np 64
  | (?<![\w$])[A-Z][A-Z0-9]+_(?:[A-Z0-9_*…]*)(?:=(?:{VALUE})?)?  # a variable's name: OMP_PLACES, SLURM_*, SLURM_
  | (?<![\w$])(?:PATH|MODULEPATH|TMPDIR)\b(?==|\s|[,.;)]|$)      # (a few without an underscore)
  | [\w./=~-]*\$(?:\{{[^}}\s]+\}}|\w+|…)(?:[^\s,;)]*[^\s,;).])?  # a variable's value: $SLURM_JOB_ID, input=inputs/case_$(the task id).dat
  | (?<![\w/.])(?:~|\.{{1,3}})?/[\w.\-/*]+[\w*/]                 # a path: /var/spool/…, ~/.bashrc, ./sim
  | (?<![\w])sm_\d+                                              # a GPU's architecture
""", re.X)


def code_pieces(text):
  """The text in pieces: [(text, is_code)], in its order (a piece between backticks: code, without them)"""
  out = []
  for i, part in enumerate(re.split(r"(`[^`]*`)", text or "")):
    if i % 2:
      out.append((part[1:-1], True))
      continue
    at = 0
    for m in CODE.finditer(part):
      if m.start() > at:
        out.append((part[at:m.start()], False))
      out.append((m.group(0), True))
      at = m.end()
    if at < len(part):
      out.append((part[at:], False))
  return [p for p in out if p[0]]


def code_markdown(text, words=lambda s: s):
  """The text as Markdown, its code as inline code; words(s): what the rest becomes (e.g. its rule ids as links)"""
  return "".join(f"`{s}`" if code and "`" not in s else f"`` {s} ``" if code else words(s) for s, code in code_pieces(text))

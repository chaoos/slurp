"""Run on the nodes of a running job, as both frontends do it (the TUI: ui/screens/job.py; the web UI:
web/job_nodes.py): whether a command can run, what a run says, the title of its output; the output read only, cleaned
of the terminal's codes. The run is cluster/details.py's run_on_nodes."""

import re


def why_not_run(cmd, job):
  """Why the command cannot run on the nodes of the job now: (severity, text), None when it can"""
  if not cmd:
    return "warning", "enter a command first"
  if not job.running:
    return "error", "the job is not running"
  return None

def running_text(cmd, node):
  """What a run says when it starts (node None: on all nodes)"""
  return f"running '{cmd}' on {node or 'all nodes'} ..."

def output_title(cmd, node):
  """The title of a run's output (the last of its crumbs)"""
  return f"{cmd} @ {node or 'all nodes'}"

# (a colour and the like; a title up to its BEL, the next ESC or the line's end: clean)
SEQUENCES = re.compile(r'\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07\x1b\n]*\x07')
# (what ends a line for the terminal's text area, and not for wc, an editor or slurp: a page's end, as Fortran programs write, U+2028 …)
BREAKS = re.compile("[\v\f\x1c-\x1e\x85\u2028\u2029]")

def clean(text):
  """Remove terminal escape sequences and lines overwritten with carriage returns; only \\n ends a line (BREAKS)"""
  # (linear in the text: from a line's start only, an OSC up to its BEL or the next ESC; a line of MBs without \r took
  # minutes, quadratic, holding the UI's loop: the web UI's for every browser)
  text = SEQUENCES.sub("", text).replace("\r\n", "\n")
  if "\r\n" in text: # (a terminal in a terminal ends its lines with \r\r\n)
    text = re.sub(r'(?<!\r)\r+\n', '\n', text)
  return BREAKS.sub(" ", re.sub(r'(?m)^[^\n]*\r', '', text))

"""The findings of a check in a browser (the TUI's FindingsView, ui/screens/checks.py), for the Checks of a job
(web/job_checks.py) and the script view (web/scriptview.py): the summary line, one entry per finding (why it matters,
how to fix it with Copy, the rule in the catalogue, Go to line, Mute), the lines of a script marked by its findings,
and the dialog of a Fixed copy. slurp/findings.py says what they say."""

import json

from .. import findings
from ..codetext import code_pieces
from ..checks import engine as checks
from .joblist import STYLE_CLASS
from .guides import keyless # noqa: F401 (the texts of the checks: the web's way to the guides; also the job's and the script's)
from .help import help_corner
from .clipboard import copy_button

# the styles of the texts of the checks (Rich's names), as the page's classes: the job list's, and the colours of
# Placement's tasks
STYLES = {**STYLE_CLASS, "cyan": "text-cyan-8", "magenta": "text-purple-7", "bright_cyan": "text-cyan-5",
          "bright_magenta": "text-purple-4", "bright_green": "text-green-5", "bright_yellow": "text-amber-6",
          "bright_blue": "text-blue-5", "bright_red": "text-red-5"}
LINK = "text-primary cursor-pointer underline"
TITLE = {checks.ERROR: "text-red-8", checks.WARNING: "text-amber-9", checks.INFO: ""} # (an entry: the TUI's $error, $warning)
MARK = {checks.ERROR: "bg-red-1", checks.WARNING: "bg-amber-1", checks.INFO: "bg-cyan-1"} # (a line of the script with findings)
AT_LINE = "outline: 2px solid var(--q-primary); outline-offset: -2px" # (the line a finding went to)
INLINE = "display: inline; white-space: pre-wrap"
MONO = "font-family: monospace"
MUTE_SCRIPT_TIP = "adds # slurp: ignore to the script"


def style_class(style):
  """The page's classes of a style name ("bold red", "dim", a colour)"""
  return STYLES[style] if style in STYLES else " ".join(STYLES.get(word, "") for word in style.split())

def coded(parts):
  """Parts with their code (options, variables, commands, paths: codetext) as parts of the style "code" """
  out = []
  for part in parts:
    if len(part) == 2 and not part[1]:
      out += [(text, "code" if code else "") for text, code in code_pieces(part[0])]
    else:
      out.append(part)
  return out


def show_parts(parts, on_link=None, mono=False):
  """Parts (text, style; a link (text, "link", target)) as one text that flows, in the current container"""
  from nicegui import ui
  for part in parts:
    label = ui.label(part[0]).style(INLINE + ("; " + MONO if mono else ""))
    if len(part) == 3:
      label.classes(LINK)
      if on_link is not None:
        label.on("click", lambda _, target=part[2]: on_link(target))
    else:
      label.classes("slurp-code" if part[1] == "code" else style_class(part[1]))


class FindingsList:
  """The summary line and an entry per finding, made in the current container. on_catalogue(rule id; "": the top),
  on_copy(f), on_mute(f) (everywhere), on_line(line) (Go to line), on_mute_script(f) (Mute … in this script: the
  script view's)"""

  def __init__(self, on_catalogue, on_copy, on_mute, on_line, on_mute_script=None):
    from nicegui import ui
    self.on_catalogue, self.on_copy, self.on_mute, self.on_line = on_catalogue, on_copy, on_mute, on_line
    self.on_mute_script = on_mute_script
    self.entries = [] # [(a finding's key, its entry)], as shown
    self.summary = ui.element("div").classes("w-full")
    self.list = ui.column().classes("w-full gap-0")

  def show_summary(self, parts):
    self.summary.clear()
    with self.summary:
      show_parts(parts, lambda _: self.on_catalogue(""))

  def show(self, found, lines=True):
    """The entries of findings (the same findings again, e.g. a check's second part: they stay as they are, else they
    are made anew, those that were open open again); lines: Go to line (a script is shown)"""
    from nicegui import ui
    keys = [findings.finding_key(f) for f in found]
    if self.entries and keys == [k for k, _ in self.entries]:
      return
    expanded = {k for k, entry in self.entries if entry.value}
    self.list.clear()
    self.entries = []
    with self.list:
      for f, key in zip(found, keys):
        with ui.expansion(findings.finding_title(f), value=key in expanded).classes("w-full") \
               .props(f'dense header-class="{TITLE[f.severity]}"') as entry:
          self.entry_body(f, lines)
        self.entries.append((key, entry))

  def clear(self):
    self.list.clear()
    self.entries = []

  def entry_body(self, f, lines):
    """Why it matters, how to fix it (a snippet to copy), the rule in the catalogue; its line in the script, Mute"""
    from nicegui import ui
    with ui.column().classes("w-full gap-1 q-pl-lg q-pb-sm"):
      for line in findings.finding_parts(f):
        with ui.element("div").classes("w-full"):
          show_parts(coded([(keyless(p[0]), *p[1:]) for p in line]), lambda target: self.on_catalogue(target.partition(":")[2]))
      if f.snippet:
        with ui.row().classes("items-start gap-2 w-full no-wrap"):
          ui.label(f.snippet).classes("col q-px-sm bg-grey-2 rounded-borders").style(f"white-space: pre; {MONO}; overflow-x: auto")
          copy_button(lambda: self.on_copy(f), "copy the fix").style("flex-shrink: 0")
      with ui.row().classes("gap-2"):
        if f.line and lines:
          ui.button(f"Go to line {f.line}", on_click=lambda: self.on_line(f.line)).props("no-caps dense flat")
        ui.button(f"Mute {f.rule.id} everywhere", on_click=lambda: self.on_mute(f)).props("no-caps dense flat") \
          .tooltip(findings.MUTE_TIP)
        if self.on_mute_script is not None:
          ui.button(f"Mute {f.rule.id} in this script", on_click=lambda: self.on_mute_script(f)).props("no-caps dense flat") \
            .tooltip(MUTE_SCRIPT_TIP)


# (a tap on a touch screen moves the browser's caret, and the editor hears of it by an event after it: when its lines change before
# that, it puts the caret back to where it was. So it looks first)
MARKS = """((id, marks, tips) => { getElement(id)?.editor?.observer.flush();
  runMethod(id, "setDecorations", marks); runMethod(id, "setLineTooltips", tips); })(%d, %s, %s)"""


def mark_lines(editor, found, at_line=None):
  """The lines of a script (in a codemirror) with findings marked (by the most severe; their findings as the line's
  tooltip), the line a finding went to outlined"""
  lines = (editor.value or "").count("\n") + 1
  worst, tips = {}, {}
  for f in found:
    if f.line and 1 <= f.line <= lines:
      if f.line not in worst or checks.SEVERITY_ORDER[f.severity] < checks.SEVERITY_ORDER[worst[f.line]]:
        worst[f.line] = f.severity
      tips.setdefault(f.line, []).append(findings.finding_title(f, with_line=False))
  marks = [{"kind": "line", "line": n, "class": MARK[severity]} for n, severity in sorted(worst.items())]
  if at_line and 1 <= at_line <= lines:
    marks.append({"kind": "line", "line": at_line, "attributes": {"style": AT_LINE}})
  tooltips = {n: "\n".join(t) for n, t in tips.items()}
  # (by the element's methods, not by its props: with one of them NiceGUI sends all, the text as slurp has it too, and what is just being
  # typed would go from the editor; the props are for one that is drawn again)
  with editor.props.suspend_updates():
    editor.decorations, editor.line_tooltips = marks, tooltips
  editor.client.run_javascript(MARKS % (editor.id, json.dumps([marks]), json.dumps([tooltips])))


async def fix_preview(path, target, old, new, done):
  """The dialog of a Fixed copy (the TUI's FixPreviewScreen): what the fixes change, as a diff of the script (path)
  and its copy (target) -> whether to write it"""
  from nicegui import ui
  from ..checks import fixes
  with ui.dialog() as dialog, ui.card().classes("w-full max-w-5xl"):
    help_corner("FixPreviewScreen")
    ui.label(f"Fixed copy of {path}").classes("font-bold")
    ui.label(fixes.fixes_text(done)).style("white-space: pre-wrap")
    ui.code(fixes.fixes_diff(path, target, old, new), language="diff").classes("w-full slurp-dialog-body") \
      .style("max-height: 55dvh; overflow: auto")
    with ui.row().classes("w-full justify-end slurp-dialog-buttons"):
      ui.button("Cancel", on_click=lambda: dialog.submit(False)).props("no-caps flat")
      ui.space() # (Cancel at the left, the actions at the right)
      ui.button(f"Write {target.rsplit('/', 1)[-1]}", on_click=lambda: dialog.submit(True)).props("no-caps")
  write = await dialog
  if not dialog.is_deleted:
    dialog.delete()
  return bool(write)

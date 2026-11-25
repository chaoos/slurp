"""The Checks of a job (the TUI's #checks-bar and FindingsView, ui/screens/job.py and ui/screens/checks.py): Check,
Placement, Fixed copy…, What changed, Rule catalogue, the summary line and one entry per finding (slurp/findings.py
says what they say); and, the owner's addition, the checked script read only with line numbers, the lines of the
findings marked, each reachable from its finding.

A job's check is shared by its views (ui/webcore_checks.py): this view shows the latest one, its own (on open and on
Check, with the tab's connection) or another view's (the TUI's job window, another browser: the tab's topic "checks")."""

from .. import findings
from ..checks import engine as checks
from ..checks import placement
from ..cluster import remote
from ..cluster.jobs import FAILED_JOB_STATES
from ..state import log
from .joblist import STYLE_CLASS
from .jobview import SECTION, TextView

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

# (the scroll to a part of a dialog, once the dialog shows it)
SCROLL = ('(function go(n) {{ const e = document.getElementById("{id}"); if (e && e.offsetParent !== null) '
          'e.scrollIntoView({{block: "start"}}); else if (n > 0) setTimeout(() => go(n - 1), 100); }})(50);')


def style_class(style):
  """The page's classes of a style name ("bold red", "dim", a colour)"""
  return STYLES[style] if style in STYLES else " ".join(STYLES.get(word, "") for word in style.split())

def keyless(text):
  """A text of the checks without the TUI's key of the guides (F1): the web UI has no keys (and the guides come later)"""
  return text.replace(" (F1)", "")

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
      label.classes(style_class(part[1]))


class ChecksSection:
  """The checks of a job in one browser: the latest check of the job, this view's own or another view's, and the
  script it checked"""

  def __init__(self, view):
    from nicegui import ui
    self.view = view
    self.shown = None    # the check shown (findings.Checked)
    self.entries = []    # [(a finding's key, its entry)], as shown
    self.live = None     # Placement's result: the next checks see where the tasks run
    self.running = None  # this view's own check while it runs (its results follow: other views' are not shown)
    self.got = False     # …something of it came
    self.opened = False  # the checks ran when the job opened
    self.at_line = None  # the line of the script a finding went to (marked)
    self.script = None   # the checked script, read only (made with the first one)
    self.rules = None    # the rule catalogue (made when it is first asked for), What changed: their dialogs
    self.changes = None
    with ui.row().classes("items-center gap-2 w-full") as self.bar: # (also the place of the dialogs: they stay while it does)
      ui.label("Checks").classes(SECTION)
      ui.button("☑ Check", on_click=lambda: self.run(asked=True)).props("no-caps dense") \
        .tooltip("all checks of the script and the job: the record, paths, quota and logs, then the script's environment "
                 "(its setup replayed after a fresh login, the programs' libraries)")
      self.placement_button = ui.button("Placement", on_click=self.placement).props("no-caps dense") \
        .tooltip("where the tasks and threads of the running job are: cores, NUMA domains, GPUs")
      ui.button("Fixed copy…", on_click=self.fixed_copy).props("no-caps dense") \
        .tooltip("the fixes that are safe to make, in a copy of the script next to the job (then Submit there)")
      self.changed_button = ui.button("What changed", on_click=self.what_changed).props("no-caps dense") \
        .tooltip("the script and the command line, compared with the last run of this job that worked")
      ui.button("Rule catalogue", on_click=lambda: self.catalogue()).props("no-caps dense")
    self.summary = ui.element("div").classes("w-full")
    self.list = ui.column().classes("w-full gap-0")
    self.script_box = ui.column().classes("w-full gap-1")
    self.script_box.visible = False
    self.unsubscribe = view.panel.view.hub.subscribe(view.client, view.uid, "checks", self.shared)

  def update(self):
    """After the job changed (it loaded): Placement while it runs, What changed for one that failed; the checks run when
    the job opens (not on a reload, as in the TUI), the latest check of the job shown meanwhile"""
    job = self.view.job
    self.placement_button.visible = job.running
    state = job.state.split()[0].rstrip("+") if job.state else ""
    self.changed_button.visible = not job.queued and state in FAILED_JOB_STATES
    if not self.opened:
      self.opened = True
      kept = findings.kept(self.view.uid, self.view.jid)
      if kept is not None:
        self.show(kept)
      self.run()

  def tick(self):
    pass

  def caption(self):
    cluster = self.view.cluster()
    return cluster.name if cluster is not None else None

  def reachable(self, asked=True):
    """The job's tab can be asked (this machine, or a connection: the work waits while it is not ready); else it says
    so (asked: notified)"""
    from nicegui import ui
    cluster = self.view.cluster()
    if cluster is None or self.view.job is None:
      return False
    if cluster.destination and cluster.connection is None:
      if asked:
        ui.notify(f"not connected to {cluster.destination}", type="warning", caption=cluster.name)
      return False
    return True

  # ---- this view's check
  def run(self, asked=False):
    """All checks of the script and the job (the TUI's run_checks), with the tab's connection: the summary says so and
    the entries stay until the first part comes (the record, paths, quota and logs), then the environment (replayed on
    the login node, seconds later)"""
    if not self.reachable(asked):
      cluster = self.view.cluster()
      if not asked and self.shown is None and cluster is not None and cluster.destination: # (opened: why nothing shows)
        self.show_summary([(f"not connected to {cluster.destination}", "dim")])
      return
    view, job, live = self.view, self.view.job, self.live
    sched = view.scheduler
    token = self.running = object()
    self.busy()
    def body():
      try:
        first, ctx = checks.check_job(job, full=True, live=live)
        remote.check_cancelled()
        sched.deliver(lambda: self.checked(token, first, ctx, ctx.script is not None))
        if ctx.script is None:
          return
        from ..checks.environment import replay_environment
        ctx.replay = replay_environment(ctx)
        second = checks.run_rules(ctx)
        remote.check_cancelled()
        sched.deliver(lambda: self.checked(token, second, ctx, False))
      finally:
        sched.deliver(lambda: self.ended(token))
    remote.start_worker(sched, body, "checks", connection=view.connection(), name="check_worker")

  def checked(self, token, found, ctx, environment_follows):
    """A part of this view's check came: shown, and shared with the job's other views"""
    from nicegui import background_tasks
    if self.running is not token: # (a newer check runs)
      return
    self.got = True
    checked = findings.Checked(found, ctx, environment_follows, by=id(self))
    self.show(checked)
    background_tasks.create(self.keep(checked), name="checks of a job kept")

  async def keep(self, checked):
    try:
      await self.view.core.keep_checks(self.view.uid, self.view.jid, self.view.job, checked)
    except Exception as e: # (slurp ends)
      log.debug(f"the checks of job {self.view.jid} are not kept: {e!r}")

  def ended(self, token):
    """This view's check ended: other views' checks are shown again; one that brought nothing (it failed, the error is
    told) leaves the summary of what is shown"""
    if self.running is not token:
      return
    self.running = None
    if not self.got:
      self.show_summary(self.summary_parts())

  def shared(self, data):
    """A check of the tab's: this job's by another view is shown, unless this view's own runs (its results follow)"""
    if self.summary.is_deleted: # (the job's subtab was closed)
      self.unsubscribe()
      return
    jid, checked = data
    if jid == self.view.jid and checked.by != id(self) and self.running is None:
      self.show(checked)

  # ---- the findings (the TUI's FindingsView)
  def busy(self):
    """A check runs: the summary says so, the entries stay (and open ones open) until its results"""
    self.got = False
    self.show_summary([(findings.CHECKING, "dim")])

  def summary_parts(self):
    return findings.summary_parts(self.shown.findings, self.shown.note) if self.shown is not None else []

  def show_summary(self, parts):
    self.summary.clear()
    with self.summary:
      show_parts(parts, lambda _: self.catalogue())

  def show(self, checked):
    """A check: its summary; its entries (the same findings again, e.g. its second part: they stay as they are, else
    they are made anew, those that were open open again); the script with the lines of the findings"""
    from nicegui import ui
    self.shown = checked
    self.show_summary(self.summary_parts())
    self.show_script()
    keys = [findings.finding_key(f) for f in checked.findings]
    if self.entries and keys == [k for k, _ in self.entries]:
      return
    expanded = {k for k, entry in self.entries if entry.value}
    self.list.clear()
    self.entries = []
    with self.list:
      for f, key in zip(checked.findings, keys):
        with ui.expansion(findings.finding_title(f), value=key in expanded).classes("w-full") \
               .props(f'dense header-class="{TITLE[f.severity]}"') as entry:
          self.entry_body(f)
        self.entries.append((key, entry))

  def entry_body(self, f):
    """Why it matters, how to fix it (a snippet to copy), the rule in the catalogue; its line in the script, Mute"""
    from nicegui import ui
    with ui.column().classes("w-full gap-1 q-pl-lg q-pb-sm"):
      for line in findings.finding_parts(f):
        with ui.element("div").classes("w-full"):
          show_parts([(keyless(p[0]), *p[1:]) for p in line], lambda target: self.catalogue(target.partition(":")[2]))
      if f.snippet:
        with ui.row().classes("items-start gap-2 w-full no-wrap"):
          ui.label(f.snippet).classes("col q-px-sm bg-grey-2 rounded-borders").style(f"white-space: pre; {MONO}; overflow-x: auto")
          ui.button("Copy", on_click=lambda: self.copy(f)).props("no-caps dense flat")
      with ui.row().classes("gap-2"):
        if f.line and self.shown is not None and self.shown.script is not None:
          ui.button(f"Go to line {f.line}", on_click=lambda: self.go_to_line(f.line)).props("no-caps dense flat")
        ui.button(f"Mute {f.rule.id} everywhere", on_click=lambda: self.mute(f)).props("no-caps dense flat") \
          .tooltip(findings.MUTE_TIP)

  async def copy(self, f):
    """The fix to this browser's clipboard (where the browser lets the page: else to copy by hand)"""
    from .clipboard import copy_text
    await copy_text(f.snippet, f"the fix for {f.rule.id}", self.caption(), self.view.box) # (the entries are drawn anew)

  async def mute(self, f):
    """Mute … everywhere: the rule into the config (the app's: on its loop), then this job checked again"""
    from nicegui import ui
    await self.view.core.mute_rule(f.rule.id)
    ui.notify(findings.MUTED.format(f.rule.id), timeout=6000, caption=self.caption())
    self.run()

  # ---- the script (the owner's addition: the job window of the TUI does not show it)
  def show_script(self):
    """The script the findings refer to (the submitted one, the accounting's, or the file as it is now; not the Files
    list's), read only, with line numbers; none known: no section (the summary's note says so)"""
    from nicegui import ui
    text = self.shown.script
    self.script_box.visible = text is not None
    if text is None:
      return
    text = text.replace("\r", "")
    if self.script is None:
      with self.script_box:
        ui.label("Script").classes(SECTION)
        self.script = ui.codemirror(text, language="Shell").classes("w-full").disable()
    elif self.script.value != text:
      self.script.value = text
      self.at_line = None
    lines = text.count("\n") + 1
    self.script.style(f"height: min(60vh, {lines * 1.5 + 1:.1f}em)")
    self.mark_lines()

  def mark_lines(self):
    """The lines with findings marked (by the most severe; their findings as the line's tooltip), the line gone to
    outlined"""
    lines = self.script.value.count("\n") + 1
    worst, tips = {}, {}
    for f in self.shown.findings:
      if f.line and 1 <= f.line <= lines:
        if f.line not in worst or checks.SEVERITY_ORDER[f.severity] < checks.SEVERITY_ORDER[worst[f.line]]:
          worst[f.line] = f.severity
        tips.setdefault(f.line, []).append(findings.finding_title(f, with_line=False))
    marks = [{"kind": "line", "line": n, "class": MARK[severity]} for n, severity in sorted(worst.items())]
    if self.at_line and 1 <= self.at_line <= lines:
      marks.append({"kind": "line", "line": self.at_line, "attributes": {"style": AT_LINE}})
    self.script.decorations = marks
    self.script.line_tooltips = {n: "\n".join(t) for n, t in tips.items()}

  def go_to_line(self, line):
    """A finding's line: the script scrolled there, the line marked"""
    if self.script is None:
      return
    self.at_line = line
    self.mark_lines()
    self.script.reveal_line(line)

  # ---- the bar's other actions
  async def placement(self):
    """Placement (a running job): where its tasks and threads run; with its result the job is checked again (N05)"""
    from nicegui import ui
    job = self.view.job
    if not job.running:
      ui.notify("the job is not running", type="warning", caption=self.caption())
      return
    if not self.reachable():
      return
    dialog = PlacementDialog(self.view, job)
    await dialog.dialog
    if not dialog.dialog.is_deleted:
      dialog.dialog.delete()
    result = dialog.result
    if result and not result.get("error"):
      self.live = result
      self.run()

  async def fixed_copy(self):
    """Fixed copy…: the fixes that are safe to make, as a diff of the script and its copy next to it; Write writes the
    copy (with the tab's connection)"""
    from nicegui import ui
    from ..checks import fixes
    checked = self.shown
    ctx = checked.ctx if checked is not None else None
    if ctx is None or ctx.script is None:
      ui.notify("no batch script known for this job", type="warning", caption=self.caption())
      return
    new, done = fixes.apply_fixes(ctx.script.text, checked.findings)
    if not done:
      ui.notify("none of the findings can be fixed automatically: see How to fix in each", timeout=6000, caption=self.caption())
      return
    base, target = fixes.fixed_copy_paths(self.view.job)
    with ui.dialog() as dialog, ui.card().classes("w-full max-w-5xl"):
      ui.label(f"Fixed copy of {base}").classes("font-bold")
      ui.label(fixes.fixes_text(done)).style("white-space: pre-wrap")
      ui.code(fixes.fixes_diff(base, target, ctx.script.text, new), language="diff").classes("w-full") \
        .style("max-height: 55vh; overflow: auto")
      with ui.row().classes("w-full justify-end"):
        ui.button("Cancel", on_click=lambda: dialog.submit(False)).props("no-caps flat")
        ui.button(f"Write {target.rsplit('/', 1)[-1]}", on_click=lambda: dialog.submit(True)).props("no-caps")
    write = await dialog
    if not dialog.is_deleted:
      dialog.delete()
    if write and self.reachable():
      self.write_copy(target, new)

  def write_copy(self, target, text):
    from nicegui import ui
    from ..checks import fixes
    caption = self.caption()
    def written(path):
      if path:
        ui.notify(f"wrote {path}", timeout=5000, caption=caption)
    remote.in_background(self.view.scheduler, lambda: fixes.write_copy(target, text), written, group="write",
                         connection=self.view.connection())

  def what_changed(self):
    """What changed (a job that failed): its script and command line against the last run that worked, read only"""
    if not self.reachable():
      return
    job = self.view.job
    if self.changes is None or self.changes.dialog.is_deleted:
      with self.bar:
        self.changes = TextView(f"job {job.jid} › what changed")
    view = self.changes
    view.dialog.open()
    view.show("", "loading …")
    def done(text):
      if text:
        view.show(text, "")
      else:
        view.dialog.close()
    remote.in_background(self.view.scheduler, lambda: checks.what_changed(job), done, group="changed",
                         connection=self.view.connection())

  def catalogue(self, rule_id=""):
    """The rule catalogue (at a rule): its dialog, made once"""
    if self.rules is None or self.rules.dialog.is_deleted:
      with self.bar:
        self.rules = Catalogue(self.view)
    self.rules.open(rule_id)


class PlacementDialog:
  """Placement of a running job (the TUI's PlacementScreen): placement.sh on its nodes, as a step of the job, with the
  tab's connection; a map of each node (NUMA domains, cores, GPUs) coloured by task, and the problems. However it is
  closed, its result is there (result)"""

  def __init__(self, view, job):
    from nicegui import ui
    from .workers import PageScheduler
    self.view, self.job, self.result = view, job, None
    with ui.dialog() as self.dialog, ui.card().classes("w-full max-w-6xl"):
      ui.label(f"Placement of job {job.jid}: where its tasks and threads run").classes("font-bold")
      with ui.column().classes("w-full gap-2 no-wrap").style("max-height: 70vh; overflow: auto"):
        self.problems = ui.element("div").classes("w-full")
        self.map = ui.element("div").classes("w-full")
        ui.label(placement.LEGEND).classes("text-grey-6") # (the TUI's says more: "NUMA guide: F1", the guides are later)
      with ui.row().classes("w-full justify-end"):
        ui.button("↻ Refresh", on_click=self.probe).props("no-caps flat")
        ui.button("Close", on_click=self.dialog.close).props("no-caps")
    self.scheduler = PageScheduler(view.client, self.dialog)
    self.dialog.open()
    self.probe()

  def fill(self, box, parts, mono=False):
    box.clear()
    with box:
      show_parts(parts, mono=mono)

  def probe(self):
    """Ask the nodes (again: an earlier asking stops)"""
    self.fill(self.problems, [(placement.ASKING, "dim")])
    job, sched = self.job, self.scheduler
    def body():
      result = placement.probe(job)
      remote.check_cancelled()
      sched.deliver(lambda: self.show(result))
    remote.start_worker(sched, body, "placement", connection=self.view.connection(), name="probe")

  def show(self, result):
    self.result = result
    self.fill(self.problems, placement.problem_parts(result))
    parts = []
    for node in result["nodes"]:
      parts += placement.node_map(node) + [("\n", "")]
    self.fill(self.map, parts, mono=True)


class Catalogue:
  """The rule catalogue, its text as it is (in M1: the TUI's is a window of its own), opened at a rule; the rules that
  do not apply on the tab's cluster say so as far as its facts are known (asked once, with the tab's connection)"""

  def __init__(self, view):
    from nicegui import ui
    from .workers import PageScheduler
    cluster = view.cluster()
    self.where = (cluster.destination or "Local") if cluster is not None else "Local" # (the tab's name, as its checks use it)
    self.rule_id = ""
    self.parts = {} # rule id ("": the top) -> its part of the text
    with ui.dialog() as self.dialog, ui.card().classes("w-full max-w-5xl"):
      with ui.row().classes("items-center w-full no-wrap"):
        self.title = ui.label("Rule catalogue").classes("font-bold")
        ui.space()
        ui.button("✕", on_click=self.dialog.close).props("flat dense")
      self.text = ui.column().classes("w-full gap-0 no-wrap").style("max-height: 75vh; overflow: auto")
    facts = checks.cached_facts(self.where)
    self.show(facts)
    if facts is None and cluster is not None and not (cluster.destination and cluster.connection is None):
      remote.in_background(PageScheduler(view.client, self.dialog), checks.gather_facts, self.facts_known, group="facts",
                           connection=view.connection())

  def open(self, rule_id=""):
    self.rule_id = rule_id
    self.title.text = "Rule catalogue" + (f" › {rule_id}" if rule_id else "")
    self.dialog.open()
    self.scroll()

  def scroll(self):
    from nicegui import ui
    part = self.parts.get(self.rule_id) or self.parts.get("")
    if part is not None:
      ui.run_javascript(SCROLL.format(id=part.html_id))

  def facts_known(self, facts):
    if facts is not None:
      self.show(facts)
      self.scroll()

  def show(self, facts):
    """The catalogue in parts, one per heading (outside its examples)"""
    from nicegui import ui
    sections, lines, example = [], [], False
    for line in keyless(checks.rules_markdown(facts, self.where, window=False)).split("\n"):
      if line.startswith("```"):
        example = not example
      if line.startswith("#") and lines and not example:
        sections.append(lines)
        lines = []
      lines.append(line)
    sections.append(lines)
    self.text.clear()
    self.parts = {}
    with self.text:
      for lines in sections:
        part = ui.label("\n".join(lines)).style(f"white-space: pre-wrap; {MONO}")
        words = lines[0].split()
        if not self.parts:
          self.parts[""] = part # (the top)
        elif lines[0].startswith("### ") and len(words) > 1:
          self.parts[words[1]] = part

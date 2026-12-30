"""The ? of every window: what the view shows, what it can do, its keys (from its live bindings)"""

from textual import on
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Static
from ...resources import icons

from ...helptexts import EVERYWHERE, VIEW_HELP # noqa: F401 (moved to slurp/helptexts.py, for both frontends)
from ...about import ABOUT, FACTS, _run, about_markdown, about_text # noqa: F401 (moved to slurp/about.py, for both frontends)

def progress_help_markdown():
  """What the progress of a job is, why it helps, how to get it, and how its estimates are made (the ? next to
  Progress file… in the job window; jobprogress: the web UI's too)"""
  from ... import jobprogress
  from .job import JobScreen
  return jobprogress.progress_help_markdown(JobScreen.PROGRESS_EVERY)

def help_markdown(screen):
  """The help of a window: its text, its own keys (from its live bindings), the keys of everywhere"""
  entry = None
  for cls in type(screen).__mro__:
    entry = VIEW_HELP.get(cls.__name__)
    if entry:
      break
  title, text = entry or (getattr(screen, "sub_title", "") or type(screen).__name__, "")
  def rows(classes):
    out, seen = [], set()
    for cls in classes:
      if not cls.__module__.startswith("slurp"):
        continue
      for b in cls.__dict__.get("BINDINGS", []):
        if not isinstance(b, Binding) or not b.description or b.action in seen:
          continue
        seen.add(b.action)
        key = b.key_display or ", ".join(screen.app.get_key_display(Binding(k, b.action)) for k in b.key.split(","))
        out.append(f"| `{key}` | {b.description} |")
    return out
  own = rows(type(screen).__mro__)
  everywhere = rows(type(screen.app).__mro__)
  out = [f"# {title}", text.strip() or "_No description yet._", ""]
  if own:
    out += ["## Keys of this window", "", "| Key | |", "|---|---|", *own, ""]
  out += ["## Everywhere", "", "| Key | |", "|---|---|", "| `?` | this help, for the window shown (also the **?** button) |",
          *[r for r in everywhere if "this help" not in r and "| Help |" not in r], "", EVERYWHERE]
  return "\n".join(out)

class ViewHelpScreen(ModalScreen):
  DEFAULT_CSS = """
  ViewHelpScreen { align: center middle; }
  #vh-dialog { width: 110; max-width: 96%; height: 90%; border: thick $accent; background: $surface; padding: 0 1; }
  #vh-doc { height: 1fr; }
  #vh-brand { height: 5; margin: 1 0 0 1; }
  #vh-logo { width: 17; }
  #vh-name { width: 1fr; padding-top: 1; }
  #vh-buttons { height: auto; align-horizontal: right; margin: 1 0 0 0; }
  #vh-buttons Button { margin-left: 1; }
  """
  BINDINGS = [Binding("escape", "close", "Close"), Binding("question_mark", "close", "Close", show=False)]

  def __init__(self, markdown, details=None):
    """details: text for Copy details (the About window: version and machine, for a bug report)"""
    super().__init__()
    self.markdown, self.details = markdown, details

  def compose(self):
    from .checks import DocViewer
    from rich.text import Text
    from ...resources import logo
    with Vertical(id="vh-dialog"):
      with Horizontal(id="vh-brand"):
        yield Static(Text("\n").join(logo.half_blocks()), id="vh-logo")
        yield Static(Text.assemble(("slurp", "bold"), "\n", (logo.TAGLINE, "dim"), "\n",
                                   ("jobs, files and nodes of Slurm clusters, in a terminal or a browser", "dim")), id="vh-name")
      yield DocViewer(self.markdown, id="vh-doc", show_table_of_contents=False, open_links=False)
      with Horizontal(id="vh-buttons"):
        if self.details:
          yield Button(icons.label("copy", "Copy details"), id="vh-copy", tooltip="the version and the machine, as text (for a bug report)", compact=True)
        yield Button(icons.label("docs", "Guides (F1)"), id="vh-guides", compact=True)
        yield Button(icons.label("rules", "Rule catalogue (F2)"), id="vh-rules", compact=True)
        yield Button("Close", id="vh-close", variant="primary", compact=True)

  def on_mount(self):
    self.query_one("#vh-close", Button).focus()

  def on_markdown_link_clicked(self, event):
    event.stop()
    if event.href.startswith("rule:"):
      self.dismiss()
      self.app.action_rule_catalogue(event.href[5:])
    elif event.href.startswith(("http://", "https://")):
      self.app.open_page(event.href)

  @on(Button.Pressed, "#vh-copy")
  def copy_details(self, event):
    event.stop()
    from .dialogs import copy_text
    copy_text(self.app, self.details, "the details of slurp and the machine it runs on")

  @on(Button.Pressed, "#vh-guides")
  def guides(self, event):
    event.stop()
    self.dismiss()
    self.app.action_guides()

  @on(Button.Pressed, "#vh-rules")
  def rules(self, event):
    event.stop()
    self.dismiss()
    self.app.action_rule_catalogue("")

  @on(Button.Pressed, "#vh-close")
  def action_close(self):
    self.dismiss()

NO_HELP_BUTTON = ("ViewHelpScreen", "AboutScreen", "TerminalHelpScreen", "MenuScreen")

class AboutScreen(ViewHelpScreen):
  """The ? slurp of the top right corner: slurp in general, its version, the machine it runs on"""

def about_facts(app):
  """What the About window shows (blocking: git, cloudflared and the session holder are asked; run it in a worker)"""
  import os
  from ... import about
  view = (f"{getattr(app, 'view_kind', 'terminal')}, {app.size.width}×{app.size.height}, TERM={os.environ.get('TERM', '?')}"
          + (f", COLORTERM={os.environ['COLORTERM']}" if os.environ.get("COLORTERM") else ""))
  try:
    cluster = app.cluster if app.clusters else None
  except (AttributeError, IndexError):
    cluster = None
  return about.about_facts(view, cluster, app.is_web)

class HelpCorner(Button):
  """The ? of a dialog's corner. A click on it leaves the keyboard where it is: in the field for a number, a password"""
  FOCUS_ON_CLICK = False

def help_key_in_numbers(screen):
  """The ? key in the fields that take digits only: the help too (no other key goes on from there; in a text ? is typed)"""
  for field in screen.query(Input):
    if field.type != "text":
      field._bindings.bind("question_mark", "app.view_help", show=False, priority=True)

def add_help_button(screen):
  """The ? in the top right corner of a dialog (modal windows; the windows have theirs in the top bar), and its key"""
  if type(screen).__name__ in NO_HELP_BUTTON or not screen.is_attached or screen.query(".help-corner"):
    return
  container = next((c for c in screen.children if c.display), None)
  if container is None:
    return
  try:
    container.mount(HelpCorner("?", classes="help-corner", compact=True, tooltip="about this window: what it shows, what it can do, its keys (?)",
                               action="app.view_help"), before=0) # (an action: the dialog's handler of its buttons does not get to stop the press)
    screen._bindings.bind("question_mark", "app.view_help") # (a dialog has none of the app's keys)
    help_key_in_numbers(screen)
  except Exception:
    pass

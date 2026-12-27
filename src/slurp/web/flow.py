"""The picture of how a transfer's data flows, in a browser: the boxes of its ends and of what passes the data between
them, the arrows with what they say and the bandwidth measured under it, then how a direct route logs in and the
estimate: what the terminal draws in characters (transferview.flow_lines), from the same description
(transferview.flow). A Mermaid flowchart (NiceGUI's ui.mermaid: its library comes with NiceGUI, through the session
holder as the rest of NiceGUI's code: no CDN); the texts in it are HTML that Mermaid cleans (securityLevel strict).

Mermaid draws the whole picture anew for any change of it (blank for a moment): it is for what does not change each
second (the flow, whether it moves, a bandwidth measured once: a check's). A run's changing rate is not passed to it:
it is shown beside it (the progress). A picture wider than its place scrolls in its own box. A phone, which has no
room for boxes beside each other, shows another one: the same flow from top to bottom (the page has both)."""

import re
import unicodedata

from .. import transferview as TV
from .joblist import STYLE_CLASS

CONFIG = {"securityLevel": "strict", "theme": "neutral", "flowchart": {"htmlLabels": True, "curve": "linear", "useMaxWidth": False}}
SCROLLS = "max-width: 100%; overflow-x: auto" # (a narrow window: the picture keeps its size and scrolls in its box)
# (Mermaid's own codes, #<number>; or #<name>;, for what its syntax, its markdown or HTML would take: a quote ends the
# label, %%{…}%% anywhere is a directive that configures the drawing, a backtick starts markdown. Its parser takes
# "style …:…#…;" and "classDef …" in a label for a statement, and $$…$$ is drawn as a formula also when written in
# codes: such a word is broken, invisibly)
CODES = {"#": "#35;", '"': "#quot;", "<": "#lt;", ">": "#gt;", "&": "#amp;", "`": "#96;", "%": "#37;", "'": "#39;",
         "{": "#123;", "}": "#125;", "$": "#36;", ";": "#59;"}


def text(s):
  """A text as Mermaid shows it, whatever is in it (a name, a path); a line break, a tab or another control character
  in it: a blank (the label is one line of the flowchart)"""
  coded = "".join(" " if unicodedata.category(ch) in ("Cc", "Zl", "Zp") else CODES.get(ch, ch) for ch in str(s))
  return re.sub("#36;(?=#36;)", "#36;<wbr>", coded.replace("style", "sty<wbr>le").replace("classDef", "class<wbr>Def"))

def span(s, style=""):
  cls = STYLE_CLASS.get(style, "")
  return f"<span class='{cls}'>{text(s)}</span>" if cls else text(s)

def mermaid_text(flow, moving=None, rate=None, measuring=False, direction="LR"):
  """The flow as a Mermaid flowchart, left to right (direction TB: from top to bottom): each box its mark and name, under them what runs there; each
  arrow what it says, under it the bandwidth measured (rate; measuring: not yet); moving (not None: it runs): the
  arrows move"""
  speed = TV.rate_text(rate) if rate else "measuring …" if measuring else ""
  lines = [f"flowchart {direction}"]
  for i, box in enumerate(flow["boxes"]):
    label = "".join(span(s, style) for s, style in TV.box_label(box))
    label += f"<br/><small class='{STYLE_CLASS['dim']}'>{text(box['caption'])}</small>" if box["caption"] else ""
    lines.append(f'  b{i}(["{label}"])' if box["kind"] == "mover" else f'  b{i}["{label}"]')
  for i, arrow in enumerate(flow["arrows"]):
    label = f"<i>{text(arrow)}</i>" + (f"<br/>{span(speed, 'bold cyan' if rate else 'dim')}" if speed else "")
    lines.append(f'  b{i} e{i}@-- "{label}" --> b{i + 1}')
    if moving is not None:
      lines.append(f"  e{i}@{{ animate: true }}")
  movers = [f"b{i}" for i, box in enumerate(flow["boxes"]) if box["kind"] == "mover"]
  if movers:
    lines += ["  classDef mover stroke:#0097a7", f"  class {','.join(movers)} mover"]
  return "\n".join(lines)


class FlowPicture:
  """The picture, where it is made (the current slot): update() draws another flow, or the same with what changed"""

  def __init__(self, flow=None, **how):
    from nicegui import ui
    self.picture = self.narrow = None # the ui.mermaid, a phone's (made with the first flow: Mermaid draws an error for an empty one)
    self.content = ""   # its flowchart as sent last (sent only when it changed: Mermaid draws it anew)
    with ui.column().classes("gap-1 slurp-flow").style("max-width: 100%") as self.box: # (its dark colours: theme.py)
      self.login = ui.row().classes("gap-0 items-baseline")
      self.estimate = ui.label("").classes("text-weight-bold")
    self.update(flow, **how)

  def update(self, flow, moving=None, rate=None, measuring=False, estimate=None):
    """flow: transferview.flow's description (None: no picture); moving: not None while it runs; rate: a bandwidth
    measured once (bytes/s; measuring: not yet; not a run's rate, which changes each second: see above); estimate: a
    line of words under it"""
    from nicegui import ui
    from .job_actions import show_parts
    self.box.visible = flow is not None
    if flow is None:
      return
    content = mermaid_text(flow, moving, rate, measuring)
    if content != self.content:
      self.content = content
      narrow = mermaid_text(flow, moving, rate, measuring, direction="TB")
      if self.picture is None:
        with self.box:
          self.picture = ui.mermaid(content, config=CONFIG).props('data-testid="flow"').classes("slurp-wide").style(SCROLLS)
          self.narrow = ui.mermaid(narrow, config=CONFIG).props('data-testid="flow-narrow"').classes("slurp-narrow").style(SCROLLS)
        self.narrow.move(target_index=0)
        self.picture.move(target_index=0)
      else:
        self.picture.set_content(content)
        self.narrow.set_content(narrow)
    show_parts(self.login, flow["login"])
    self.login.visible = bool(flow["login"])
    self.estimate.text = f"⏱ {estimate}" if estimate else ""
    self.estimate.visible = bool(estimate)


def flow_picture(flow=None, moving=None, rate=None, measuring=False, estimate=None):
  """The picture of a flow (transferview.flow's description), made in the current slot -> a FlowPicture (its update()
  takes the same arguments)"""
  return FlowPicture(flow, moving=moving, rate=rate, measuring=measuring, estimate=estimate)

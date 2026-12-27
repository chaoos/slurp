"""Options (the settings slurp keeps in config.json) as both frontends show and save them (the TUI:
ui/screens/options.py; the web UI: web/options.py through ui/webcore_options.py): the fields with their sections,
labels, notes and kind, what a dialog shows of the config, what it checks, says and writes. No Textual, no Rich: a text
with a style is parts, [(text, style)] with Rich's style names. web=True: as a page of the web UI says it.

Two kinds of fields (decision R2 of M5): WORK, slurp's work (a browser may change them: the progress settings, the
link relay, the muted rules, the shells' scrollback and lifetime, the start page, what slurp remembers), and LOOK, the
terminal's look (the themes, the icons, the two Copy settings: a browser shows them, they are set in slurp's
terminal).

A dialog's values are what it shows, as plain data (values_of: texts for what is typed, the choice's value for what is
chosen, the muted rules as a list); Save writes only what was changed in that dialog against what it showed (changes,
decision L2.3: two dialogs no longer revert each other), the muted rules as what was added and taken out, the
forgotten entries (save)."""

from .config import WEB_SHELL_MINUTES, config_path, load_config, modify_config
from .links.phones import phone_id
from .phoneview import FROM
from .state import PROGRESS_SETTINGS

ICON_CHOICES = [("icons (slurp's icon font or a Nerd Font)", ""), ("Unicode symbols (uneven in most fonts)", "symbols"),
                ("none", "none")]

# (the progress settings: key, label, unit)
PROGRESS_FIELDS = [("progress_tail_kib", "End of a file read", "KiB"), ("progress_tail_lines", "Of it, the last", "lines"),
                   ("progress_pace_points", "Current pace over", "progress values")]

COPY_CHOICES = [("ask how to get it, when slurp's machine has no clipboard tool", ""),
                ("send it to the terminal only (OSC 52), never ask", "terminal")]

START_CHOICES = [("its overview", ""), ("its job list", "jobs")]
# the web UI's own look (decision of 2026-12-03: a setting of its own, as the terminal's theme; every browser's pages
# follow it at once): "" follows the system of each browser
WEB_THEME_CHOICES = [("automatic (as the browser's system)", ""), ("light", "light"), ("dark", "dark")]
SCROLLBACK = 10000 # (shells.SCROLLBACK: the default of "terminal_scrollback")
RELAY = "ssh-j.com" # (the relay shown while none is set)

LOOK = ("theme", "theme_web", "icons", "copy", "copy_web")
WORK = ("web_theme", "start_page", "terminal_scrollback", "web_shell_minutes", "progress_tail_kib", "progress_tail_lines",
        "progress_pace_points", "link_relay", "checks_muted")
LOOK_NOTE = "the terminal's: set in slurp's terminal"

TITLE = "Options"
SECTIONS = ("Appearance", "Shells", "Progress of jobs", "Copying", "Links", "Checks: rules not to report (muted)",
            "What slurp remembers")
LABELS = {"theme": "Theme in a terminal", "theme_web": "Theme in a browser", "icons": "Icons", "web_theme": "Light or dark in the web UI", "start_page": "At the start a tab shows",
          "terminal_scrollback": "Scrollback (lines)", "web_shell_minutes": "Browser shells: kept after their page goes (minutes)",
          **{key: label for key, label, _unit in PROGRESS_FIELDS}, "copy": "Copy in a terminal", "copy_web": "Copy in a browser",
          "link_relay": "Relay", "checks_muted": "Muted rules"}
# (what a page of the web UI calls them: "a browser" there is the browser it is in, not the terminal page's)
WEB_LABELS = {"theme_web": "Theme of the terminal page in a browser", "copy_web": "Copy in the terminal page in a browser"}
SECTION_OF = {"theme": 0, "theme_web": 0, "icons": 0, "web_theme": 0, "start_page": 0, "terminal_scrollback": 1, "web_shell_minutes": 1,
              "progress_tail_kib": 2, "progress_tail_lines": 2, "progress_pace_points": 2, "copy": 3, "copy_web": 3,
              "link_relay": 4, "checks_muted": 5}

THEME_NOTE = "The theme follows the view that is active (now: {active})."
ICONS_NOTE = ("In front of tabs, buttons, menu items, states and files; from the next start. A browser has the icons; a "
              "terminal shows boxes without slurp's icon font (slurp --install-font, on the machine of the terminal you look "
              "through) or a Nerd Font.")
SCROLLBACK_NOTE = "Lines a shell keeps above its screen (0: none), for shells opened from now on."
WEB_SHELL_NOTE = ("A shell of the web UI keeps running after its page lost the connection (a reload, a closed browser tab, a locked "
                  "phone, the network gone): the same browser tab gets it back meanwhile, with what it wrote; then it ends (0: after "
                  "15 seconds). It also ends with its tab, its web link and slurp.")
PROGRESS_NOTE = ("How the progress of a job (n/N or M%) is read from its file: only the file's end (KiB), of it the last "
                 "lines, and the current pace over the last progress values. More finds progress further back and smooths "
                 "the pace, but slows slurp down: every running job's file is read that far at each reload of the job list "
                 "and every 10 s in the job window, over SSH most of all.")
COPY_NOTE = ("Copy sends the text to the active view (OSC 52); whether it arrives depends on that terminal or browser. "
             "\"It arrived, don't ask again\" in the copy window sets this for the kind of view that is active.")
RELAY_NOTE = ("direct, tailscale (your tailnet), ssh-j.com, serveo.net, pinggy, sshreach://user@server:port, or your own SSH "
              "server (user@host). A link's setup panel lists them with what each one means (and keeps the host and port of "
              "direct for each machine slurp runs on). Web links keep their own relay, which can also be cloudflare (a "
              "public https address, no ssh), and through tailscale an address in your tailnet (tailscale://service/<name>, "
              "tailscale://name, tailscale://address: one way).")
WEB_THEME_NOTE = "Every browser's pages of the web UI, at once; slurp's terminal keeps its theme."
TABS_NOTE = ("The open tabs are saved by themselves (+ and ✕ change them), with their subtabs: there at once, they open "
             "when a tab is connected (shells are not kept).")
# (a page of the web UI: what the terminal's notes say of "a browser" is the terminal page's; the icons are the
# terminal's; the web UI's own subtabs are not kept)
WEB_NOTES = {
  "theme": "The terminal's theme, and the one of the terminal page when a browser shows it (/terminal): the web UI keeps its own look.",
  "icons": ("In front of tabs, buttons, menu items, states and files in slurp's terminal; from the next start (the web UI "
            "shows its own icons)."),
  "copy": ("For slurp's terminal and the terminal page in a browser: Copy sends the text to the active view (OSC 52). The web "
           "UI copies with the browser's clipboard."),
  "tabs": ("The open tabs are saved by themselves (+ and ✕ change them), with the subtabs of slurp's terminal: there at "
           "once, they open when a tab is connected (shells are not kept)."),
}

FORGET = "Forget"
FORGET_ALL = "Forget all"
FORGOTTEN = "forgotten (on Save)"
REMEMBERED = (("progress_files", "progress files chosen for jobs"), ("array_progress_patterns", "progress patterns of arrays"))
SAVED = "options saved"
CHANGED = "The options were changed meanwhile (elsewhere): {said}. What you did not change here shows the new values; Save writes only what you changed."
ICONS_LATER = " · the icons change at the next start"


def stored_text():
  return f"Stored in {config_path()}"

def label(key, web=False):
  return (WEB_LABELS.get(key) if web else None) or LABELS[key]

def note(key, web=False):
  """The note under a field (the progress' under its three, the copy's under its two; None: none)"""
  if web and key in WEB_NOTES:
    return WEB_NOTES[key]
  return {"icons": ICONS_NOTE, "web_theme": WEB_THEME_NOTE, "terminal_scrollback": SCROLLBACK_NOTE, "web_shell_minutes": WEB_SHELL_NOTE, "copy": COPY_NOTE,
          "link_relay": RELAY_NOTE, "tabs": TABS_NOTE}.get(key)

def theme_note(active):
  """active: "web" or "terminal", the kind of view that is active"""
  return THEME_NOTE.format(active="a browser" if active == "web" else "a terminal")

def web_shell_tip():
  usual, fewest, most = WEB_SHELL_MINUTES
  return f"{fewest} to {most} minutes; default {usual}"

def progress_tip(key):
  default, low, high, _slow = PROGRESS_SETTINGS[key]
  unit = next(u for k, _label, u in PROGRESS_FIELDS if k == key)
  return f"{low} to {high} {unit}; default {default}"


# ---- what a dialog shows
def values_of(config, themes=(), theme=""):
  """What a dialog shows of the config (themes: the terminal's themes, theme: the one it has now) -> {key: value}: a
  text for what is typed, the choice's value for what is chosen, the muted rules sorted"""
  c = config
  usual = WEB_SHELL_MINUTES[0]
  scrollback, kept = c.get("terminal_scrollback"), c.get("web_shell_minutes")
  values = {"theme": c.get("theme") if c.get("theme") in themes else theme,
            "theme_web": c.get("theme_web") if c.get("theme_web") in themes else "",
            "icons": c.get("icons") if c.get("icons") in ("symbols", "none") else "",
            "web_theme": c.get("web_theme") if c.get("web_theme") in ("light", "dark") else "",
            "start_page": "jobs" if c.get("start_page") == "jobs" else "",
            "terminal_scrollback": str(scrollback if isinstance(scrollback, int) else SCROLLBACK),
            "web_shell_minutes": str(kept if isinstance(kept, int) else usual),
            "copy": c.get("copy") or "", "copy_web": c.get("copy_web") or "",
            "link_relay": c.get("link_relay") or RELAY,
            "checks_muted": sorted(set(c.get("checks_muted") or []))}
  for key, *_ in PROGRESS_FIELDS:
    default = PROGRESS_SETTINGS[key][0]
    value = c.get(key, default)
    values[key] = str(value if isinstance(value, int) else default)
  return values

def look_text(key, value, web=False):
  """A LOOK field as a page shows it (not editable there): its choice's label"""
  if key in ("icons",):
    return next((text for text, v in ICON_CHOICES if v == value), value)
  if key in ("copy", "copy_web"):
    return next((text for text, v in COPY_CHOICES if v == value), value)
  if key == "theme_web" and not value:
    return "as in the terminal"
  return value

def remembered(config, web=False):
  """What slurp remembers, to forget: [{"id": what Save forgets ("drive:<destination>", "progress_files",
  "array_progress_patterns"), "label", "text", "button": its label, None: nothing to forget}], and the tabs of the next
  start: ("Tabs at the next start", their names or "none saved")"""
  out = []
  for dest, entry in sorted((config.get("drive_mounts") or {}).items()):
    entry = entry if isinstance(entry, dict) else {}
    out.append({"id": f"drive:{dest}", "label": f"Drive of {dest}", "icon": "drive",
                "text": f"{entry.get('path', '?')}{'  (read only)' if entry.get('read_only') else ''}", "button": FORGET})
  for key, what in REMEMBERED:
    n = len(config.get(key) or {})
    out.append({"id": key, "label": what.capitalize(), "icon": "", "text": f"{n} remembered", "button": FORGET_ALL if n else None})
  tabs = config.get("tabs") or []
  names = [t.get("destination") or "Local" if isinstance(t, dict) else str(t) for t in tabs] if isinstance(tabs, list) else []
  return out, ("Tabs at the next start", ", ".join(names) or "none saved")


# ---- what is typed, checked
def progress_values(values):
  """{key: the number typed} of the progress settings (None: not a number)"""
  out = {}
  for key, *_ in PROGRESS_FIELDS:
    try:
      out[key] = int(values.get(key, ""))
    except (TypeError, ValueError):
      out[key] = None
  return out

def progress_warning(values):
  """Said at once: values out of range, or so high that slurp gets slow -> parts (one line each)"""
  said = []
  numbers = progress_values(values)
  for key, label, unit in PROGRESS_FIELDS:
    value = numbers[key]
    default, low, high, slow = PROGRESS_SETTINGS[key]
    if value is None or not low <= value <= high:
      said.append((f"{label}: {low} to {high} {unit}", "bold red"))
    elif value > slow and key != "progress_pace_points":
      said.append((f"{label}: {value} {unit} is a lot: the job list and the job window get slower (above {slow} "
                   "noticeably, with many running jobs and over SSH)", "bold yellow"))
    elif value > slow:
      said.append((f"{label}: over {value} values the current pace follows changes slowly", "yellow"))
  out = []
  for i, part in enumerate(said):
    if i:
      out.append(("\n", ""))
    out.append(part)
  return out

def parse(values):
  """A dialog's values as Save writes them -> ({config key: value} (a default: None; a field that is no number of its
  range is left out), errors: what is wrong, in the terminal's order)"""
  out, errors = {}, []
  try:
    out["terminal_scrollback"] = max(int(values.get("terminal_scrollback") or 0), 0)
  except (TypeError, ValueError):
    errors.append("the scrollback is a number of lines")
  usual, fewest, most = WEB_SHELL_MINUTES
  try:
    kept = int(values.get("web_shell_minutes"))
  except (TypeError, ValueError):
    kept = None
  if kept is None or not fewest <= kept <= most:
    errors.append(f"Browser shells: {fewest} to {most} minutes")
  else:
    out["web_shell_minutes"] = None if kept == usual else kept
  numbers = progress_values(values)
  for key, label, unit in PROGRESS_FIELDS:
    default, low, high, _slow = PROGRESS_SETTINGS[key]
    if numbers[key] is None or not low <= numbers[key] <= high:
      errors.append(f"{label}: {low} to {high} {unit}")
    else:
      out[key] = None if numbers[key] == default else numbers[key]
  out.update({"theme": values.get("theme"), "theme_web": values.get("theme_web") or None,
              "copy": values.get("copy") or None, "copy_web": values.get("copy_web") or None,
              "link_relay": (values.get("link_relay") or "").strip() or None,
              "checks_muted": sorted(set(values.get("checks_muted") or [])),
              "start_page": values.get("start_page") or None, "icons": values.get("icons") or None})
  if "web_theme" in values: # (only a dialog that has the field: the terminal's does not, its Save leaves it)
    out["web_theme"] = values.get("web_theme") if values.get("web_theme") in ("light", "dark") else None
  return out, errors

def validate(values, shown=None):
  """Save's check of a dialog's values -> (changes: {config key: value to write} (a default: None), errors: what keeps
  it from being saved (the terminal says the first), warnings: parts (progress_warning's, not those of errors)).
  shown: what the dialog showed when it opened (values_of): only what differs from it is in changes (decision L2.3);
  None: every field. A muted rule shown that no dialog lists (not a rule of this slurp: one a newer slurp has, a hand
  edit) stays as shown"""
  if shown is not None:
    from .checks import engine
    unknown = set(shown.get("checks_muted") or []) - set(engine.RULES)
    values = {**values, "checks_muted": sorted(set(values.get("checks_muted") or []) | unknown)}
  changes, errors = parse(values)
  warnings = [p for p in progress_warning(values) if p[1] != "bold red"]
  if errors:
    return {}, errors, warnings
  if shown is not None:
    before, _ = parse(shown)
    changes = {k: v for k, v in changes.items() if k not in before or before[k] != v}
  return changes, [], warnings

def look_changed(changes):
  """The LOOK fields among changes (a browser does not set them)"""
  return [key for key in changes if key in LOOK]


# ---- saved
def save(changes, forget=(), shown=None):
  """(it writes the config: in a worker, or where the terminal's dialog saved it) changes (validate's), and what was
  forgotten (remembered's ids), into config.json as it is now (another view may have changed it): the muted rules as
  what this dialog added and took out (shown: what it showed: its "checks_muted"), a forgotten drive taken out of the
  drives there are now -> the keys written"""
  changes, forget = dict(changes), set(forget)
  def change(data):
    if "checks_muted" in changes:
      muted = set(changes.pop("checks_muted"))
      if shown is None:
        data["checks_muted"] = sorted(muted)
      else:
        before = set(shown.get("checks_muted") or [])
        data["checks_muted"] = sorted((set(data.get("checks_muted") or []) | (muted - before)) - (before - muted))
    data.update(changes)
    drives = [item[6:] for item in forget if item.startswith("drive:")]
    if drives:
      mounts = dict(data.get("drive_mounts") or {})
      for dest in drives:
        mounts.pop(dest, None)
      data["drive_mounts"] = mounts
    for item in forget:
      if not item.startswith("drive:") and item in dict(REMEMBERED):
        data[item] = {}
  keys = sorted({*changes, *(["drive_mounts"] if any(i.startswith("drive:") for i in forget) else []), *(i for i in forget if i in dict(REMEMBERED))})
  modify_config(change)
  return keys

def followed(shown, now, new):
  """An open dialog follows another view's Save (shown: what it showed, now: what it has, new: values_of the config
  now) -> what it shows then: the fields not changed in it take the new values, those changed keep theirs; the muted
  rules: the new ones with what was checked and unchecked in it"""
  out = {key: new[key] if now[key] == shown[key] else now[key] for key in now if key != "checks_muted"}
  before, mine = set(shown["checks_muted"]), set(now["checks_muted"])
  out["checks_muted"] = sorted((set(new["checks_muted"]) | (mine - before)) - (before - mine))
  return out

def mute(rule_id, muted=True):
  """(it writes the config) A rule muted (never reported again) or reported again"""
  def change(data):
    rules = set(data.get("checks_muted") or [])
    data["checks_muted"] = sorted(rules | {rule_id} if muted else rules - {rule_id})
  modify_config(change)

def saved_text(keys, by=None, web=False):
  """What every view is told of a Save (by: None slurp's terminal, else from a browser: the web link its page came
  through, "": not known): the fields saved"""
  names = [(label(k, web) if k in LABELS else None) or ("What slurp remembers" if k in ("drive_mounts", *dict(REMEMBERED)) else k) for k in keys]
  names = list(dict.fromkeys(names))
  return f"options saved {where_text(by)}: " + (", ".join(names) if names else "nothing changed")

def where_text(by=None):
  """Who did it: in slurp's terminal (by None), or from a browser (by the web link its page came through; "": not
  known)"""
  if phone_id(by) is not None:
    return FROM
  return "in slurp's terminal" if by is None else "from a browser" + (f" (through web link {by})" if by else "")

def muted_text(rule_id, muted=True, by=None):
  """What every view is told of a rule muted (Mute … everywhere) or reported again"""
  return f"rule {rule_id} " + ("muted" if muted else "reported again") + f" {where_text(by)}"

def current():
  """(it reads the config) The config as it is now"""
  return load_config()

"""The SSH form (a new tab, a tab's SSH settings), the chooser of a site's cluster and the check of a connection, as
both frontends show them: the fields with their texts, what a site's cluster fills in and needs, the marks of the
fields to fill in, what is wrong with a field, what the form's values make (the settings, what add_cluster takes), what
applies to a destination (~/.ssh/config, ssh -G), Browse…'s listing of a directory of the machine slurp runs on (names
only: no file is read), the check's command and texts, and how a tab takes new settings (apply), with what every view
is told of an added, changed or closed tab. No Textual, no Rich: a text with a style is parts, [(text, style)] with
Rich's style names. The terminal's screens (ui/screens/dialogs.py: AddClusterScreen, SiteClusterScreen, SshCheckScreen)
and the web UI's pages (web/sshform.py) draw the same.

The form's values are plain: {"name", "destination", "host", "user", "port", "jump", "identities" (as typed: paths
separated by commas), "options" (as typed: one per line), "pre_login", "pre_login_fallback": bool}.
web=True: for a page of the web UI, where the terminal's text names a key or its login pane (WEB_WORDS)."""

import json
import os
import shutil
import sys

from .cluster import sshsetup
from .links.phones import phone_id
from .phoneview import FROM

# ---- the form
NEW_TITLE = "A new SSH connection"
NOTE = "A cluster (or the machine slurp runs on) as a tab: its jobs, files, shells; and an endpoint of transfers."
NAME = ("Name", "the tab's name, shown everywhere (default: the destination)")
DESTINATION = ("SSH destination", "a Host of your ~/.ssh/config (best), or user@host; empty: slurp's machine")
FULL_TITLE = "Full SSH settings (instead of a ~/.ssh/config entry)"
# the full settings' one-line fields: (label, key, placeholder)
FIELDS = (("Host", "host", "host name or address, e.g. daint.alps.cscs.ch"),
          ("User", "user", "your user there (default: as on slurp's machine, or ~/.ssh/config)"),
          ("Port", "port", "22"),
          ("Jump hosts", "jump", "ProxyJump: user@gateway[:port], more separated by commas"),
          ("Identity files", "identities", "private keys, e.g. ~/.ssh/cscs-key (more: commas)"))
OPTIONS_LABEL = ("More ssh options, one per line: Key=Value (e.g. ForwardAgent=yes, ServerAliveInterval=30, "
                 "UserKnownHostsFile=…, PreferredAuthentications=…, ProxyCommand=…)")
PRE_LOGIN = ("Run before login", "(optional) a command on slurp's machine before every login, e.g. one that signs your key (cscs-keygen, step ssh login …)")
PRE_LOGIN_TIP = ("it runs in the login pane: answer it there (a password, a code); then the login follows. "
                 "What it exports (eval $(ssh-agent): SSH_AUTH_SOCK, …) is there for the login")
FALLBACK_LABEL = ("only when the login fails without it (first a login without it: a key or certificate that is still "
                  "valid is not made anew)")
SITE_LABEL = "From a site"
NO_SITE = "(none: fill in yourself)"
SITE_CLEAR_TIP = "no site: the form as you fill it in"
BROWSE_TIP = "choose a private key on the machine slurp runs on (its content is not read or shown)"
BROWSE_TITLE = "An identity file (a private key) on the machine slurp runs on"
TEST_TIP = "try the connection in a terminal, as the login goes (answer what it asks), and say what is wrong"
SAVE_TIP = "the tab takes these settings (the next login uses them)"
ADD_TIP = "add the tab (checked or not); it logs in"
NOTHING_TO_CHECK = "the machine slurp runs on: nothing to check (no SSH)"
CHANGED_MEANWHILE = "the SSH settings of {name} were changed meanwhile (elsewhere): close the form and open it again"
# what a page of the web UI says in place of the terminal's words (its keys, its login pane)
WEB_WORDS = (("in the login pane", "in the login's terminal"),
             ("; ↑ ↓ choose, Enter takes it", ""),
             (" (it has the keys) · Ctrl-] closes", " · Close ends it"),
             (", Esc or Close closes", ", Close closes"),
             (" (Ctrl-] while it runs)", ""),
             ("(Reconnect, R)", "(Reconnect)"))

def web_words(text, web=True):
  """A text of the terminal's as a page of the web UI says it (web False: as it is)"""
  if web:
    for old, new in WEB_WORDS:
      text = text.replace(old, new)
  return text

def one(text, style=""):
  return [(text, style)]

def plain(parts):
  return "".join(part[0] for part in parts)

def title(name=None):
  """The form's title: of a tab (its SSH settings), or of a new one"""
  return f"The SSH connection {name}" if name else NEW_TITLE

def site_choose_tip(count):
  return f"a cluster slurp knows how to log in to ({count}, searchable): fills in the fields below (see and change them before Add)"

def hosts_hint(hosts):
  """The line below the destination: the best way, and the user's own Hosts of ~/.ssh/config"""
  return ("The best way: an entry of ~/.ssh/config with the user, jump hosts and keys of the cluster; ssh, "
          "scp and your other tools use it too." + (f" Yours: {', '.join(hosts[:12])}" + (" …" if len(hosts) > 12 else "")
                                                    if hosts else " You have none yet."))

def config_hosts():
  """The Host names of ~/.ssh/config, suggested as the destination ([]: none, or it cannot be read)"""
  try:
    return sshsetup.config_hosts()
  except Exception:
    return []

def short(path):
  """A path with ~ for the home of the machine slurp runs on"""
  home = os.path.expanduser("~")
  return "~" + path[len(home):] if path == home or path.startswith(home + "/") else path

def empty_values():
  return {"name": "", "destination": "", "host": "", "user": "", "port": "", "jump": "", "identities": "", "options": "",
          "pre_login": "", "pre_login_fallback": False}

def values_of(cluster):
  """The form's values of a tab (its SSH settings to see and change) -> (values, whether it has full settings: they
  are shown open). Its own name is shown; the default one stays empty (it follows the destination)"""
  settings = cluster.ssh or {}
  values = empty_values()
  default = sshsetup.label(settings) if settings else cluster.destination
  if cluster.name != default:
    values["name"] = cluster.name
  values["pre_login"], values["pre_login_fallback"] = cluster.pre_login or "", bool(cluster.pre_login_fallback)
  if settings:
    for key in ("host", "user", "port", "jump"):
      values[key] = str(settings.get(key) or "")
    if settings.get("name"):
      values["name"] = settings["name"]
    values["identities"] = ", ".join(settings.get("identities") or [])
    values["options"] = "\n".join(settings.get("options") or [])
  else:
    values["destination"] = cluster.destination or ""
  return values, bool(settings)

def settings(values):
  """The full settings filled in ({} if no host)"""
  text = lambda key: str(values.get(key) or "").strip()
  raw = {key: text(key) for key in ("host", "user", "port", "jump", "name")}
  raw["identities"] = [v for v in text("identities").split(",") if v.strip()]
  raw["options"] = [line for line in str(values.get("options") or "").splitlines() if line.strip()]
  return sshsetup.clean(raw) or {}

def result(values):
  """What the form's values make, as add_cluster and apply take it: the destination (str), or {"ssh": settings} or
  {"destination", "name"}, each with "pre_login" and "pre_login_fallback" if there is a command"""
  full = settings(values)
  text = lambda key: str(values.get(key) or "").strip()
  pre_login, destination, name = text("pre_login"), text("destination"), text("name")
  before = {"pre_login": pre_login, **({"pre_login_fallback": True} if values.get("pre_login_fallback") else {})} if pre_login else {}
  if full:
    return {"ssh": full, **before}
  return {"destination": destination, **before, **({"name": name} if name else {})} if pre_login or name else destination

def name_taken(name):
  return f"a tab is called {name} already"

def setting_errors(values):
  """What is wrong with the settings of the form before ssh is asked: [text] (the full settings' own: a port that is
  none, an option that is none, a space in a name, a host that starts with -; else the destination's: one that starts
  with -)"""
  full = settings(values)
  return sshsetup.option_errors(full) if full else sshsetup.destination_errors(values.get("destination"))

def errors(values, names=()):
  """What keeps the form from being taken: [text] (setting_errors; a name another tab has: names, those of the other
  tabs)"""
  out = setting_errors(values)
  name = str(values.get("name") or "").strip()
  if name and name in names:
    out.append(name_taken(name))
  return out

# ---- a site's cluster (sites.site_clusters()): what it fills in, what it needs
REQUIRED_LABELS = {"user": "the user", "host": "the host", "port": "the port", "jump": "the jump host",
                   "identities": "the identity files", "pre_login": "the command before the login"}

def site_clusters():
  """The clusters of the site packs ([]: a pack that cannot be read must not keep the form from opening)"""
  from . import sites
  try:
    return sites.site_clusters()
  except Exception:
    return []

def requirable():
  from .sites import REQUIRABLE
  return REQUIRABLE

def site_name_parts(entry):
  """The form's line From a site: the cluster chosen, or none"""
  return [(entry["title"], "bold"), (f" · {entry['site']}", "")] if entry else [(NO_SITE, "dim")]

def site_login_parts(entry, web=False, which=None):
  """What a site's cluster's login is, what it needs on the machine slurp runs on (found or not), what to do once;
  where it comes from"""
  out = [(f"{entry['site']}", "bold"),
         (f" (site pack {entry['version'] or 'without version'}, {'built in' if entry['builtin'] else 'yours'}): ", "dim")]
  how = [f"through the jump host {entry['jump'].replace('{user}@', '')}" if entry.get("jump") else "directly",
         f"with {', '.join(entry.get('identities', []))}" if entry.get("identities") else ""]
  out.append(("logs in " + " ".join(h for h in how if h), ""))
  if entry.get("pre_login"):
    out.append((web_words(f"; first {entry['pre_login']} on the machine slurp runs on, in the login pane", web)
                + (" (when a login without it fails)" if entry.get("pre_login_fallback") else " (before every login)"), ""))
  out.append((". Fill in " + (entry.get("user_label") or "your user there") + " (User).\n", ""))
  if entry.get("scheduler", "slurm") != "slurm":
    from . import sites
    out.append((f"Its batch system is {sites.SCHEDULERS.get(entry['scheduler'], entry['scheduler'])}, not Slurm: slurp logs in and has "
                "its files, shells and transfers, but no job list and no checks of job scripts there.\n", "yellow"))
  for need in entry.get("needs", []):
    found = (which or shutil.which)(need["command"])
    out.append((f"✔ {need['command']}: {found}\n" if found else f"✖ {need['command']} is not installed on the machine slurp runs on: ",
                "green" if found else "red"))
    if not found:
      out.append((need.get("install", "") + "\n", ""))
  if entry.get("setup"):
    out.append((entry["setup"].strip() + "\n", ""))
  if not entry["builtin"]:
    out.append(("From your own pack: check what it fills in (its command is run on the machine slurp runs on).\n", "yellow"))
  return [(web_words(text, web), style) for text, style in out] # (a pack's own text names the login pane too)

def site_login_way(entry):
  """How a site's cluster logs in, in a few words (a column of the search window)"""
  parts = [f"via {entry['jump'].replace('{user}@', '')}" if entry.get("jump") else "direct"]
  if entry.get("pre_login"):
    parts.append(entry["pre_login"].split()[0])
  elif entry.get("identities"):
    parts.append("key")
  if entry.get("scheduler", "slurm") != "slurm": # (no job list there: said in the list already)
    from . import sites
    parts.append(f"no Slurm: {sites.SCHEDULERS.get(entry['scheduler'], entry['scheduler'])}")
  return ", ".join(parts)

def site_cluster_words(entry):
  """What a search of the sites' clusters looks in: the cluster, its site, its host and jump host, the pack (its file)"""
  words = [entry.get("title", ""), entry.get("name", ""), entry.get("site", ""), entry.get("host", ""), entry.get("id", ""),
           entry.get("jump", "").replace("{user}@", ""), entry.get("scheduler", "slurm")]
  return " ".join(words).lower()

SITE_TITLE = "Choose a cluster to log in to"
SITE_SEARCH = "search: a cluster, a site, a host (e.g. daint, jülich, lumi, cineca); ↑ ↓ choose, Enter takes it"
SITE_COLUMNS = (("cluster", "Cluster"), ("site", "Site"), ("host", "Host"), ("login", "Login"), ("pack", "Pack"))
NO_MATCH = "no cluster matches"

def site_terms(search):
  """The words of a search, folded (jülich, juelich, julich)"""
  return [t.replace("ü", "u").replace("ue", "u") for t in str(search or "").lower().split()]

def site_matches(clusters, search=""):
  """The clusters a search finds (each word must match the cluster, its site, host or pack), by site and name"""
  terms = site_terms(search)
  def matches(entry):
    words = site_cluster_words(entry).replace("ü", "u").replace("ue", "u")
    return all(t in words for t in terms)
  return sorted((c for c in clusters if matches(c)), key=lambda c: (c["site"].lower(), c["title"].lower()))

def site_row(entry):
  """A cluster's row of the chooser: (cluster, site, host, login, pack)"""
  return (entry["title"], entry["site"], entry.get("host", ""), site_login_way(entry),
          f"{entry['version'] or '-'}" + ("" if entry["builtin"] else " (yours)"))

def site_count(shown, total, search=""):
  """The line under the list: how many match, and where they come from"""
  terms = site_terms(search)
  return (f"{shown} of {total} clusters" + (f" match {' '.join(terms)}" if terms else "")
          + " · from the site packs (built in, and yours in ~/.config/slurp/rules)")

def site_fill(entry, user=""):
  """What a chosen site's cluster fills in (the form's values it sets; the user stays as filled in)"""
  from . import sites
  fill = sites.login_settings(entry, user)
  return {"name": fill["name"], "destination": "", "host": fill["host"], "port": fill["port"], "jump": fill["jump"],
          "identities": ", ".join(fill["identities"]), "options": "\n".join(fill["options"]), "pre_login": fill["pre_login"],
          "pre_login_fallback": fill["pre_login_fallback"]}

def user_placeholder(entry):
  return (entry or {}).get("user_label") or "your user there"

def site_follows_user(entry, values, before, user):
  """A site's jump host or command before the login that wants the user too follows the user filled in, unless it was
  changed by hand -> {"jump" | "pre_login": its new value}. before: the user it followed last"""
  from . import sites
  out = {}
  if entry is None:
    return out
  for key, wants in (("jump", "{user}@"), ("pre_login", "{user}")):
    if wants not in (entry.get(key) or ""):
      continue
    if values.get(key, "") in (sites.login_settings(entry, u)[key] for u in ("", before)):
      out[key] = sites.login_settings(entry, user)[key]
  return out

def field_problem(key, value):
  """What is wrong with a filled-in field, "" if nothing: the identity files must be on the machine slurp runs on,
  files (not directories), and private keys (not the .pub half). Only whether they are there: none is read"""
  if key != "identities":
    return ""
  problems = []
  for path in (p.strip() for p in str(value or "").strip().split(",")):
    full = os.path.expanduser(path)
    if not path:
      continue
    if not os.path.exists(full):
      problems.append(f"{path} does not exist on the machine slurp runs on")
    elif os.path.isdir(full):
      problems.append(f"{path} is a directory, not a key")
    elif path.endswith(".pub"):
      problems.append(f"{path} is the public half: choose the private key ({path[:-4]})")
  return "; ".join(problems)

def marks(values, site=None, red=(), pressed=False):
  """The fields to fill in -> ({key: (marked, red, hint)} of the fields a pack can leave to the user, [the keys
  marked]). marked (yellow): a field the chosen site's cluster needs, while empty, and a field that is wrong (an
  identity file that is not there); red: a wrong one at once, an empty one after Add or Test was pressed with it
  (pressed) or while it was red before (red: those keys); hint: what to fill in or what is wrong, below a red one"""
  required, out, missing = list((site or {}).get("required", [])), {}, []
  for key in requirable():
    value = str(values.get(key) or "").strip()
    empty = key in required and not value
    problem = field_problem(key, value)
    marked = empty or bool(problem)
    is_red = bool(problem) or empty and (pressed or key in red)
    hint = ""
    if marked:
      missing.append(key)
    if problem:
      hint = f"↑ {problem}"
    elif empty and is_red:
      where = (site or {}).get("site", "the site")
      if key == "identities": # (a site that takes keys only: which one, and where to find it)
        hint = (f"↑ fill in the private key whose public half you registered at {where} (Browse… finds it): "
                "it logs in with a key only")
      else:
        what = (site or {}).get("user_label") if key == "user" else ""
        hint = f"↑ fill in {what or REQUIRED_LABELS[key]}: {where} needs it"
    out[key] = (marked, is_red, hint)
  return out, missing

def anyway_label(label, on):
  """Add, Save and Test once they were pressed with marked fields: "… anyway" (the marks are only advice: the command
  before the login may make the key, the user may come from ~/.ssh/config, …)"""
  return f"{label} anyway" if on else label

def missing_text(action, missing, values):
  """What is said when Add or Test is pressed with marked fields (the next press goes on)"""
  said = [field_problem(k, values.get(k)) or f"fill in {REQUIRED_LABELS[k]}" for k in missing]
  return f"{action}: " + "; ".join(said) + f" (marked red). {action} anyway: press it again"

# ---- Browse…: an identity file on the machine slurp runs on (names only: nothing of a file is read)
def browse_start(field):
  """Where Browse… starts for the identity files as typed -> (the paths typed, the last one (expanded, "" if none),
  the directory to start in: the last one's, else ~/.ssh, else the home)"""
  paths = [p.strip() for p in str(field or "").split(",") if p.strip()]
  current = os.path.expanduser(paths[-1]) if paths else ""
  ssh_dir = os.path.expanduser("~/.ssh")
  start = (os.path.dirname(current) if current and os.path.isdir(os.path.dirname(current)) else
           ssh_dir if os.path.isdir(ssh_dir) else os.path.expanduser("~"))
  return paths, current, start

def browse_chosen(field, path):
  """The identity files once path was chosen: it replaces the field's last file if that is not there, else it is
  added (more keys: commas)"""
  paths, current, _ = browse_start(field)
  chosen = short(path)
  if not paths:
    return chosen
  return ", ".join(paths[:-1] + [chosen]) if not os.path.exists(current) else ", ".join(paths + [chosen])

BROWSE_LIMIT = 2000 # entries of a directory listed for a browser

def browse_target(text):
  """(it stats) A path typed in Browse…'s field (the terminal's picker: ~ and a relative path are in the home of the
  machine slurp runs on) -> (the directory to list, the file in it to mark: "" if a directory was typed)"""
  home = os.path.expanduser("~")
  text = str(text or "").strip() or home
  path = home + text[1:] if text == "~" or text.startswith("~/") else text if text.startswith("/") else os.path.join(home, text)
  path = os.path.normpath(path)
  if not os.path.isdir(path) and os.path.isfile(path):
    return os.path.dirname(path) or "/", os.path.basename(path)
  return path, ""

def browse_listing(path):
  """A directory of the machine slurp runs on as Browse… lists it for a browser: {"path", "shown" (with ~), "parent"
  (None: the root), "entries": [(name, whether a directory)] (directories first, by name; at most BROWSE_LIMIT),
  "more": whether there are more}, or {"error": why not}. Names only: no file is opened"""
  path = os.path.abspath(os.path.expanduser(str(path or "~")))
  try:
    entries = []
    with os.scandir(path) as it:
      for entry in it:
        try:
          entries.append((entry.name, entry.is_dir()))
        except OSError:
          entries.append((entry.name, False))
  except OSError as e:
    return {"error": f"{short(path)}: {e.strerror or e}"}
  entries.sort(key=lambda e: (not e[1], e[0].lower()))
  parent = os.path.dirname(path)
  return {"path": path, "shown": short(path), "parent": parent if parent != path else None, "entries": entries[:BROWSE_LIMIT],
          "more": len(entries) > BROWSE_LIMIT}

# ---- what applies to a destination: the blocks of ~/.ssh/config, and what ssh makes of it all (ssh -G)
def config_look(destination, full):
  """(it waits: ssh -G, files) What applies to the destination with the full settings -> {"target" ("": none),
  "blocks": [(file, line, text)] of ~/.ssh/config, "conf": ssh -G's {key: [values]} or None, "err": why ssh does not
  take it, "keys": its identity files that are there}"""
  target = sshsetup.target(destination, full)
  if not target:
    return {"target": "", "blocks": [], "conf": None, "err": "", "keys": []}
  blocks = sshsetup.config_blocks(target)
  conf, err = sshsetup.effective_config(destination, full)
  keys = [short(p) for p in (conf or {}).get("identityfile", []) if os.path.exists(os.path.expanduser(p))]
  return {"target": target, "blocks": [tuple(b) for b in blocks], "conf": conf, "err": err, "keys": keys}

def config_parts(look):
  """What applies (config_look), in words"""
  if look is None:
    return []
  target, blocks, conf, err = look["target"], look["blocks"], look["conf"], look["err"]
  if not target:
    return [("no destination", "dim")]
  out = [(f"In ~/.ssh/config for {target}:\n", "bold")]
  if blocks:
    for path, line, text in blocks:
      out.append((f"{path.replace(os.path.expanduser('~'), '~', 1)}, line {line}:\n", "dim"))
      out.append((text + "\n", ""))
  else:
    out.append(("nothing (not an entry there: the host name as it is)\n", "dim"))
  if conf:
    first = lambda key: (conf.get(key) or [""])[0]
    keys = look["keys"]
    out.append(("\nWhat ssh makes of it all (ssh -G):\n", "bold"))
    out.append((f"{first('user')}@{first('hostname')} port {first('port')}"
                + (f", through {first('proxyjump')}" if first("proxyjump") not in ("", "none") else "")
                + (f", through the command {first('proxycommand')}" if first("proxycommand") not in ("", "none") else "")
                + (f"\nkeys: {', '.join(keys)}" if keys else "") + "\n", ""))
  elif err:
    out.append((f"\nssh does not take it: {err}\n", "red"))
  return out

# ---- the check of a connection in a terminal (cluster/sshcheck.py)
CHECK_RUNNING = "running · answer what it asks in the terminal (it has the keys) · Ctrl-] closes"
CHECK_DONE = "done · Again checks once more, Esc or Close closes"
CHECK_AGAIN_TIP = "check again from the start"
CHECK_CLOSE_TIP = "close (Ctrl-] while it runs)"
CHECK_TIP = "try the connection from scratch in a terminal, as the login goes, and say what is wrong"

def check_what(destination, full=None):
  """What a check is of, by name"""
  return sshsetup.label(full) if full else destination

def check_title(what):
  return f"Check of the connection to {what}"

def check_status(done, web=False):
  """The line over the check's terminal -> (text, style)"""
  return (web_words(CHECK_DONE, web), "green") if done else (web_words(CHECK_RUNNING, web), "yellow")

def check_argv(destination, full=None, pre_login="", pre_login_fallback=False):
  """The check's command (on the machine slurp runs on, in a terminal: it may ask a host key, a passphrase, a
  password, a code)"""
  return [sys.executable, "-m", "slurp.cluster.sshcheck",
          json.dumps({"destination": destination, "ssh": full or None, "pre_login": pre_login or "",
                      "pre_login_fallback": bool(pre_login_fallback)})]

# ---- a tab's settings: what a form's result sets, and how the tab takes it
NO_DESTINATION = "a tab of a cluster needs a destination (the machine slurp runs on: add a tab with an empty one)"

def parsed(result):
  """What a form's result (result(): a str or a dict) sets -> (destination, full settings or None, pre_login,
  pre_login_fallback, its own name)"""
  is_dict = isinstance(result, dict)
  full = sshsetup.clean(result.get("ssh")) if is_dict else None
  pre_login = str(result.get("pre_login") or "").strip() if is_dict else ""
  fallback = bool(result.get("pre_login_fallback")) and bool(pre_login) if is_dict else False
  name = str(result.get("name") or "").strip() if is_dict else ""
  if is_dict and not full:
    result = result.get("destination") or ""
  destination = full["host"] if full else str(result or "").strip()
  return destination, full, pre_login, fallback, name

def mark(cluster):
  """A tab's SSH settings as they are, to tell whether another view saved meanwhile (a form keeps the one it opened
  with; Save looks again)"""
  return json.dumps([cluster.name, cluster.destination, cluster.ssh, cluster.pre_login or "", bool(cluster.pre_login_fallback)],
                    sort_keys=True, default=str)

def facts(cluster):
  """A tab's settings as what a notice compares: {"destination", "ssh", "pre_login", "pre_login_fallback", "name"}"""
  return {"destination": cluster.destination, "ssh": dict(cluster.ssh) if cluster.ssh else None, "pre_login": cluster.pre_login or "",
          "pre_login_fallback": bool(cluster.pre_login_fallback), "name": cluster.name}

def apply(cluster, result):
  """The tab takes a form's result (its destination or full settings, the command before the login, its name); its
  session takes them at its next login -> {"error": why not} (no destination: a tab of a cluster stays one), or
  {"changed": whether its connection's settings differ, "ready": whether it is logged in (they apply at the next
  login), "before", "after": facts}"""
  destination, full, pre_login, fallback, name = parsed(result)
  if not destination:
    return {"error": NO_DESTINATION}
  before = facts(cluster)
  changed = (destination, full, pre_login, fallback) != (cluster.destination, cluster.ssh, cluster.pre_login, cluster.pre_login_fallback)
  cluster.destination, cluster.ssh, cluster.pre_login, cluster.pre_login_fallback = destination, full, pre_login, fallback
  cluster.name = sshsetup.label(full) if full else (name or destination)
  c = cluster.connection
  if c is not None: # (the session takes them at its next login)
    c.destination, c.ssh_options, c.pre_login, c.pre_login_fallback = destination, sshsetup.ssh_args(full), pre_login, fallback
  return {"changed": changed, "ready": bool(c is not None and c.ready), "before": before, "after": facts(cluster)}

def saved_text(name, ready, web=False):
  """What the view that saved a tab's changed settings is told -> (text, seconds)"""
  if ready:
    return web_words(f"{name}: the new SSH settings apply at the next login (Reconnect, R)", web), 8
  return f"{name}: SSH settings saved", 4

# ---- what every view is told of a tab that was added, changed or closed (decision R1 of M5), and the log's line
def by_text(by):
  """Who did it, in words: by None: the user at slurp's terminal; else a page of the web UI, by the id of the web
  link its browser came through ("": not known)"""
  if phone_id(by) is not None:
    return FROM
  return "in slurp's terminal" if by is None else f"from a browser (through web link {by})" if by else "from a browser"

def commands(fact):
  """What of a tab's settings runs a command on the machine slurp runs on, or changes how ssh is run -> {what: its
  text}: the command before the login, a ProxyCommand, the other ssh options"""
  out = {}
  if fact.get("pre_login"):
    out["Run before login"] = fact["pre_login"] + (" (only when the login fails without it)" if fact.get("pre_login_fallback") else "")
  options = list((fact.get("ssh") or {}).get("options") or [])
  proxy = [o for o in options if o.split("=", 1)[0].split()[0].strip().lower() == "proxycommand"]
  rest = [o for o in options if o not in proxy]
  if proxy:
    out["ProxyCommand"] = "; ".join(o.split("=", 1)[-1].strip() if "=" in o else o.split(None, 1)[-1] for o in proxy)
  if rest:
    out["ssh options"] = ", ".join(rest)
  return out

def where_text(fact):
  """Where a tab's settings log in, in a few words"""
  if not fact.get("destination"):
    return "the machine slurp runs on"
  full = fact.get("ssh")
  if not full:
    return f"ssh {fact['destination']}"
  return ("ssh " + (f"{full['user']}@" if full.get("user") else "") + full["host"] + (f" port {full['port']}" if full.get("port") else "")
          + (f" through {full['jump']}" if full.get("jump") else "")
          + (f" with {', '.join(full['identities'])}" if full.get("identities") else ""))

def changes(before, after):
  """What differs between a tab's settings before and after -> ([what changed, in words], whether a command of them
  did: the command before the login, a ProxyCommand, an ssh option)"""
  out = []
  if before.get("name") != after.get("name"):
    out.append(f"now called {after['name']}")
  if where_text(before) != where_text(after):
    out.append(f"{where_text(before)} → {where_text(after)}")
  old, new = commands(before), commands(after)
  command = False
  for what in ("Run before login", "ProxyCommand", "ssh options"):
    if old.get(what) != new.get(what):
      command = True
      out.append(f"{what}: {new[what]}" if what in new else f"{what}: none any more (it was: {old[what]})")
  return out, command

def added_notice(fact, by=None):
  """A tab was added -> (message, severity, seconds): where it logs in, and what it runs on the machine slurp runs on
  before (a command typed in a browser: every view sees it)"""
  runs = commands(fact)
  text = f"tab {fact['name']} added {by_text(by)}: {where_text(fact)}" + "".join(f"; {what}: {value}" for what, value in runs.items())
  return text, "warning" if runs and by is not None else "information", 10

def settings_notice(before, after, by=None, ready=False):
  """A tab's SSH settings were saved -> (message, severity, seconds), None: nothing of them changed"""
  what, command = changes(before, after)
  if not what:
    return None
  text = (f"the SSH settings of the tab {before['name']} were changed {by_text(by)}: " + "; ".join(what)
          + (" (they apply at the next login)" if ready else ""))
  return text, "warning" if command and by is not None else "information", 10

def closed_notice(name, by=None):
  return f"tab {name} closed {by_text(by)}", "information", 8

# ---- closing a tab: the terminal's question, and who else shows the tab (decision L1.3 of M5)
def close_question(name, remote=True, shells=0, others=0, transfers=0, showing=None, web=False):
  """Close's question -> (title, message, the button's label). What ends: its SSH session (a remote tab), its job
  list, the shells and the other subtabs of the terminal's, the connection of the transfers under way. showing (a
  browser asks): {"terminal": the terminal shows the tab, "browsers": how many OTHER pages of the web UI show it}:
  said after it, as it closes there too"""
  what = ["its job list"]
  if remote:
    what.insert(0, "its SSH session")
  if shells:
    what.append(f"its {shells} shell{'s' if shells > 1 else ''}" + (" in slurp's terminal" if web else ""))
  if others:
    what.append(f"its other subtabs ({others})" + (" in slurp's terminal" if web else ""))
  if transfers:
    what.append(f"the connection of {transfers} transfer{'s' if transfers > 1 else ''} under way (they wait for the tab)")
  message = f"This ends {', '.join(what[:-1])} and {what[-1]}." if len(what) > 1 else f"This ends {what[0]}."
  if showing is not None:
    message += " " + showing_text(showing)
  return f"Close the tab {name}?", message, "Close tab"

def showing_text(showing):
  """Who else has the tab, for a browser that closes it: it closes in every view, with what each has open in it"""
  browsers = int(showing.get("browsers") or 0)
  who = (["slurp's terminal shows it now"] if showing.get("terminal") else []) + \
        ([f"{browsers} other page{'s' if browsers > 1 else ''} of the web UI show{'' if browsers > 1 else 's'} it"] if browsers else [])
  return ("It closes in every view: in slurp's terminal and in every browser, with the shells and subtabs each has open in it"
          + (f" ({' and '.join(who)})." if who else "."))

def unsaved_refusal(name, files):
  """Why a browser cannot close a tab: a script in slurp's terminal has unsaved edits in it (the terminal cannot be
  asked from a browser)"""
  return (f"{name} is not closed: {', '.join(files)} {'has' if len(files) == 1 else 'have'} unsaved changes in slurp's terminal "
          "(save or close there first)")

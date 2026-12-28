"""Quota and Old files in scratch as both frontends show them (the TUI: ui/screens/storage.py, QuotaScreen and
ScratchScreen; the web UI: web/quota.py and web/scratch.py): the rows of the quotas with how full each is, the files
of a search with how old each is, what the scratch window says and asks. No Textual, no Rich: a text with a style is
parts, [(text, style)] with Rich's style names. web=True: as a page of the web UI says it, where the terminal's text
names a key.

The work itself is cluster/storage.py's (quota_info, scratch_dir, oldest_files, touch_files), in workers bound to the
tab's connection; a tab's scratch search is ONE, shared by the views that show it (the app's: ui/app.py)."""

import re
import time
from datetime import datetime

import humanize

DAY = 86400

def not_connected(cluster):
  """Why the cluster of a tab cannot be asked now (None: it can)"""
  c = cluster.connection
  if not cluster.destination:
    return None if cluster.name else "no tab"
  if c is None or not c.ready:
    return f"Not connected to {cluster.destination}: Connect in the overview or the job list, then load this again."
  return None


# ---- Quota
QUOTA_COLUMNS = [("filesystem", "left"), ("of", "left"), ("space used", "right"), ("limit", "right"), ("", "left"),
                 ("", "right"), ("files used", "right"), ("limit", "right"), ("", "left"), ("", "right")]
QUOTA_ASKING = "asking the filesystems (in the background) …"

def usage(used, limit):
  """How full: (share 0..1, its colour: "red" from 90 %, "yellow" from 75 %, else "green"), None: no limit"""
  if not limit:
    return None
  share = used / limit
  return share, "red" if share >= 0.9 else "yellow" if share >= 0.75 else "green"

def quota_title(name, fetching, info):
  """Quota's title, after its icon"""
  state = "loading …" if fetching else f"as of {info['time']:%H:%M:%S}" if info else ""
  return f"Quota on {name or '-'} · {state}"

def gb(kb):
  return humanize.naturalsize(kb * 1024, binary=True)

def soft(soft, hard, fmt):
  return f" (soft {fmt(soft)})" if soft and hard and soft != hard else ""

def quota_rows(info):
  """The rows of quota_info(): [{"filesystem": parts, "of", "space_used", "space_limit", "space": usage() of the space,
  "files_used", "files_limit", "files": usage() of the files}]"""
  rows = []
  for e in info["entries"]:
    kb_limit = e["kb_hard"] or e["kb_soft"]
    files_limit = e["files_hard"] or e["files_soft"]
    rows.append({"filesystem": [(e["filesystem"], "bold red" if e["over"] else "")], "of": f"{e['kind']} {e['name']}",
                 "space_used": gb(e["kb"]), "space_limit": (gb(kb_limit) if kb_limit else "-") + soft(e["kb_soft"], e["kb_hard"], gb),
                 "space": usage(e["kb"], kb_limit), "files_used": f"{e['files']:,}",
                 "files_limit": (f"{files_limit:,}" if files_limit else "-") + soft(e["files_soft"], e["files_hard"], lambda n: f"{n:,}"),
                 "files": usage(e["files"], files_limit)})
  return rows

def usage_parts(used):
  """The share of a usage() as the column after its bar says it (parts)"""
  if used is None:
    return [("no limit", "dim")]
  return [(f"{used[0]:.0%}", used[1])]

SITE_OUTPUT = "\nOutput of the site's quota command:\n"
NO_QUOTA = ("No quota found: none is set, or this machine has none of the programs that tell it (lfs quota, quota, "
            "mmlsquota, beegfs-ctl, zfs, ceph); the space of the filesystems is below.")
SPACE_TITLE = "Space of the filesystems"
SPACE_NOTE = "the whole filesystem, shared with everyone on it: not your quota"
SPACE_COLUMNS = [("filesystem", "left"), ("of", "left"), ("size", "right"), ("used", "right"), ("free", "right"), ("", "left"), ("", "right")]

def output_title(cmd):
  """The title over a quota command's output, as it printed it"""
  return f"\nOutput of {cmd}:\n"

def is_output_title(parts):
  """A note that is the title of a command's output (the next note is that output: shown as code)"""
  return len(parts) == 1 and parts[0][1] == "bold" and parts[0][0].startswith("\nOutput of ")

def space_rows(info):
  """The rows of the space of the storage directories' filesystems (df): [{"filesystem", "of", "size", "used", "free",
  "space": usage()}]"""
  return [{"filesystem": s["mount"] + (f" ({s['filesystem']})" if s["filesystem"] != s["mount"] else ""),
           "of": ", ".join(s["of"]), "size": gb(s["kb_size"]), "used": gb(s["kb_used"]), "free": gb(s["kb_free"]),
           "space": usage(s["kb_used"], s["kb_used"] + s["kb_free"]), "kb": (s["kb_used"], s["kb_used"] + s["kb_free"])}
          for s in info.get("space") or []]

def quota_notes(info):
  """What Quota shows under its table: the storage directories, the site's own quota command's output, the errors
  ([parts], one per block)"""
  out = []
  if info["dirs"]:
    out.append([("\n" + "  ".join(f"${k} = {v}" for k, v in info["dirs"].items()), "dim")])
  for cmd, text in info.get("outputs") or []: # (the site's own commands, of its pack)
    out.append([(output_title(cmd), "bold")])
    out.append([(text, "")])
  if info["site"]:
    out.append([(SITE_OUTPUT, "bold")])
    out.append([(info["site"], "")])
  if info.get("no_quota"):
    out.append([(NO_QUOTA, "yellow")])
  for err in info["errors"]:
    out.append([(err, "red")])
  return out


# ---- Old files in scratch
SCRATCH_TITLE = "old files in scratch"
BY = [("last access", "atime"), ("last modification", "mtime")]
DAYS = "30"
DIR_PLACEHOLDER = "$SCRATCH"
EXCLUDE_PLACEHOLDER = "exclude paths matching (regex, e.g. /keep/|\\.git/)"
EXCLUDE_TIP = ("files whose path matches are left out of the list and of every touch (Enter: apply)",
               "files whose path matches are left out of the list and of every touch (Enter applies it)")
COLUMNS = [("mark", "✓"), ("atime", "Last access"), ("mtime", "Last modified"), ("age", "Age"), ("size", "Size"), ("path", "Path")]
LOOKING = "looking for the scratch directory …"
NO_SCRATCH = "$SCRATCH is not set on this cluster: type the directory and press Search"
ABORTED = "search aborted"
TOUCHING = "touching …"
SEARCH_FIRST = "search first"
CHANGED = "the search changed meanwhile (elsewhere): nothing touched; search again"
SELECT_FIRST = ("select files first (click a row or Space; A selects all)", "select files first (click a row; Select all selects all)")
TOUCH_BUTTONS = {"touch-selected": "Touch selected", "touch-listed": "Touch all listed", "touch-all": "Touch all my files there"}

def tip(pair, web=False):
  return pair[1 if web else 0]

def searching(directory):
  return f"searching the files of the user in {directory} (in the background, it can take minutes) …"

def days(text):
  """The days typed (30 for what is no number)"""
  try:
    return max(0, int(text))
  except (TypeError, ValueError):
    return 30

def exclude(text):
  """(the compiled exclude regex or None, why it is not one: "" when it is or nothing is typed)"""
  text = (text or "").strip()
  if not text:
    return None, ""
  try:
    return re.compile(text), ""
  except re.error as e:
    return None, f"invalid exclude regex: {e}"

def visible(result, rx):
  """Indices of the listed files that are not excluded"""
  if not result:
    return []
  return [i for i, f in enumerate(result["files"]) if rx is None or not rx.search(f["path"])]

def age_level(age, limit):
  """A file's colour: "red" older than the limit, "yellow" in its last fifth (seconds), else \"\""""
  return "red" if age > limit else "yellow" if limit * 0.8 < age <= limit else ""

def scratch_rows(result, shown, selected, days_, now=None):
  """The rows of the files shown (indices): [{"key": index, "mark", "atime", "mtime", "age", "size", "path", "level"}]"""
  now, limit = now or time.time(), days_ * DAY
  rows = []
  for i in shown:
    f = result["files"][i]
    age = now - f[result["by"]]
    rows.append({"key": i, "mark": "✓" if i in selected else "", "atime": datetime.fromtimestamp(f["atime"]).strftime("%Y-%m-%d %H:%M"),
                 "mtime": datetime.fromtimestamp(f["mtime"]).strftime("%Y-%m-%d %H:%M"), "age": f"{age / DAY:.0f} d",
                 "size": humanize.naturalsize(f["size"]), "path": f["path"], "level": age_level(age, limit)})
  return rows

def status(result, shown, days_, now=None):
  """What the scratch window says of a search's result: (text, style)"""
  if result["error"]:
    return f"search failed: {result['error']}", "red"
  now, limit = now or time.time(), days_ * DAY
  old = near = 0
  for i in shown:
    level = age_level(now - result["files"][i][result["by"]], limit)
    old += level == "red"
    near += level == "yellow"
  n, size = result["total"]
  what = "access" if result["by"] == "atime" else "modification"
  listed = f"the {len(result['files'])} with the oldest {what} are listed" if n > len(result["files"]) else "all listed"
  excluded = len(result["files"]) - len(shown)
  return (f"{n} files ({humanize.naturalsize(size)}) of the user in {result['directory']}, {listed}"
          + (f", {excluded} of them excluded" if excluded else "") + "; "
          f"{old}{'+' if n > len(result['files']) and old == len(result['files']) else ''} not {'used' if result['by'] == 'atime' else 'changed'} "
          f"for more than {days_} days (red), which an automatic cleanup may delete, {near} close to it (yellow) · "
          f"searched in {result.get('seconds', 0):.0f} s at {result['time']:%H:%M}", "bold red" if old else "yellow" if near else "green")

def touch_targets(which, result, shown, selected):
  """The paths a Touch button touches (touch-all: [], every file of the user in the directory)"""
  if which == "touch-all":
    return []
  if which == "touch-selected":
    return [result["files"][i]["path"] for i in sorted(set(selected) & set(shown))]
  return [result["files"][i]["path"] for i in shown]

def touch_question(which, result, paths, exclude_text=""):
  """(title, message, button) of the question before a touch; exclude_text: the exclude regex typed, if it is one"""
  what = "atime" if result["by"] == "atime" else "both"
  count = (f"all {result['total'][0]} files of the user in {result['directory']}" + (f" except those matching {exclude_text}" if exclude_text else "")
           if which == "touch-all" else f"{len(paths)} files")
  message = (f"Touch {count}: set their {'access time' if what == 'atime' else 'access and modification times'} to now, so "
             "that an automatic cleanup that looks at it does not delete them yet.\n\nNote: many sites do not allow keeping "
             "files in scratch this way (their usage policy may count it as circumventing the cleanup); scratch is not "
             "meant for keeping data. Move what you need to keep to a project or home filesystem.")
  return "Touch files?", message, "Touch"

def touch_what(result):
  """What a touch sets: "atime" (a search by access), "both" (by modification)"""
  return "atime" if result["by"] == "atime" else "both"

def touched_text(count, error):
  """(what a touch says when done, its severity)"""
  return (f"touched {'all files' if count is None else f'{count} file' + ('' if count == 1 else 's')}" + (f" (errors: {error})" if error else ""),
          "warning" if error else "information")

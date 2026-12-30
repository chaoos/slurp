"""The categories of a tab's jobs as both frontends show them (the TUI: ui/screens/categories.py and
category_rules.py; the web UI: web/categories.py and web/category_rules.py): the tree with its counts, a category's
numbers, its jobs as rows, the jobs in no category, what its changes ask and say, the rules with what each matches,
the rule form's entry and preview, Apply now's two choices. No Textual, no Rich: a text with a style is parts,
[(text, style)] with Rich's style names; an empty text is []. web=True: as a page of the web UI says it, where the
terminal's text names a key.

The store is the tab's categories (cluster/categories.py Store: read only here); the jobs of the job list are the
tab's (cluster.jobs); what Slurm reported of a category's jobs is a view's own (known: {job id: [Job]}, asked: the ids
asked): fetch_jobs asks it, in a worker bound to the tab's connection (never on a UI's loop)."""

import time
import uuid

from . import joblist
from .cancel import short_reason
from .cluster import categories as cat
from .jobactions import category_nodes

NONE = "\x00none" # (the tree's "not categorized": the jobs of the job list that are in no category)
CHUNK = 200 # job ids per sacct -j

COLUMNS = [("job", "Job"), ("name", "Name"), ("category", "Category"), ("state", "State"), ("nodes", "Nodes"),
           ("elapsed", "Elapsed"), ("node_h", "Node h"), ("gpu_h", "GPU h"), ("submit", "Submit"), ("end", "End"),
           ("cancelled", "Cancelled because")]

SELECT_FIRST = "select a category in the tree first"
NOT_READ = "the categories are read with the job list: load it first (r)"
NOT_READ_WEB = "the categories are read with the job list: load it first (reload the job list)"
RELOAD_OFFLINE = "the cluster cannot be reached: showing what is kept on the machine slurp runs on"
NAME_PLACEHOLDER = "project X/production runs"


def plain(parts):
  return "".join(part[0] for part in parts)

def s(n):
  return "s" if n != 1 else ""

def hours_text(h):
  return f"{h:,.1f}" if h < 10_000 else f"{h:,.0f}"

def category_parts(path, style=""):
  """a/b/c with the categories it is in dimmed ([]: none)"""
  if not path:
    return []
  up = cat.parent(path)
  return ([(up + "/", "dim")] if up else []) + [(cat.leaf(path), style)]

def not_read(web=False):
  return NOT_READ_WEB if web else NOT_READ


# ---- the tree
def tree(store, loose, counts=True):
  """The categories as a tree (jobactions.category_nodes), under its root (path "": all of them, with how many jobs
  are in a category) and with "not categorized" (path NONE) at the end: {"path", "parts", "children"}"""
  root = [("all categories", "")] + ([(f"  {len(store.jobs)}", "dim")] if store.jobs else [])
  none = [("not categorized", "italic")] + ([(f"  {len(loose)}", "dim")] if loose else [])
  return {"path": "", "parts": root, "children": category_nodes(store, counts) + [{"path": NONE, "parts": none, "children": []}]}

def shown_path(store, path):
  """The category to show of the one asked for: one that is gone: the one it was in, if that is there, else all"""
  if path and path != NONE and path not in store.paths:
    path = cat.parent(path) if cat.parent(path) in store.paths else ""
  return path

def store_of(cluster):
  """The tab's categories (none read yet: an empty store)"""
  return cluster.categories or cat.Store(cluster.slurm_cluster or "default")


# ---- the jobs of a category
def uncategorized(store, jobs):
  """The jobs of the job list (queued, and those finished since …) in no category: {job id or array id: [jobs]}"""
  out = {}
  for job in jobs:
    if not store.category_of(job.jid):
      out.setdefault(cat.array_of(job.jid) if "_" in job.jid else job.jid, []).append(job)
  return dict(sorted(out.items(), key=lambda kv: [int(x) for x in kv[0].split("_") if x.isdigit()], reverse=True))

def ids_of(store, path, loose=None):
  """The job ids a category shows (NONE: those of loose, the jobs in no category)"""
  return list(loose or {}) if path == NONE else store.job_ids(path)

def fetch_jobs(ids):
  """(in a worker bound to the tab's connection) The jobs from Slurm (sacct -j: also old ones), in chunks; an array id
  gives all its tasks -> {job id of ids: [jobs]}"""
  from .cluster.jobs import load_jobs
  found = {}
  for i in range(0, len(ids), CHUNK):
    for job in load_jobs(None, jids=ids[i:i + CHUNK]):
      found.setdefault(cat.array_of(job.jid) if cat.array_of(job.jid) in ids else job.jid, []).append(job)
  return found

def jobs_of(jid, known, asked, listed, loose=None):
  """What Slurm reported for a job id of the store: the job, or the tasks of an array (or one task). known, asked: what
  the view asked Slurm; listed: the jobs of the job list (those of a job not asked yet, or while the cluster cannot be
  reached); loose: "not categorized" is shown, its jobs"""
  if loose is not None:
    return loose.get(jid, [])
  jobs = known.get(jid)
  if jobs is None and "_" in jid: # a single task of an array
    jobs = [j for j in known.get(cat.array_of(jid), []) if j.jid == jid]
  if not jobs and jid not in asked: # (not asked yet, or the cluster cannot be reached: those of the job list)
    jobs = [j for j in listed if j.jid == jid or "_" not in jid and cat.array_of(j.jid) == jid]
  return jobs or []

def whole_array(jid, jobs):
  """The row is an array as a whole (its tasks), not one job or one task"""
  return len(jobs) > 1 or bool(jobs) and "_" in jobs[0].jid and "_" not in jid

def info_parts(store, path, ids, jobs_of, cluster, fetching=False, started=0.0, offline=False, asked=(), web=False):
  """The numbers of the category shown (path; NONE: the jobs in no category) of its jobs (ids; jobs_of(jid): what is
  known of each): how many, by state, the hours, from when to when, partitions, accounts, users, hidden, its rules,
  the ones Slurm no longer knows -> parts"""
  out = []
  def add(text, style=""):
    out.append((text, style))
  jobs = []
  for jid in ids:
    jobs.extend(jobs_of(jid))
  # (a task that is in another category than its array: counted there, not twice)
  jobs = list({j.jid: j for j in jobs if not ("_" in j.jid and j.jid not in ids and store.category_of(j.jid) != store.category_of(cat.array_of(j.jid)))}.values())
  m = cat.summary(jobs)
  none = path == NONE
  title = "not categorized" if none else path or "all categories"
  add(title + "\n", "bold")
  subs = [] if none else store.children(path)
  if none:
    since = f"those finished since {cluster.since:%m-%d %H:%M}" if cluster.since else "no finished ones"
    add(f"{len(ids)} job{s(len(ids))} of the job list in no category (queued, and {since}: "
        "older ones are not in the job list)" + (f", {m['tasks']} with their array tasks" if m["tasks"] > m["jobs"] else "") + "\n")
  else:
    add(f"{len(ids)} job{s(len(ids))} put in it" + (f" (with the {len([p for p in store.paths if cat.within(p, path) and p != path])} categories in it)" if subs else "")
        + (f", {m['tasks']} with their array tasks" if m["tasks"] > m["jobs"] else "") + "\n")
  if fetching:
    add(f"asking Slurm … {time.monotonic() - started:.0f} s\n", "yellow")
  elif offline and not none:
    add("the cluster cannot be reached: the numbers are of the jobs kept with the job list; the others when it "
        "is back " + ("(reload this view)" if web else "(r)") + "\n", "bold yellow")
  unknown = [j for j in ids if j in asked and not jobs_of(j)]
  states = m["states"]
  if jobs:
    parts = [(f"{states[k]} {k}", style) for k, style in (("running", "green"), ("pending", "yellow"), ("completed", ""),
             ("failed", "red"), ("cancelled", "dim"), ("other", "dim")) if states.get(k)]
    for i, (text, style) in enumerate(parts):
      if i:
        add("  ·  ", "dim")
      add(text, style)
    if m["success"] is not None:
      add(f"   ({m['success'] * 100:.0f} % of those that ended completed)", "dim")
    add("\n")
    add("Node hours ", "bold")
    add(hours_text(m["node_hours"]))
    add("   CPU hours ", "bold")
    add(hours_text(m["cpu_hours"]))
    if m["gpu_hours"]:
      add("   GPU hours ", "bold")
      add(hours_text(m["gpu_hours"]))
    add("   run time ", "bold")
    add(hours_text(m["elapsed_hours"]) + " h\n")
    if m["first_submit"]:
      add("From ", "bold")
      add(m["first_submit"].replace("T", " ")[:16])
      add(" (first submit)")
      if m["last_end"]:
        add(" to ", "bold")
        add(m["last_end"].replace("T", " ")[:16] + " (last end)")
      add("\n")
    for label, counter in (("Partitions", m["partitions"]), ("Accounts", m["accounts"])):
      add(f"{label} ", "bold")
      add(", ".join(f"{k} {v}" for k, v in counter.most_common(6)) + "\n")
    if len(m["users"]) > 1:
      add("Users ", "bold")
      add(", ".join(f"{k} {v}" for k, v in m["users"].most_common(6)) + "\n")
  elif not ids and none:
    add("Every job of the job list is in a category.\n", "dim")
  elif not ids:
    if web:
      add("No jobs in it yet: in the job list, mark jobs and categorize them (Categorize…).\n" if store.paths else
          "No categories yet. In the job list: mark jobs, then Categorize… puts them in a category (a new one is made); "
          "or New here.\n", "dim")
    else:
      add("No jobs in it yet: in the job list, mark jobs (m) and categorize them (c).\n" if store.paths else
          "No categories yet. In the job list: mark jobs (m), then c puts them in a category (a new one is made); "
          "or New here.\n", "dim")
  by = "" if none else store.hidden_by(path)
  if by:
    add("Hidden in the job list" + ("" if by == path else f", with {by}") + ": its jobs are left out there "
        f"(cat:{path} in its filter shows them)\n", "bold yellow")
  rules = [] if none or not path else store.rules_of(path)
  if rules:
    pairs = job_pairs(cluster)
    add("Rules ", "bold")
    for i, rule in enumerate(rules):
      n = store.rule_count(rule, pairs)["match"]
      add(("; " if i else "") + rule["pattern"] + (" (off)" if not rule["on"] else "") + f": matches {n} of the job list")
    add("  (Rules…)\n" if web else "  (u)\n", "dim")
  if unknown:
    add(f"{len(unknown)} no longer known to Slurm (accounting kept only so long): {', '.join(unknown[:8])}"
        + (" …" if len(unknown) > 8 else "") + "\n", "dim")
  return out

def job_row(jid, store, path, jobs, asked, offline):
  """A row of the category's jobs -> {"key": the job id, "array": a whole array, "tasks": how many jobs, "words": the
  Job cell's text (an array: with its tasks), "name", "category": parts (where it is, from the category shown),
  "state": ("job", Slurm's state) | ("array", parts: how many tasks in which state) | ("none", parts: not known),
  "nodes", "elapsed", "node_h", "gpu_h", "submit", "end", "cancelled"}"""
  from .cluster.jobs import fmt_time, is_time
  where = store.jobs[jid]["category"] if jid in store.jobs else ""
  rel = "" if path == NONE else where[len(path) + 1:] if path and where != path else "" if path else where
  cancelled = short_reason(store.cancel_reason_of(jid))
  if not jobs:
    state = ([("not known to Slurm", "dim")] if jid in asked else [("cluster not reachable", "yellow")] if offline else
             [("asking Slurm …", "yellow")])
    return {"key": jid, "array": False, "tasks": 0, "words": jid, "name": store.jobs[jid].get("name") or "",
            "category": category_parts(rel), "state": ("none", state), "nodes": "", "elapsed": "", "node_h": "", "gpu_h": "",
            "submit": "", "end": "", "cancelled": cancelled}
  array = whole_array(jid, jobs)
  first = jobs[0].rec
  m = cat.summary(jobs)
  ends = [j.rec["End"] for j in jobs if is_time(j.rec.get("End") or "")]
  return {"key": jid, "array": array, "tasks": len(jobs), "words": f"{jid} ({len(jobs)} tasks)" if array else jid,
          "name": first.get("JobName") or "", "category": category_parts(rel),
          "state": ("array", joblist.mixed_state_parts(jobs)) if array else ("job", jobs[0].state),
          "nodes": first.get("NNodes") or "", "elapsed": "" if array else first.get("Elapsed") or "", "node_h": hours_text(m["node_hours"]),
          "gpu_h": hours_text(m["gpu_hours"]) if m["gpu_hours"] else "",
          "submit": fmt_time(min(j.rec["Submit"] for j in jobs)) if is_time(first.get("Submit") or "") else "",
          "end": fmt_time(max(ends)) if ends else "", "cancelled": cancelled}


# ---- the buttons and what they ask and say
# (id, label, tooltip; the terminal's key in it: web_tip drops it)
BUTTONS = {
  "new": ("New", "a new category in the one selected (n)"),
  "rename": ("Rename", "rename or move it, with what is in it (e)"),
  "delete": ("Delete", "its jobs go to the category it is in (Del)"),
  "reload": ("Reload", "ask Slurm again (r)"),
  "list": ("In the job list", "the job list filtered to this category (l)"),
  "categorize": ("Categorize…", "the marked jobs (m), else the one selected, in a category, another or a new one (c)"),
  "take_out": ("Take job out", "the marked jobs (m), else the one selected, leave their category (x)"),
  "notes": ("Notes…", "notes of the category, in Markdown (o)"),
  "rules": ("Rules…", "rules that put jobs in categories by their name (u)"),
  "hide": ("Hide jobs in this category in the job list", "the job list leaves out the jobs of this category and of those in it (h)"),
}
WEB_TIPS = {"categorize": "the marked jobs, else the one selected, in a category, another or a new one",
            "take_out": "the marked jobs, else the one selected, leave their category"}

def tip(key, web=False):
  """A button's tooltip (web: without the terminal's key)"""
  if web:
    return WEB_TIPS.get(key) or BUTTONS[key][1].rsplit(" (", 1)[0]
  return BUTTONS[key][1]

def categorize_label(marked):
  return f"Categorize {marked} job{s(marked)}…" if marked else "Categorize…"

def take_out_label(marked):
  return f"Take {marked} job{s(marked)} out" if marked else "Take job out"

def hide_button(store, path):
  """Hide …, or Show … for a hidden one; hidden with a category it is in: that one says so -> (label, enabled, warning:
  it is hidden itself)"""
  path = "" if path == NONE else path
  by = store.hidden_by(path)
  shown = by == path and path
  return (("Show jobs in this category in the job list" if shown else f"Hidden with {by}" if by else BUTTONS["hide"][0]),
          not (not path or bool(by and by != path)), bool(shown))

def hide_op(store, path):
  """Hide's change of the category shown (["hide", path, hide, True]: of one that is there, see categories.Store.there),
  None: nothing to do (no category; hidden with the one it is in)"""
  path = "" if path == NONE else path
  if not path or store.hidden_by(path) not in ("", path):
    return None
  return ["hide", path, path not in store.hidden, True]

def hidden_text(store, path, hide, listed):
  """What Hide says once done (store: as it is then; listed: the jobs of the job list)"""
  n = sum(1 for job in listed if cat.within(store.category_of(job.jid), path))
  return f"the {n} job{s(n)} of {path} in the job list: " + ("hidden (the status line counts them)" if hide else "shown again")

def notes_title(path, text):
  """The title of the notes' box (none: no box)"""
  return f"notes of {cat.leaf(path)}" if text else ""

def notes_note(shown, web=False):
  """The note of the notes' editor (NotesScreen; shown: where they are shown)"""
  return (f"Markdown: # headings, **bold**, - lists, `code`, [links](https://…). Shown {shown}. Empty: no notes."
          + ("" if web else " Ctrl+S saves."))

def new_name(base):
  """New's name dialog, in the category shown (base) -> (title, value, note, its button)"""
  return ("New category" + (f" in {base}" if base else ""), base + "/" if base else "", "a/b: b in the category a (made too, if it is new)",
          "Make it")

def rename_name(old):
  """Rename's name dialog -> (title, value, note, its button)"""
  return (f"Rename or move {old}", old, "With all it has (jobs, categories). Another path moves it (into a category that "
          "exists: they are merged).", "Rename")

def delete_question(store, path):
  """Delete's question -> (title, message, button)"""
  n = store.count(path)
  up = cat.parent(path)
  inner = len([p for p in store.paths if cat.within(p, path) and p != path])
  rules = len([r for r in store.rules if cat.within(r["category"], path)])
  return (f"Delete the category {path}?",
          (f"The {inner} categories in it go too. " if inner else "")
          + (f"Its {rules} rule{s(rules)} go too. " if rules else "")
          + (f"Its {n} job{s(n)} go to {up}." if n and up else
             f"Its {n} job{s(n)} are in no category then (the jobs stay as they are)." if n else
             "It has no jobs."), "Delete")

def list_filter(path):
  """In the job list: the job list's filter for the category shown"""
  return "cat:-" if path == NONE else f"cat:{path}"


# ---- the rules (category_rules)
SCOPE_LABELS = {
  "new": "New jobs only: those submitted from now on",
  "uncategorized": "Jobs in no category: those of the job list now, and the new ones",
  "all": "All jobs: also moved out of another category, now and the new ones",
}
SCOPE_SHORT = {"new": "new jobs", "uncategorized": "in no category", "all": "all (moves)"}
RULES_TITLE = "Rules of the categories"
RULES_NOTE = ("They put jobs in a category by their name, when the job list loads; each job once. The first rule that "
              "matches a job has it. Kept on the cluster, with the categories.")
RULE_COLUMNS = [("on", "On"), ("pattern", "Job names"), ("category", "Category"), ("scope", "Takes"), ("match", "Matches now")]
NO_RULES = "No rules yet. New… makes one: e.g. the jobs named ci-[0-9]+ into the category CI."
# (label, tooltip with the terminal's key: rule_tip drops it)
RULE_BUTTONS = {
  "new": ("New…", "a new rule (n)"),
  "edit": ("Edit…", "the rule selected (e, Enter)"),
  "delete": ("Delete", "the rule selected; the jobs it put in stay (Del)"),
  "apply": ("Apply now…", "the rule selected on all the jobs of the job list now (a)"),
}
FORM_NEW = "New rule: jobs into a category by their name"
FORM_CHANGE = "Change the rule"
FORM_PATTERN = ("Job names that match", "ci-[0-9]+", "A regular expression for the whole name: ci-[0-9]+ takes ci-1234, "
                "not ci-1234-b or my-ci-1; ci-.* takes all that start with ci-; (train|eval)_.* either.")
FORM_CATEGORY = ("go into the category", "CI  (a/b: b in a; made if it is new)")
FORM_SCOPE = "Which jobs"
FORM_SCOPE_NOTE = ("Each job is looked at once, when the job list loads: one taken out of the category by hand is not put "
                   "back. Of several rules, the first that matches a job has it.")
FORM_ON = "On (off: kept, but it does nothing)"
FORM_EMPTY = "type a pattern: what it matches in the job list shows here"

def rule_tip(key, web=False):
  return RULE_BUTTONS[key][1].rsplit(" (", 1)[0] if web else RULE_BUTTONS[key][1]

def job_pairs(cluster):
  """The jobs of the job list as the rules see them: [(jid, name)]"""
  return [(job.jid, job.rec.get("JobName") or "") for job in cluster.jobs.values()]

def newest(pairs):
  """The highest job number of the job list (a rule for new jobs takes the ones above it)"""
  return max((n for n in (cat.job_number(j) for j, _ in pairs) if n is not None), default=0)

def count_parts(count, category):
  """"matches 12 jobs of the job list: 8 in CI already, 3 in no category, 1 in another" -> parts"""
  n = count["match"]
  if not n:
    return [("matches no job of the job list", "dim")]
  parts = [(f"{count['there']} in {category} already", "green"), (f"{count['none']} in no category", "yellow"),
           (f"{count['other']} in another category", "magenta")]
  out = [(f"matches {n} job{s(n)} of the job list: ", "")]
  shown = [(t, style) for (t, style), k in zip(parts, ("there", "none", "other")) if count[k]]
  for i, (t, style) in enumerate(shown):
    if i:
      out.append((", ", ""))
    out.append((t, style))
  return out

def rule_rows(store, pairs):
  """The rules as the list shows them: [{"key": its id, "on": parts, "pattern", "category", "scope": short, "match":
  parts}]"""
  rows = []
  for rule in store.rules:
    count = store.rule_count(rule, pairs)
    rows.append({"key": rule["id"], "on": [("●", "green")] if rule["on"] else [("○ off", "dim")], "pattern": rule["pattern"],
                 "category": rule["category"], "scope": SCOPE_SHORT[rule["scope"]],
                 "match": [(f"{count['match']}" + (f" ({count['none'] + count['other']} not in it)" if count["none"] + count["other"] else ""),
                            "" if count["match"] else "dim")]})
  return rows

def rule_detail(store, rule, pairs):
  """Under the list: the rule selected (None: there is none), what it matches now, how far it has looked -> parts"""
  if rule is None:
    return [(NO_RULES, "dim")]
  count = store.rule_count(rule, pairs)
  out = [(cat.rule_text(rule), "bold"), (f"  ({SCOPE_LABELS[rule['scope']].split(':')[0].lower()}" + ("" if rule["on"] else ", off") + ")\n", "")]
  out += count_parts(count, rule["category"])
  if rule["after"]:
    out.append((f"\nhas looked at the jobs up to {rule['after']}; it takes newer ones", "dim"))
  if rule.get("made"):
    out.append((f"\nmade {rule['made'].replace('T', ' ')[:16]}", "dim"))
  return out

def toggled(rule, pairs):
  """The rule turned on or off (on again, for new jobs: those from now on)"""
  new = dict(rule, on=not rule["on"])
  if new["on"] and new["scope"] == "new":
    new["after"] = max(rule["after"], newest(pairs))
  return new

def rule_delete_question(rule):
  return (f"Delete the rule {cat.rule_text(rule)}?", "The jobs it put in stay in the category.", "Delete")

def rule_entry(rule, pattern, category, scope, on, pairs):
  """The rule of the form (rule: the one changed, None: a new one) (ValueError: what is wrong). Its "after": kept if
  it stays the same rule; a new or changed one starts again (new jobs: those above the newest of the job list; else all
  of them). "made": a new one's now; a changed one keeps its own (none, of an older file: none)"""
  r = rule or {}
  entry = {"id": r.get("id") or uuid.uuid4().hex[:8], "pattern": pattern.strip(), "category": category, "scope": scope,
           "on": on, "made": r.get("made", "") if rule else time.strftime("%Y-%m-%dT%H:%M:%S")}
  new = cat.rule_entry(dict(entry, after=0))
  same = r and all(r.get(k) == new[k] for k in ("pattern", "category", "scope")) and (r.get("on") or not new["on"])
  new["after"] = r.get("after", 0) if same else newest(pairs) if new["scope"] == "new" else 0
  return new

def rule_preview(store, pairs, pattern, category, scope):
  """What the form's pattern matches in the job list now, as it is typed: (parts, whether it is a rule: False when
  empty or not valid)"""
  pattern = pattern.strip()
  if not pattern:
    return [(FORM_EMPTY, "dim")], False
  try:
    rule = cat.rule_entry({"id": "preview", "pattern": pattern, "category": category or "?", "scope": scope})
  except ValueError as e:
    return [(str(e), "red")], False
  count = store.rule_count(rule, pairs)
  out = count_parts(count, rule["category"])
  names = sorted({n for _j, n in pairs if cat.rule_matches(rule, n)})
  if names:
    out.append(("\ne.g. " + ", ".join(names[:5]) + (" …" if len(names) > 5 else ""), "dim"))
  takes = {"new": count["none"] + count["other"] and "none of these (they are not new): Apply now in the rules window puts them in",
           "uncategorized": count["none"] and f"the {count['none']} in no category, when the job list loads next",
           "all": count["none"] + count["other"] and f"these {count['none'] + count['other']}, when the job list loads next"}[rule["scope"]]
  if takes:
    out.append((f"\nit takes {takes}", ""))
  return out, True

def apply_nothing(rule, count):
  """Apply now with nothing to do: what is said (None: there is something to do)"""
  if count["none"] + count["other"]:
    return None
  return (f"nothing to do: the {count['match']} jobs it matches are in {rule['category']} already" if count["match"]
          else "it matches no job of the job list")

def apply_title(rule):
  return f"Apply {cat.rule_text(rule)} now"

def apply_parts(count, category):
  return count_parts(count, category) + [("\nTo the jobs of the job list (queued, and those finished since …), whatever "
                                          "the rule has seen already.", "dim")]

def apply_choices(count, category):
  """Apply now's two choices besides Cancel: [(answer, label, variant, enabled)], "move" only when some are in another
  category"""
  out = []
  if count["other"]:
    out.append(("move", f"Also move the {count['other']} in another", "warning", True))
  out.append(("none", f"Put the {count['none']} in no category in {category}", "primary", bool(count["none"])))
  return out

def apply_op(rule, pairs, how):
  """Apply now's change (how: "none" or "move")"""
  return ["apply_rule", rule["id"], pairs, how == "move"]

def applied_text(jids, category):
  n = len(jids or [])
  return f"{n} job{s(n)} put in {category}"

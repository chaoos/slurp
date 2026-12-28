"""rsync's command lines, its progress (--info=progress2, name1) and statistics (--stats), and what its exit codes mean.

Every run has the same options, so that running a transfer again only copies what is missing or changed: -rlpt
(recursive, symlinks as symlinks, permissions, times; not owners and groups: their numbers differ between sites),
half-copied files in .slurp-partial (the next run goes on from them), never --delete."""

import re

PARTIAL_DIR = ".slurp-partial"

# Sources may be patterns (/path/to/dir/*.h5): each match is copied, as cp would. rsync does not expand them on the side
# that sends, so the shell there does, just before rsync: a pattern goes to it marked, the snippet replaces it by its
# matches (in order; IFS empty: no splitting at spaces, only the pattern); a pattern that matches nothing stays as it
# is, and rsync says it is not there. One line: it goes into the scripts of channels too. The list is made anew once, of its
# own words by their numbers ("${1}" ${2#SLURP-GLOB:} …), gathered in hundreds: a step for each path or match took a
# minute for 10,000, and words added to all before them one by one 12 s with bash.
GLOB_MARK = "SLURP-GLOB:"
EXPAND = ('case "$*" in *' + GLOB_MARK + '*) q=; w=; i=0; for a do i=$((i + 1)); case $a in ' + GLOB_MARK + '*) w="$w \\${$i#' + GLOB_MARK + '}";; '
          '*) w="$w \\"\\${$i}\\"";; esac; case $i in *00) q=$q$w; w=;; esac; done; IFS=; eval "set -- $q$w"; unset IFS;; esac')

# ---- brace expansion of sources, as bash's: {a,b,c}, {1..1000..20}, {001..100}, {a..e}, nested; then each a path or a
# pattern. Done here (not by a shell: no $(…), no variables), the same on every route; a source keeps its braces
# (one line in the list) and is expanded where the sources are used (sources())
MAX_EXPANDED = 10_000
SEQUENCE = re.compile(r"^(-?\d+|[A-Za-z])\.\.(-?\d+|[A-Za-z])(?:\.\.(-?\d+))?$")

class TooMany(ValueError):
  """A brace expansion of more paths than MAX_EXPANDED"""

def has_braces(path):
  return len(braces(path)) > 1 or braces(path) != [path]

def _sequence(body):
  """The items of a sequence {x..y[..step]}, or None (not one: literal braces)"""
  m = SEQUENCE.match(body)
  if not m:
    return None
  a, b, step = m.group(1), m.group(2), abs(int(m.group(3) or 1)) or 1
  if a.lstrip("-").isdigit() and b.lstrip("-").isdigit():
    x, y = int(a), int(b)
    width = max(len(a), len(b)) if (a.lstrip("-").startswith("0") and len(a.lstrip("-")) > 1) or \
                                     (b.lstrip("-").startswith("0") and len(b.lstrip("-")) > 1) else 0
    if abs(y - x) // step + 1 > MAX_EXPANDED:
      raise TooMany(f"{{{body}}} makes more than {MAX_EXPANDED:,} paths")
    numbers = range(x, y + 1, step) if x <= y else range(x, y - 1, -step)
    return [f"{n:0{width}d}" if width else str(n) for n in numbers]
  if a.isalpha() and b.isalpha():
    x, y = ord(a), ord(b)
    return [chr(c) for c in (range(x, y + 1, step) if x <= y else range(x, y - 1, -step))]
  return None

def braces(text):
  """bash's brace expansion of a text: [the texts], in order (no braces, or braces that are none: [text])"""
  depth, start, i = 0, None, 0
  while i < len(text):
    c = text[i]
    if c == "\\":
      i += 2
      continue
    if c == "{" and not (i and text[i - 1] == "$"): # (${…}: not ours)
      if depth == 0:
        start = i
      depth += 1
    elif c == "}" and depth:
      depth -= 1
      if depth == 0:
        body, prefix, suffix = text[start + 1:i], text[:start], text[i + 1:]
        items = _sequence(body)
        if items is None: # (a list: its commas at the top)
          items, level, part = [], 0, ""
          for ch in body:
            if ch == "{":
              level += 1
            elif ch == "}":
              level -= 1
            if ch == "," and level == 0:
              items.append(part)
              part = ""
            else:
              part += ch
          items.append(part)
          if len(items) < 2: # (no comma, no sequence: literal braces; braces later on may be ones)
            rest = braces(suffix)
            return [prefix + "{" + b + "}" + r for b in braces(body) for r in rest]
          items = [x for item in items for x in braces(item)]
        out = []
        for item in items:
          for tail in braces(suffix):
            out.append(prefix + item + tail)
            if len(out) > MAX_EXPANDED:
              raise TooMany(f"{text} makes more than {MAX_EXPANDED:,} paths")
        return out
    i += 1
  return [text]

def expand_sources(paths):
  """The sources with their braces expanded (in order, each once); TooMany if there would be too many"""
  out = []
  for p in paths:
    out += braces(p)
    if len(out) > MAX_EXPANDED:
      raise TooMany(f"the sources make more than {MAX_EXPANDED:,} paths")
  return list(dict.fromkeys(out))

def sources(transfer):
  """The sources of a transfer, expanded (braces): each a path or a pattern"""
  return expand_sources(transfer.source.get("paths", []))

def is_pattern(path):
  """A source with *, ? or [ in it: its matches are copied"""
  return any(c in (path or "") for c in "*?[")

def marked(paths):
  """The sources as the snippet takes them: patterns marked"""
  return [GLOB_MARK + p if is_pattern(p) else p for p in paths]
MIN_PROGRESS = (3, 1, 0) # --info=progress2 and --outbuf (older rsync: only the statistics at the end)

def version_of(text):
  """(3, 2, 7) from `rsync --version` (None if it is not rsync's)"""
  m = re.search(r"rsync\s+version\s+v?(\d+)\.(\d+)(?:\.(\d+))?", text or "")
  return (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)) if m else None

def version_text(version):
  return ".".join(map(str, version)) if version else "?"

def options(opts=None, version=(3, 2, 0), dry_run=False):
  """The options of a run (opts: the transfer's options; version: of the rsync that runs it, the client)"""
  opts = opts or {}
  out = ["-rlpt", f"--partial-dir={PARTIAL_DIR}", "--no-h", "--timeout=600"]
  if dry_run:
    out += ["-n", "--stats"]
  elif version is None or tuple(version) >= MIN_PROGRESS:
    out += ["--info=progress2,stats2,name1", "--outbuf=N"]
  else:
    out += ["--stats", "-v"]
  if opts.get("checksum"):
    out.append("--checksum")
  if opts.get("compress"):
    out.append("--compress")
  try:
    limit = float(opts.get("bwlimit") or 0)
  except (TypeError, ValueError):
    limit = 0
  if limit > 0:
    out.append(f"--bwlimit={max(1, int(limit * 1024))}") # (MB/s; rsync takes KiB/s)
  return out

# (rsync 3.5.2 on: "1,048,576B  3%  113,295B/s", the bytes and a rate without a unit labelled B)
PROGRESS = re.compile(r"^\s*(\d[\d,.']*)B?\s+(\d{1,3})%\s+([\d.,']+\s*[kKMGTP]?i?B/s)\s+(\d+):(\d\d):(\d\d)"
                      r"(?:\s+\(xfr#(\d+),\s*(?:to-chk|ir-chk|to-check)=(\d+)/(\d+)\))?")
UNITS = {"": 1, "k": 1024, "K": 1024, "M": 1024**2, "G": 1024**3, "T": 1024**4, "P": 1024**5}

def rate_of(text):
  """Bytes per second from rsync's "20.88MB/s", or rsync 3.5.2's "113,295B/s" (a whole number with thousands separators)"""
  m = re.match(r"([\d.,']+)\s*([kKMGTP]?)i?B/s", (text or "").strip())
  if not m:
    return 0.0
  if not m.group(2) and re.fullmatch(r"\d{1,3}([,.']\d{3})+", m.group(1)):
    return float(re.sub(r"[,.']", "", m.group(1)))
  try:
    return float(m.group(1).replace(",", ".")) * UNITS[m.group(2)]
  except ValueError:
    return 0.0

def parse_progress(line):
  """A line of --info=progress2: {bytes, percent, rate (B/s), eta (s), xfr, left, checked} (None if it is not one)"""
  m = PROGRESS.match(line or "")
  if not m:
    return None
  out = {"bytes": int(re.sub(r"[,.']", "", m.group(1))), "percent": int(m.group(2)), "rate": rate_of(m.group(3)),
         "eta": int(m.group(4)) * 3600 + int(m.group(5)) * 60 + int(m.group(6))}
  if m.group(7):
    out.update(xfr=int(m.group(7)), left=int(m.group(8)), checked=int(m.group(9)))
  return out

STATS = {
  "files":        r"Number of files:\s*([\d,.]+)",
  "transferred":  r"Number of regular files transferred:\s*([\d,.]+)",
  "total_size":   r"Total file size:\s*([\d,.]+)",
  "to_transfer":  r"Total transferred file size:\s*([\d,.]+)",
  "literal":      r"Literal data:\s*([\d,.]+)",
  "sent":         r"Total bytes sent:\s*([\d,.]+)",
  "received":     r"Total bytes received:\s*([\d,.]+)",
  "created":      r"Number of created files:\s*([\d,.]+)",
}

def parse_stats(text):
  """rsync's --stats: {files, transferred, total_size, to_transfer, literal, sent, received, created} (those there)"""
  out = {}
  for key, pattern in STATS.items():
    m = re.search(pattern, text or "")
    if m:
      out[key] = int(re.sub(r"[,.]", "", m.group(1)))
  return out

ERROR = re.compile(r"^(rsync(:| error| warning)|.*\b(Permission denied|No such file or directory|failed:|"
                   r"No space left|Disk quota exceeded|Read-only file system)\b)")

class Output:
  """What rsync writes, fed as it comes (bytes or text): its progress, the file it copies now, the errors, the
  statistics at the end. Progress lines end with \\r, the others with \\n."""
  MAX_ERRORS = 200

  def __init__(self):
    self.buffer = ""
    self.progress = {}   # the last progress line (parse_progress)
    self.current = ""    # the file named last
    self.files = 0       # names seen (files and directories it updated)
    self.errors = []
    self.error_count = 0
    self.stats_lines = []
    self.in_stats = False
    self.other = []      # (lines it did not know: kept for the log)

  def feed(self, data):
    if isinstance(data, bytes):
      data = data.decode(errors="replace")
    self.buffer += data
    *lines, self.buffer = re.split(r"[\r\n]", self.buffer)
    for line in lines:
      self.line(line)

  def close(self):
    if self.buffer:
      self.line(self.buffer)
      self.buffer = ""

  def line(self, line):
    if not line.strip():
      return
    p = parse_progress(line)
    if p is not None:
      self.progress = p
      return
    text = line.rstrip()
    if text.startswith("Number of files:") or text.startswith("sent ") and " received " in text:
      self.in_stats = True
    if self.in_stats or text.startswith("total size is "):
      self.stats_lines.append(text)
      return
    if ERROR.match(text):
      self.error_count += 1
      if len(self.errors) < self.MAX_ERRORS:
        self.errors.append(text)
      return
    if text in ("sending incremental file list", "receiving incremental file list", "building file list ... done",
                "sending file list", "created directory"):
      return
    if text.startswith(("created directory ", "skipping ", "delta-transmission ")):
      self.other.append(text)
      return
    self.current = text
    self.files += 1

  @property
  def stats(self):
    return parse_stats("\n".join(self.stats_lines))

# rsync's exit codes: what the run came to (paused: it was stopped on purpose; others: as rsync says)
EXIT = {0: "done", 23: "done-errors", 24: "done", 20: "stopped", 30: "timeout", 35: "timeout", 12: "broken",
        255: "broken", 10: "broken", 5: "broken", 1: "failed", 2: "failed", 3: "failed", 11: "failed", 13: "failed"}
EXIT_TEXT = {0: "", 1: "syntax or usage error", 2: "protocol incompatibility", 3: "errors selecting input/output files",
             5: "error starting the client-server protocol", 10: "error in the socket I/O", 11: "error in file I/O",
             12: "error in the rsync protocol data stream (the connection broke, or a login script printed text)",
             13: "errors with program diagnostics", 20: "stopped by a signal", 23: "some files could not be copied",
             24: "some source files vanished during the run", 30: "timeout in sending or receiving data",
             35: "timeout waiting for the daemon", 127: "rsync was not found", 255: "the SSH connection failed"}

def outcome(code, stopped=False):
  """(state, words) of a run that ended with code: stopped on purpose (pause): paused"""
  if stopped and code != 0:
    return "paused", "paused"
  kind = EXIT.get(code, "failed")
  words = EXIT_TEXT.get(code, f"rsync ended with {code}")
  if kind in ("done", "done-errors"):
    return kind, words
  return "failed", f"rsync ended with {code}: {words}" if code is not None else "the run ended without a result"

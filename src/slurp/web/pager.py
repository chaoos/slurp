"""The file window in a browser (the TUI's FileScreen, ui/screens/files.py), in a subtab of the tab's: a file, or a text
that is not one (sacct's fields, a step's, a command's output: run again by its refresher), read only.

A large file is never read whole (slurp/files.py): a window of it (WINDOW at most) is shown, read on in parts (CHUNK)
when one scrolls near its ends, the far end trimmed, numbered from its first line (counted on the cluster when it
starts mid-file). Top, Bottom, Go to (a line, a %), Search with Next and Previous (in the text shown, then in the rest
of the file on the cluster), Follow (each second what was written), Reload, Download; a text: Run again, Watch. A click
on a path in it opens it (web/files.py). Its remote work runs in workers with the tab's connection, following and
watching only while it is shown (its subtab and its tab).

The text in the page: web/pagertext.py (only the lines in sight are drawn; the text goes in pieces, as this copy of it
changes: self.lines is what the browser has)."""

import os

from . import pull, theme, viewbox
from .. import files
from ..cluster import remote
from ..cluster.paths import resolve_path, word_at
from ..jobnodes import clean
from ..state import TAIL_BYTES
from . import files as web_files
from .away import away
from .help import help_button
from .toast import toast
from .busy import busy_click

WATCH_EVERY = 5 # seconds between the runs of a watched text (the TUI's w)
# the status' words where the TUI names its keys (a draft, for Roman's OK)
HINTS = {"window": "scrolling reads on; Top / Bottom: start / end, Go to: a line or %", "not following": "not following",
         "rerun": ""}


# (a browser counts a character beyond U+FFFF, an emoji, as two)
def units(text):
  return len(text.encode("utf-16-le", "surrogatepass")) // 2

def column(line, unit):
  """The column of a line that is so many of the browser's units after its start"""
  return len(line.encode("utf-16-le", "surrogatepass")[:2 * max(unit, 0)].decode("utf-16-le", "ignore"))


class Pager:
  """A file or a text, as one browser shows it"""

  def __init__(self, panel, box, path, text=None, refresher=None, asks="", says="", title=None, crumbs=(), bases=(), env=None, follow=False,
               at_end=None):
    from nicegui import ui
    from .pagertext import PagerText
    from .workers import PageScheduler
    self.panel, self.outer, self.path, self.text, self.refresher = panel, box, path, text, refresher
    self.asks, self.says = asks, says # (what the refresher runs, when it is asked about before a pull runs it again; said then: pulled())
    self.crumbs = [*crumbs, title or (os.path.basename(path) if path else "")]
    # (relative paths in it: from the given bases, a file's also from its directory, as the TUI's)
    self.bases = list(dict.fromkeys([*bases, os.path.dirname(path)])) if path else list(bases)
    self.env = env
    self.following = follow and path is not None
    self.from_top = not (self.following or at_end) # (a file opens at its top; a log (at_end) and a followed one at its end)
    self.watching = False
    self.chunks = []       # the parts of the file shown: [start, end, lines, whether its first line is written anew in it (a progress
                           # bar)], in order, each but the last up to a line end
    self.first_line = 1    # the number of the first line shown (None: not known yet, being counted)
    self.reading = False   # a part is being read
    self.polling = False
    self.decoder = None    # (for what follows the end shown: a character may be split between two reads)
    self.file_size = None  # as last read
    self.lines = [""]      # the text shown, as the browser has it
    self.seq = 0           # (the pieces sent: near an end is read on only for a browser that has them all)
    self.since = 0         # (…and the one since which its rows are these, and the place that was asked for is shown)
    self.where = "top"     # where the browser was last told to show (for a browser that asks for the text again)
    self.asked = 0         # (the places one asked for: what is read for an earlier one is not shown any more)
    self.going = None      # (the one that is being read: [it, what is looked for from there, pressed meanwhile: find's arguments])
    self.searching = None  # the rest of the file is searched: (the word, forward, from where)
    self.pressed = None    # (what is looked for once the browser has said which rows are in sight: find's arguments)
    self.stale = False     # (the file is being read, for the first time or again: that is shown wherever one goes meanwhile)
    self.mark = None       # (row, col, len) of the match shown (len 0: the line gone to)
    self.view = (0, 0)     # the rows in sight
    self.at_top = self.at_end = False # (…whether the first one, the last one is one of them…
    self.heard = 0         # …as the browser said it, which had this piece last)
    with box:
      with ui.column().classes(f"w-full gap-1 {viewbox.FILL}") as self.box:
        self.head = ui.label("").classes("text-weight-bold slurp-line").style("word-break: break-all")
        self.state = ui.label("").classes("text-grey-7 slurp-line")
        with ui.row().classes("items-center gap-2 w-full slurp-bar"): # (three groups: each a line on a phone)
          with ui.element("div").classes("slurp-group"):
            ui.button("Top", on_click=self.top).props("no-caps dense flat").tooltip("the start (of the file: read when it is not shown)")
            ui.button("Bottom", on_click=self.bottom).props("no-caps dense flat").tooltip("the end (of the file: read when it is not shown)")
            if path is not None:
              self.goto_field = ui.input(placeholder="a line (12000) or a place (50%)").props("dense clearable").classes("w-56")
              self.goto_field.on("keydown.enter", self.goto)
              ui.button("Go to", on_click=self.goto).props("no-caps dense flat") \
                .tooltip("go to a line number (12000), or a place in the file (50%)")
          with ui.element("div").classes("slurp-group"):
            self.search_field = ui.input(placeholder="search").props("dense clearable").classes("w-56")
            self.search_field.on("keydown.enter", lambda: self.find(True))
            ui.button("Next", on_click=lambda: self.find(True)).props("no-caps dense flat") \
              .tooltip("the next match: in the text shown, then in the rest of the file")
            ui.button("Previous", on_click=lambda: self.find(False)).props("no-caps dense flat") \
              .tooltip("the match before: in the text shown, then in the rest of the file")
          ui.space().classes("slurp-wide")
          with ui.element("div").classes("slurp-group" if path is not None or refresher is not None else "slurp-group slurp-lone"): # (its ? alone)
            if path is not None:
              self.follow_button = ui.button("", on_click=self.toggle_follow).props("no-caps dense flat") \
                .tooltip("show what is written to the file as it comes (each second)")
              reload = ui.button("Reload", icon=theme.icon("reload"), on_click=self.reload).props("no-caps dense flat").tooltip("read the file again")
              pull.reloads(reload, self.pulled, lambda: self.scheduler.running("load"))
              ui.button("Download", on_click=busy_click(lambda: web_files.download(self.panel, self.path))).props("no-caps dense flat") \
                .tooltip("the file to this computer")
            elif refresher is not None:
              again = ui.button("Run again", icon=theme.icon("reload"), on_click=self.reload).props("no-caps dense flat").tooltip("run it again")
              pull.reloads(again, self.pulled, lambda: self.scheduler.running("rerun"))
              self.watch_button = ui.button("Watch", on_click=self.toggle_watch).props("no-caps dense flat") \
                .tooltip(f"run it again every {WATCH_EVERY} s")
            help_button("FileScreen") # (a text's too: the terminal shows it in the same window)
        self.area = PagerText().classes(f"w-full {viewbox.GROW}").style("height: 70dvh; border: 1px solid var(--s-line); border-radius: 4px")
        self.area.on("ready", self.ready)
        self.area.on("view", self.viewed)
        self.area.on("word", self.word_clicked)
        ui.timer(1.0, self.poll) # (in its box: they end with the subtab)
        self.watch_timer = ui.timer(WATCH_EVERY, self.watched, active=False)
    self.scheduler = PageScheduler(panel.view.client, self.box)
    self.show_follow()
    self.load()

  # (where the text shown is in the file)
  @property
  def start_pos(self):
    return self.chunks[0][0] if self.chunks else 0

  @property
  def file_pos(self):
    return self.chunks[-1][1] if self.chunks else 0

  @property
  def truncated(self): # (not from the file's start)
    return self.start_pos > 0

  @property
  def head_only(self): # (not up to the file's end)
    return bool(self.chunks) and self.file_size is not None and self.file_pos < self.file_size

  @property
  def whole(self):
    return not self.truncated and not self.head_only

  def shown(self):
    """Its subtab and its tab are shown in this browser"""
    return not self.box.is_deleted and self.outer.visible and self.panel.box.visible

  def connection(self):
    return web_files.connection(self.panel)

  def work(self, work, done, group, name=""):
    if group in ("count-lines", "search-file"): # (a newer one replaces it: each may read GBs on the cluster)
      self.scheduler.cancel_group(group)
    remote.in_background(self.scheduler, work, done, group=group, name=name or group, connection=self.connection())

  def update_status(self):
    head, parts = files.pager_status(self.path, self.file_size, self.decoder is not None, self.first_line, len(self.lines),
                                     self.start_pos, self.file_pos, self.whole, self.reading or self.searching is not None,
                                     self.following, self.refresher, self.watching, HINTS)
    self.head.text = head
    self.head.visible = bool(head)
    self.state.text = " · ".join(parts)
    self.state.visible = bool(parts)

  # ---- the text in the browser (each change of self.lines goes as a piece)
  def ready(self):
    """The browser made the text's element (or made it again): all of it"""
    self.seq += 1
    self.area.load("\n".join(self.lines), self.first_line, self.seq, self.where)

  def send_all(self, where):
    self.brought(where)
    self.area.load("\n".join(self.lines), self.first_line, self.seq, where)

  def show(self, where):
    self.elsewhere()
    self.brought(where)
    self.area.show(where, self.seq)
    self.update_status()

  def elsewhere(self):
    """One goes to another place: what is read for the one before is not shown any more, and a search ends (it may read GBs on the cluster)"""
    self.asked += 1
    if self.going: # (not wanted any more, a line in a huge file: what is written meanwhile is read all the same)
      self.going, self.reading = None, False
    self.pressed = None
    if self.searching:
      self.searching = None
      self.scheduler.cancel_group("search-file")

  def at(self, row, col=0, length=0):
    """Where to show a row (centred; a match marked, len 0: the line)"""
    self.mark, line = (row, col, length), self.lines[row]
    return {"row": row, "col": units(line[:col]), "len": units(line[col:col + length])}

  def brought(self, where):
    """The browser is told to show it: where one reads is known before it says so (Next, pressed at once, goes on from there; which rows are
    in sight at the start or the end is not, find)"""
    self.where = where
    self.seq += 1
    self.since = self.seq
    if where != "keep":
      row = where["row"] if isinstance(where, dict) else len(self.lines) - 1 if where == "end" else 0
      self.view, self.at_top, self.at_end = (row, row), False, where == "end"

  # ---- loading
  def load(self, rerun=False):
    """Show the text, or read the file (its start or its end, as it opens) in the background"""
    if self.path is None:
      self.lines = clean(self.text or "").split("\n")
      self.mark = None
      self.send_all("keep" if rerun else "top")
      self.update_status()
      return
    self.stale = True
    self.jump("top" if self.from_top and not self.following else "end")

  def jump(self, where, value=None, select="", own=False):
    """Show the part of the file at: "top", "end", "offset" (a byte), "line" (a number), "percent"; the line there
    centred (select: a term to mark in it; own: nobody asked for it, it is for who is at the end, and still is then)"""
    place = where, value, select
    if self.going and self.going[0] == place and not self.stale: # (pressed again: it is on its way, and does not start over)
      self.going[1] = None
      return
    going = [place, None]
    if not own:
      self.elsewhere()
      self.going = going
    path, asked, stale = self.path, self.asked, self.stale
    def read():
      try:
        return files.part_at(path, where, value)
      except OSError as e:
        return None, 0, 0, f"cannot read {path}: {e}\n".encode(), None
    def got(result):
      match = None
      if going is self.going:
        self.going, match = None, going[1]
      self.reading = self.going is not None
      if result is not None and (asked == self.asked or (stale and self.stale)) and (self.at_end or not own):
        self.show_part(where, *result, select=select)
      else:
        self.not_shown(failed=result is None)
      if match and self.chunks: # (else it cannot be read)
        self.find(*match)
    self.reading = True
    self.work(read, got, "load", f"reading {path}")
    self.update_status()

  def show_part(self, where, size, start, end, data, at, select="", first=None):
    """(first: the number of its first line; None: not known, 0: being counted already)"""
    self.file_size = size if where != "end" or size is None else end # (its size may be ahead of what can be read, on a network disk)
    self.decoder = files.Decoder()
    self.mark, self.stale = None, False
    if size is None: # (unreadable: what went wrong; nothing is above it, so a finger pulls it: web/pull.py)
      self.chunks, self.first_line = [], 1
      self.lines = data.decode().split("\n")
      self.send_all("top")
      self.update_status()
      return
    text = self.decoder.decode(data)
    self.chunks = [[start, end, data.count(b"\n"), files.rewrites(text)]]
    self.first_line = 1 if start == 0 else first or None
    self.lines = clean(text).split("\n")
    if start > 0 and first is None:
      self.count_lines()
    if where == "top":
      shown = "top"
    elif where == "end" and at is None:
      shown = "end"
    else:
      row = min(data[:max(0, (at or 0) - start)].count(b"\n"), len(self.lines) - 1)
      col = self.lines[row].lower().find(select.lower()) if select else -1
      shown = self.at(row, col, len(select)) if col >= 0 else self.at(row)
    self.send_all(shown)
    self.update_status()

  def count_lines(self):
    """The number of the first line shown, counted on the cluster (in the background) when it is not known"""
    start, path = self.start_pos, self.path
    def counted(n):
      if n is None:
        return
      if start != self.start_pos: # (read on meanwhile: counted again for the start now, unless it is known by then)
        if self.first_line is None and self.start_pos > 0:
          self.count_lines()
        return
      self.first_line = n + 1
      self.area.number(self.first_line)
      self.update_status()
    self.work(lambda: files.lines_before(path, start), counted, "count-lines", "counting the lines")

  # ---- reading on: past the ends of the part shown
  def viewed(self, e):
    """Where one reads (the browser says so as one scrolls, and after each piece)"""
    args = e.args if isinstance(e.args, dict) else {}
    gen, top, bottom = args.get("gen"), args.get("top"), args.get("bottom")
    if not all(isinstance(n, int) for n in (gen, top, bottom)) or gen < self.since: # (said before other rows were shown)
      return
    self.view, self.at_top, self.at_end, self.heard = (top, bottom), args.get("at_top") is True, args.get("at_end") is True, gen
    if self.pressed:
      pressed, self.pressed = self.pressed, None
      self.find(*pressed)
    self.read_on()

  def read_on(self):
    """Near the top of what is shown: the part before it; near its end: the part after it"""
    if self.path is None or self.reading or not self.chunks or self.file_size is None:
      return
    if self.at_top and self.at_end and self.file_pos - self.start_pos + files.CHUNK > files.WINDOW:
      return # (all of it is in sight, a progress bar that is megabytes long: no more is read by itself)
    if self.start_pos > 0 and self.at_top:
      self.read_before()
    elif self.head_only and self.at_end and self.heard == self.seq: # (not of a browser that does not have the latest piece yet: it says again)
      self.read_after()

  def not_shown(self, failed=False):
    """What was read, or looked for, brings nothing to show: one may have come to an edge of what is shown meanwhile, and the browser says
    that only once (failed: it is not tried again at once)"""
    self.update_status()
    if not failed:
      self.read_on()

  def read_before(self):
    end, path = self.start_pos, self.path
    def got(result):
      self.reading = self.going is not None
      if result is None or end != self.start_pos:
        self.not_shown(failed=result is None)
        return
      start, _end, data = result
      text, anew = files.part_before(data, self.chunks[0][3])
      parts = text.split("\n")
      added = len(parts) - 1
      self.lines = parts[:-1] + [parts[-1] + self.lines[0]] + self.lines[1:]
      self.chunks.insert(0, [start, end, data.count(b"\n"), anew])
      if start == 0:
        self.first_line = 1
      elif self.first_line is not None:
        self.first_line -= added
      self.moved(added)
      self.seq += 1
      self.area.prepend(text, self.first_line, self.seq)
      self.trim(keep="top")
      self.update_status()
    self.reading = True
    # (up to the part shown, whole: not cut at its last line end, which a line longer than a part has not)
    self.work(lambda: files.read_part(path, max(0, end - files.CHUNK), end, end), got, "read-on", "reading on")
    self.update_status()

  def read_after(self):
    start, path, size = self.file_pos, self.path, self.file_size
    def got(result):
      self.reading = self.going is not None
      if result is None or start != self.file_pos:
        self.not_shown(failed=result is None)
        return
      _start, end, data = result
      if not data: # (its end: it was cut meanwhile, or its size was ahead)
        self.file_size = start
        self.not_shown()
        return
      anew = self.append_text(data)
      self.chunks.append([start, end, data.count(b"\n"), anew])
      self.trim(keep="bottom")
      self.update_status()
    self.reading = True
    # (from where the text shown ends, also within a line)
    self.work(lambda: files.read_part(path, start, min(size, start + files.CHUNK), size, align=False), got, "read-on", "reading on")
    self.update_status()

  def append_text(self, data, follow=False):
    """What follows the text shown: its last line goes on, or is written anew (a progress bar) -> whether it is"""
    text = self.decoder.decode(data)
    anew, text = files.rewrites(text), clean(text)
    parts = text.split("\n")
    self.lines[-1] = parts[0] if anew else self.lines[-1] + parts[0]
    self.lines.extend(parts[1:])
    self.seq += 1
    self.area.append(text, self.seq, follow, anew)
    return anew

  def moved(self, rows):
    """The rows shown moved by rows (lines came before them, or went): the match and the view with them"""
    self.at_top = False
    if self.mark is not None:
      self.mark = (self.mark[0] + rows, *self.mark[1:]) if self.mark[0] + rows >= 0 else None
    self.view, self.since = (max(0, self.view[0] + rows), max(0, self.view[1] + rows)), self.seq + 1 # (the piece that says so to the browser)

  def trim(self, keep):
    """More than WINDOW shown: the parts farthest from where one reads go (keep: "top" or "bottom", the end that was read on. One may
    have gone to the other one since)"""
    while files.too_long(self.chunks, self.lines):
      top, bottom = self.view
      rows = len(self.lines) - self.chunks[-1][2] # (where the last part begins)
      first, last = top <= self.chunks[0][2] + 1, self.at_end or bottom >= rows # (one is in that part)
      if first and bottom >= rows - 2 and self.file_pos - self.start_pos <= 2 * files.WINDOW:
        break # (lines of 100 kB: both are in sight. The one that goes would be read again at once, then the other one, for ever)
      if first != last:
        keep = "top" if first else "bottom"
      if keep == "bottom": # (the first part goes; the view stays on the same text)
        if self.file_pos - self.chunks[1][0] < files.CHUNK: # (…unless hardly anything would be left: it has grown long, append)
          break
        rows = self.chunks.pop(0)[2]
        self.lines = self.lines[rows:]
        if self.first_line is not None:
          self.first_line += rows
        self.moved(-rows)
        self.seq += 1
        self.area.drop_top(rows, self.first_line, self.seq)
      else: # (the last part goes: what follows the end shown is read again when needed)
        self.chunks.pop()
        rows = sum(c[2] for c in self.chunks)
        self.lines = self.lines[:rows] + [""]
        if self.mark is not None and self.mark[0] > rows:
          self.mark = None
        self.decoder = files.Decoder()
        self.seq += 1
        self.area.keep_rows(rows, self.seq)

  # ---- following
  def poll(self):
    """Each second, while followed and shown: what was written to the file since (when its end is shown)"""
    if not self.following or not self.shown() or away(self.box.client) or not web_files.ready(self.panel):
      return
    if self.polling or self.reading or self.decoder is None or self.head_only:
      return
    self.polling, pos, path, at_end = True, self.file_pos, self.path, self.at_end
    def read():
      data, last, between = b"", None, None
      try:
        size = remote.fs_getsize(path)
        if at_end and size > pos + TAIL_BYTES: # (more than one read brings, a phone was locked: the end, as it opens)
          last = files.part_at(path, "end")
          between = files.lines_before(path, last[1], since=pos) if last[1] >= pos else None
        elif size > pos:
          data = remote.fs_read(path, pos, TAIL_BYTES)
      except (OSError, EOFError): # (the connection lost meanwhile: the next poll)
        return pos, None, b""
      return pos, size, data, last, between
    def got(result):
      self.polling = False
      if result is not None:
        self.append(*result)
    self.work(read, got, "poll", f"following {path}")

  def append(self, pos, size, data, last=None, between=None):
    """What was written after pos; or the file's last part, and how many lines lie between pos and it"""
    if size is None or pos != self.file_pos or self.decoder is None: # (unreadable, read again meanwhile)
      return
    if not self.chunks: # (it could not be read when it was loaded again)
      if data or last: # (it can now)
        self.load()
      return
    if last:
      if self.at_end: # (else one has scrolled up meanwhile, and stays there)
        known = self.first_line is not None and between is not None
        self.show_part("end", *last, first=self.first_line + sum(c[2] for c in self.chunks) + between if known
                       else 0 if self.scheduler.running("count-lines") else None)
      return
    if len(data) >= TAIL_BYTES and size > pos + len(data) and self.at_end and not self.going:
      self.jump("end", own=True) # (one went to its end while this was read, and more than one read brings came: the end, as it opens)
      return
    self.file_size = size if size < pos or len(data) >= TAIL_BYTES else pos + len(data) # (less than its size said: that is its end)
    if size < pos: # (truncated or replaced)
      self.load()
      return
    if not data:
      self.update_status()
      return
    part, whole = self.chunks[-1], self.decoder.whole # (whole: the text shown ends with a line's end)
    full, more = part[1] - part[0] >= files.CHUNK, pos + len(data) < self.file_size # (more: than one read brings)
    if more or (full and not whole): # (up to a line's end, where another part can begin)
      data = data[:data.rfind(b"\n") + 1] or data
    if not more: # (…the line begun after it comes with the next look)
      self.file_size = pos + len(data)
    anew = self.append_text(data, follow=True)
    if whole and full: # (a new part: the parts before can go when it all gets too long)
      self.chunks.append([pos, pos + len(data), data.count(b"\n"), anew])
    else:
      part[1:] = part[1] + len(data), part[2] + data.count(b"\n"), part[3] or (anew and not part[2])
    self.trim(keep="bottom")
    self.update_status()

  def toggle_follow(self):
    self.following = not self.following
    self.show_follow()
    if self.following and self.head_only: # (the end is read, then followed)
      self.from_top = False
      self.jump("end")
    elif self.following:
      self.bottom() # (first: what has come since is read as for who is at its end)
      self.poll()
    self.update_status()

  def show_follow(self):
    if self.path is not None:
      self.follow_button.text = "Stop following" if self.following else "Follow"

  # ---- moving in it
  def top(self):
    if self.path and (self.truncated or self.stale or not self.chunks): # (the file's start is not shown, or it could not be read: read it)
      self.jump("top")
      return
    self.mark = None
    self.show("top")

  def bottom(self):
    if self.path and (self.head_only or self.stale or not self.chunks): # (the file's end is not shown, or it could not be read: read it)
      self.from_top = False
      self.jump("end")
      return
    self.mark = None
    self.show("end")

  def goto(self):
    text = (self.goto_field.value or "").strip().replace(",", "").replace("_", "")
    try:
      if text.endswith("%"):
        self.jump("percent", float(text[:-1]))
        return
      line = int(text)
    except ValueError:
      toast("a line number (12000) or a place in the file (50%)", type="warning")
      return
    first = self.first_line
    read = self.chunks or self.path is None # (else it says why the file could not be read: it is read again)
    if read and first is not None and first <= line < first + len(self.lines) and not self.stale: # (shown already)
      self.show(self.at(line - first))
    else:
      self.jump("line", max(1, line))

  def reload(self):
    if self.refresher:
      self.rerun()
    elif web_files.reachable(self.panel):
      self.load()

  async def pulled(self):
    """Pulled down (web/pull.py): Reload, but a file whose start is in sight, and not all of it, stays there: one is flung to
    the top of a log, and one more time (a log opens at its end). A command that may do something is asked about first"""
    top, bottom = self.view
    if self.path is not None and self.start_pos == 0 and top == 0 and bottom < len(self.lines) - 1:
      if web_files.reachable(self.panel):
        self.stale = True
        self.jump("top")
      return
    if self.asks:
      from .scriptview import confirm
      if not await confirm("Run it again?", self.asks, "Run again", color="primary"):
        return
      toast(self.says) # (the arrow has gone with the question)
    self.reload()

  # ---- searching
  def find(self, forward, raw=None):
    """The next (previous) match: in the text shown, then (a large file) in the rest of the file, searched on the
    cluster; the whole file shown: around (raw: the word, None: the one in the field)"""
    raw = raw or self.search_field.value or ""
    if not raw:
      return
    _where, at, word = self.going[0] if self.going else (None, None, "")
    if word: # (a match is on its way. Pressed again: that one; the other way, or for another word: from what is shown)
      if word == raw and forward == (at >= self.start_pos):
        return
      self.elsewhere()
    if self.path and not self.chunks and not self.going: # (it could not be read)
      self.load()
    if self.going: # (one waits for another place: from there, once it is shown)
      self.going[1] = forward, raw
      return
    if self.where == ("end" if forward else "top") and self.heard < self.since: # (from the first row in sight there, or the last one: once
      self.pressed = forward, raw                                              # the browser has said which it is)
      return
    term = raw.lower()
    top, bottom = self.view
    if self.mark is not None and top <= self.mark[0] <= bottom: # (from the match shown)
      row, col = (self.mark[0], self.mark[1] + self.mark[2]) if forward else self.mark[:2]
    else: # (from what is in sight)
      row = min(top if forward else bottom, len(self.lines) - 1)
      col = 0 if forward else len(self.lines[row])
    around = self.path is None or self.whole
    found = files.find_in(self.lines.__getitem__, len(self.lines), row, col, term, forward, around)
    if found is not None:
      self.show(self.at(found[0], found[1], len(term)))
      return
    if around or (forward and not self.head_only) or (not forward and not self.truncated):
      toast(f"'{raw}' not found" + ("" if around else " " + ("below" if forward else "above")), type="warning")
      return
    path, offset = self.path, self.file_pos if forward else self.start_pos
    searching = raw, forward, offset
    if searching == self.searching and self.scheduler.running("search-file"): # (pressed again: it goes on, and does not start over)
      return
    if not web_files.reachable(self.panel):
      return
    def found_in_file(result):
      if self.searching is not searching: # (one is elsewhere meanwhile)
        return
      self.searching = None
      if result and result[0] is not None:
        self.jump("offset", result[0], select=raw)
        return
      if result: # (None: it failed, which is said already)
        toast(f"'{raw}' not found {'below' if forward else 'above'} (in the rest of the file)", type="warning")
      self.not_shown()
    self.searching = searching
    toast(f"searching the rest of the file for '{raw}' …", timeout=3000)
    self.work(lambda: (files.grep_offset(path, raw, offset, forward),), found_in_file, "search-file", "searching the file")
    self.update_status()

  # ---- a text run again
  def toggle_watch(self):
    self.watching = not self.watching
    self.watch_timer.active = self.watching
    self.watch_button.text = "Stop watching" if self.watching else "Watch"
    self.update_status()

  def watched(self):
    if (self.shown() and not away(self.box.client) and web_files.ready(self.panel)
        and not self.scheduler.running("rerun")): # (a run that takes longer: the next one after it; none while the tab
      # does not answer, or the page is away)
      self.rerun()

  def rerun(self):
    refresher = self.refresher
    def done(result):
      if result is not None:
        self.text = result[0]
        self.load(rerun=True)
    self.scheduler.cancel_group("rerun")
    self.work(lambda: (refresher(),), done, "rerun", "running it again")

  # ---- a click on a path in it
  def word_clicked(self, e):
    """A click on a word that names an existing file or directory: it opens (looked up in the background)"""
    args = e.args if isinstance(e.args, dict) else {}
    line, col = args.get("line"), args.get("col")
    if not isinstance(line, str) or not isinstance(col, int):
      return
    col = column(line, col)
    word = word_at(line, col) or word_at(line, col - 1) # (also just behind the end of a word)
    if word:
      open_resolved(self.panel, word, self.crumbs, self.bases, self.env)


def open_resolved(panel, word, crumbs, bases, env, quiet=True):
  """Open the file or directory a word of a text names (looked up in the background, with the tab's connection)"""
  if not web_files.reachable(panel):
    return
  def find():
    path = resolve_path(word, bases, env)
    if not path and not quiet:
      remote.fs_kind(word) # (OSError: it is not known, the cluster gives no answer)
    return path or ""
  def opened(path):
    if path:
      web_files.open_path(panel, path, crumbs=crumbs, bases=bases, env=env)
    elif path is not None and not quiet:
      toast(f"no existing file or directory named {word}", type="warning")
  remote.in_background(web_files.scheduler(panel), find, opened, group="resolve",
                       name=f"looking up {word}", connection=web_files.connection(panel))

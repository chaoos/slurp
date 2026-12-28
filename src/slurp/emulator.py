"""pyte's screen and its parser, with what other terminals do and pyte does not: for slurp's own terminal (ui/terminal.py) and
the session holder's copy of the user's (links/holder.py)"""
import copy
import logging
import unicodedata
from itertools import groupby

import pyte
from pyte.control import BEL, CAN, ESC
from pyte.modes import DECAWM
from pyte.screens import wcwidth

log = logging.getLogger("slurp")


def pieces(text):
  """What takes one column a letter in one piece, every other character by itself"""
  if text.isascii() and text.isprintable():
    return [text]
  return [piece for narrow, run in groupby(text, lambda c: wcwidth(c) == 1) for piece in (["".join(run)] if narrow else run)]


class Screen(pyte.Screen):

  def reset(self):
    """ESC c (reset, as one types it after a program that died): the screen of a full-screen one is left too"""
    super().reset()
    self.saved, self.savepoints = None, [] # (the normal screen, while the other one is shown; the cursor that a program saved)

  def set_mode(self, *modes, private=False):
    """Not 132 columns, which GNU screen takes back as it starts and as it ends: other terminals pass over that, pyte emptied the screen"""
    super().set_mode(*(m for m in modes if not (private and m == 3)), private=private)

  def reset_mode(self, *modes, private=False):
    super().reset_mode(*(m for m in modes if not (private and m == 3)), private=private)

  def draw(self, data):
    """A wide letter goes when one of its two cells is written over (a backspace, as the terminal itself echoes it, is a blank
    over the second one); with one column left it goes to the next line. A character without a width goes on the letter before
    it: a mark, a vowel sign (Thai, Hindi), a part of a syllable (Korean, in the names of a Mac's files); others are passed over
    (there is one in \u26a0\ufe0f, and between the parts of many a smiley). pyte left out all that follows one"""
    for part in pieces(data):
      width, line, x = wcwidth(part[0]), self.buffer[self.cursor.y], self.cursor.x
      if width < 1:
        x -= 2 if x > 1 and line[x - 1].data == "" else 1
        if x >= 0 and unicodedata.category(part)[0] in "LM" and not "\ufe00" <= part <= "\ufe0f":
          line[x] = line[x]._replace(data=unicodedata.normalize("NFC", line[x].data + part))
        continue
      if width == 2 and x == self.columns - 1 and DECAWM in self.mode:
        self.draw(" ")
        line, x = self.buffer[self.cursor.y], self.cursor.x
      if 0 < x < self.columns and line[x].data == "" and line[x - 1].data and wcwidth(line[x - 1].data[0]) == 2: # (its second cell)
        line[x - 1] = line[x - 1]._replace(data=" ")
      super().draw(part)
      line, x = self.buffer[self.cursor.y], self.cursor.x
      if x < self.columns and line[x].data == "":
        line[x] = line[x]._replace(data=" ")

  def resize(self, lines=None, columns=None):
    """With less room the lines below the cursor go first, then those at the top (into the history), and the cursor goes with its
    line, as does one that a program saved (above the screen, perhaps). With more room those of the history come back. A line keeps what is
    beyond the edge: it is there again once the window is wider, but in a full-screen program, which takes the new columns for blank. pyte
    takes the lines at the top, also with blank ones below, and leaves the cursor in its row: below the screen; it cuts the lines, and
    leaves the tab stops where they were in its first width"""
    lines, columns = lines or self.lines, columns or self.columns
    if (lines, columns) == (self.lines, self.columns):
      return
    self.margins = None
    if lines < self.lines:
      y, up = self.cursor.y, max(self.cursor.y + 1 - lines, 0)
      self.cursor.y = self.lines - 1
      for _ in range(up):
        self.index()
      self.cursor.y = y - up
      for row in range(lines, self.lines):
        self.buffer.pop(row, None)
      for s in self.savepoints:
        s.cursor.y -= up
    elif lines > self.lines and self.cursor.y == self.lines - 1: # (nothing is below it)
      self.take_back(lines - self.lines)
    self.tabstops = {t for t in self.tabstops if t < columns} | set(range((self.columns + 7) // 8 * 8, columns, 8))
    edge = columns - (columns < self.columns) # (of a line that is full the cursor is one further)
    self.lines, self.columns = lines, columns
    if self.saved is not None:
      for line in self.buffer.values():
        self.cut(line)
    elif self.cursor.x > edge: # (what is written next would come into the middle of it)
      self.cut(self.buffer[self.cursor.y])
    self.cursor.x = min(self.cursor.x, edge)
    self.dirty.update(range(lines))

  def cut(self, line):
    """What is beyond the edge goes: a program changes the end of the line"""
    for x in [x for x in line if x >= self.columns]:
      del line[x]

  def carriage_return(self):
    if self.cursor.x == self.columns: # (what was drawn reached the edge: it goes on below)
      self.cut(self.buffer[self.cursor.y])
    super().carriage_return()

  def erase_in_line(self, how=0, private=False):
    super().erase_in_line(how, private)
    if how != 1:
      self.cut(self.buffer[self.cursor.y])

  def insert_characters(self, count=None):
    super().insert_characters(count)
    self.cut(self.buffer[self.cursor.y])

  def delete_characters(self, count=None):
    self.cut(self.buffer[self.cursor.y]) # (first: pyte would take it in)
    super().delete_characters(count)

  def set_margins(self, top=None, bottom=None):
    """A number that is left out is the first or the last line: pyte kept the one that was there, and ESC[;r took no region back (fff ends so).
    The cursor goes to the top; what is no region changes nothing"""
    top, bottom = top or 1, min(bottom or self.lines, self.lines)
    if top < bottom:
      self.margins = None
      if bottom - top + 1 < self.lines:
        super().set_margins(top, bottom)
      self.cursor_position()

  def cursor_up(self, count=None):
    """The region that a program scrolls in holds the cursor only once it is in it: pyte moved one above it down into it (one below it up,
    with the next line)"""
    top = self.margins.top if self.margins and self.cursor.y >= self.margins.top else 0
    self.cursor.y = max(self.cursor.y - (count or 1), top)

  def cursor_down(self, count=None):
    bottom = self.margins.bottom if self.margins and self.cursor.y <= self.margins.bottom else self.lines - 1
    self.cursor.y = min(self.cursor.y + (count or 1), bottom)

  def delete_lines(self, count=None):
    for y in range(self.lines):
      self.buffer[y] # (a blank line is there now: pyte left the old one where one came up that nothing was written in yet)
    super().delete_lines(count)

  def scroll_up(self, count=None, *more, private=False):
    """ESC[nS: the lines of the region that a program scrolls in go up, none of them into the history; the cursor stays (tmux and htop move
    several lines so)"""
    if not private:
      self.scroll(pyte.Screen.index, count, -1)

  def scroll_down(self, count=None, *more, private=False):
    if not private and not more: # (with more numbers it is about the mouse)
      self.scroll(pyte.Screen.reverse_index, count, 0)

  def scroll(self, step, count, edge):
    y, self.cursor.y = self.cursor.y, (self.margins or (0, self.lines - 1))[edge]
    for _ in range(min(count or 1, self.lines)):
      step(self)
    self.cursor.y = y

  def repeat(self, count=None, *more, private=False):
    """ESC[nb: the letter before the cursor again, so many times (no more than the screen holds: a file that is no text says anything)"""
    line, x = self.buffer[self.cursor.y], self.cursor.x - 1
    if x >= 0:
      self.draw((line[x].data or line[x - 1].data) * min(count or 1, self.columns * self.lines))

  def take_back(self, count):
    """Up to so many lines of the history come back above those of the screen (ui/terminal.py: the holder's copy has none)"""

  def save_cursor(self):
    self.savepoints.clear() # (one place, as in other terminals; pyte has a stack of them)
    super().save_cursor()

  def restore_cursor(self):
    """To where it was saved, as often as a program asks (tput sc, then tput rc again and again): pyte forgets the place, and goes to the
    top the next time. And it moves the cursor into the region that scrolls: apt, whose bar is below that one, wrote over the line before"""
    margins, self.margins = self.margins, None
    saved = [s._replace(cursor=copy.copy(s.cursor)) for s in self.savepoints]
    hidden = self.cursor.hidden # (not saved with it, in other terminals)
    super().restore_cursor()
    self.margins, self.savepoints, self.cursor.hidden = margins, saved, hidden

  def save_ansi(self, *how, **private):
    """ESC[s, as ESC 7; with a number it is about something else"""
    if not any(how) and not private:
      self.save_cursor()

  def restore_ansi(self, *how, **private):
    """ESC[u, as ESC 8"""
    if not any(how) and not private:
      self.restore_cursor()

  def put_away(self):
    """The normal screen, as a full-screen program starts, for put_back (the other one has a saved cursor of its own)"""
    saved = {y: dict(line) for y, line in self.buffer.items()}, (self.cursor.x, self.cursor.y), (self.lines, self.columns), self.savepoints, self.cursor.attrs
    self.savepoints = []
    self.erase_in_display(2)
    return saved

  def put_back(self, saved):
    """The normal screen, once a full-screen program ends (self.saved, None now): it had another size then, perhaps. What is written next has
    the colours from before it: vim leaves those of its scheme"""
    lines, columns = self.lines, self.columns
    buffer, (self.cursor.x, self.cursor.y), (self.lines, self.columns), self.savepoints, self.cursor.attrs = saved
    self.buffer.clear()
    for row, line in buffer.items():
      self.buffer[row].update(line)
    self.resize(lines, columns)
    self.dirty.update(range(lines))

  @property
  def display(self):
    """The lines as text (pyte's raises where half a wide letter is left, by a program that deletes one cell of it)"""
    return ["".join(self.buffer[y][x].data for x in range(self.columns)) for y in range(self.lines)]


MARKS = "!\"#%&'()*+,-./:<=>" # in a sequence that begins with ESC[: pyte took them for its end, and drew what follows (but a >, which it
                                 # left out: vim's ESC[>4;2m, which is about its keys, underlined)

class Stream(pyte.ByteStream):
  csi = pyte.ByteStream.csi | {"s": "save_ansi", "u": "restore_ansi", "S": "scroll_up", "T": "scroll_down", "b": "repeat"}
  charset = "" # ("(" or ")": the next letter says what is drawn for the letters that follow)
  escaped = string = False # (an ESC came last; what comes is a string that is passed over)
  sequence = 0 # (what comes is a sequence that began with ESC[: 1; one with a mark, which is passed over: 2)
  asks = False # (it may be ESC[>c: which terminal is this?)

  def _send_to_parser(self, data):
    """A sequence that pyte raises at is passed over (vim 9.1 asks ESC[?4m as it starts, Midnight Commander sends ESC[?1001r):
    what was read with it, all that follows, was lost. So is a string between ESC P, X, ^ or _ and ESC \\ (vim's questions about
    keys): pyte drew it, now it takes it for a title of a kind it does not know. Any other sequence ends it too: one that never
    ends, in a file that is no text, would take all that comes after it. And so is a sequence with a mark (ESC[!p of GNU screen), or
    one that another cuts off"""
    escaped, self.escaped = self.escaped, data == ESC
    try:
      if self.charset: # (ESC ( 0: lines for the letters j to x, as programs draw them in a shell without UTF-8; pyte leaves that out)
        self.listener.define_charset(data, mode=self.charset)
      self.charset = data if escaped and data in "()" else ""
      if escaped:
        self.sequence = int(data == "[")
      elif self.sequence:
        if data == ESC or data in MARKS and self.sequence == 1:
          super()._send_to_parser(CAN) # (its parser is at rest again)
          self.sequence, self.asks = 2 * (data != ESC), True
        ends = "@" <= data <= "~"
        if self.sequence == 2 and data >= " ":
          self.sequence, self.asks = 2 * (not ends), self.asks and data in ">0c"
          if ends and self.asks:
            self.listener.write_process_input("\x1b[>0;100;0c") # (Emacs waits 2 s for one as it starts; ESC[?6c, pyte's answer to
                                                                # ESC[c, was no answer to tmux, which typed it into the shell)
          return ends
        if ends:
          self.sequence = 0
      if self.string and (escaped or data == BEL):
        self.string = False
        if escaped and data != "\\":
          super()._send_to_parser("\\")
          super()._send_to_parser(ESC)
      if escaped and data in "PX^_":
        super()._send_to_parser("]")
        data, self.string = "9", True
      return super()._send_to_parser(data) and self.sequence < 2
    except Exception as e:
      log.debug(f"a control sequence that pyte does not know: {type(e).__name__}")
      return self._taking_plain_text # (its parser has begun anew)

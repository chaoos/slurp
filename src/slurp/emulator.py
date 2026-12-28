"""pyte's screen and its parser, with what other terminals do and pyte does not: for slurp's own terminal (ui/terminal.py) and
the session holder's copy of the user's (links/holder.py)"""
import logging
import unicodedata
from itertools import groupby

import pyte
from pyte.control import BEL, ESC
from pyte.modes import DECAWM
from pyte.screens import wcwidth

log = logging.getLogger("slurp")


def pieces(text):
  """What takes one column a letter in one piece, every other character by itself"""
  if text.isascii() and text.isprintable():
    return [text]
  return [piece for narrow, run in groupby(text, lambda c: wcwidth(c) == 1) for piece in (["".join(run)] if narrow else run)]


class Screen(pyte.Screen):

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

  @property
  def display(self):
    """The lines as text (pyte's raises where half a wide letter is left, by a program that deletes one cell of it)"""
    return ["".join(self.buffer[y][x].data for x in range(self.columns)) for y in range(self.lines)]


class Stream(pyte.ByteStream):
  escaped = string = False # (an ESC came last; what comes is a string that is passed over)

  def _send_to_parser(self, data):
    """A sequence that pyte raises at is passed over (vim 9.1 asks ESC[?4m as it starts, Midnight Commander sends ESC[?1001r):
    what was read with it, all that follows, was lost. So is a string between ESC P, X, ^ or _ and ESC \\ (vim's questions about
    keys): pyte drew it, now it takes it for a title of a kind it does not know. Any other sequence ends it too: one that never
    ends, in a file that is no text, would take all that comes after it"""
    escaped, self.escaped = self.escaped, data == ESC
    try:
      if self.string and (escaped or data == BEL):
        self.string = False
        if escaped and data != "\\":
          super()._send_to_parser("\\")
          super()._send_to_parser(ESC)
      if escaped and data in "PX^_":
        super()._send_to_parser("]")
        data, self.string = "9", True
      return super()._send_to_parser(data)
    except Exception as e:
      log.debug(f"a control sequence that pyte does not know: {type(e).__name__}")
      return self._taking_plain_text # (its parser has begun anew)

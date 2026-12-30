"""What slurp's terminal says in a notification is text: words in brackets, as they are in logs, stay in it"""
import asyncio

import pytest
from textual.widgets._toast import Toast

from slurp.ui.app import Slurp
from slurp.ui.screens.files import FileScreen, open_path


def said_after(does, text, monkeypatch, tmp_path):
  """Whether text is a row of what slurp's terminal says once does(app, pilot, until) is done, and all of these rows"""
  monkeypatch.setenv("HOME", str(tmp_path)); monkeypatch.setenv("PATH", "/usr/bin:/bin")
  for var in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME"):
    monkeypatch.setenv(var, str(tmp_path / var.lower()))
  async def main():
    app = Slurp()
    async with app.run_test(size=(120, 40), notifications=True) as pilot: # (else the tests of the terminal draw none)
      async def until(cond, t=10):
        for _ in range(int(t / 0.05)):
          if cond():
            return True
          await pilot.pause(0.05)
        return False
      def drawn():
        return ["".join(seg.text for seg in w.render_line(y)).strip() for w in app.screen.query(Toast) for y in range(w.size.height)]
      await until(lambda: app.main is not None and app.cluster.loader is None)
      await does(app, pilot, until)
      return await until(lambda: text in drawn(), 5), drawn()
  return asyncio.run(main())


@pytest.mark.parametrize("word", ["[100%]", "[error]", "[/scratch/run1]", "[/]"])
def test_a_search_for_a_word_in_brackets(check, monkeypatch, tmp_path, word):
  """(Textual took it for its markup: the message was without it, and "[/…]", a closing tag of nothing, ended slurp)"""
  log = tmp_path / "run.log"
  log.write_text("".join(f"step {i}\n" for i in range(1, 41)))
  async def search(app, pilot, until):
    open_path(app, ["Local"], str(log))
    await until(lambda: isinstance(app.screen, FileScreen) and app.screen.file_size is not None and not app.screen.reading)
    await pilot.press("slash"); await pilot.pause()
    app.screen.query_one("#search").value = word
    await pilot.press("enter")
  check("the message names the word as it was typed", *said_after(search, f"'{word}' not found", monkeypatch, tmp_path))


def test_ctrl_c(check, monkeypatch, tmp_path):
  """What Textual says then has its markup in it: that is not shown"""
  async def press(app, pilot, until):
    await pilot.press("ctrl+c")
  check("how one quits, in Textual's words", *said_after(press, "Press ctrl+q to quit the app", monkeypatch, tmp_path))

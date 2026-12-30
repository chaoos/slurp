"""What slurp's terminal says in a notification is text: words in brackets, as they are in logs, stay in it"""
import asyncio

import pytest
from textual.widgets._toast import Toast

from slurp.ui.app import Slurp
from slurp.ui.screens.files import FileScreen, open_path


@pytest.mark.parametrize("word", ["[100%]", "[error]", "[/scratch/run1]", "[/]"])
def test_a_search_for_a_word_in_brackets(check, monkeypatch, tmp_path, word):
  """(Textual took it for its markup: the message was without it, and "[/…]", a closing tag of nothing, ended slurp. The
  tests of the terminal draw no notifications unless they are asked to)"""
  monkeypatch.setenv("HOME", str(tmp_path)); monkeypatch.setenv("PATH", "/usr/bin:/bin")
  for var in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME"):
    monkeypatch.setenv(var, str(tmp_path / var.lower()))
  log = tmp_path / "run.log"
  log.write_text("".join(f"step {i}\n" for i in range(1, 41)))
  async def main():
    app = Slurp()
    async with app.run_test(size=(120, 40), notifications=True) as pilot:
      async def until(cond, t=10):
        for _ in range(int(t / 0.05)):
          if cond():
            return True
          await pilot.pause(0.05)
        return False
      await until(lambda: app.main is not None and app.cluster.loader is None)
      open_path(app, ["Local"], str(log))
      await until(lambda: isinstance(app.screen, FileScreen) and app.screen.file_size is not None and not app.screen.reading)
      await pilot.press("slash"); await pilot.pause()
      app.screen.query_one("#search").value = word
      await pilot.press("enter")
      def drawn():
        return ["".join(seg.text for seg in w.render_line(y)).strip() for w in app.screen.query(Toast) for y in range(w.size.height)]
      check("the message names the word as it was typed", await until(lambda: f"'{word}' not found" in drawn(), 5), drawn())
  asyncio.run(main())

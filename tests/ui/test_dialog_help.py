"""The ? of a dialog (ui/screens/help.py: add_help_button): its key, also where a field for a number has the keyboard, and a click on it"""
import asyncio

from textual.widgets import TextArea

from test_web_core_stage4_b import scratch # noqa: F401
from test_web_core_tabs import until


def test_the_key_and_the_click(check):
  from slurp.ui.app import Slurp
  from slurp.ui.screens.dialogs import RunArrayScreen
  from slurp.ui.screens.help import ViewHelpScreen
  async def main():
    app = Slurp()
    async with app.run_test(size=(120, 50)) as pilot:
      await pilot.pause(0.3)
      app.push_screen(RunArrayScreen("4711", ["sbatch", "--array=0-9", "job.sh"], {}, [0, 9]))
      await pilot.pause(0.3)
      dialog, field = app.screen, app.focused
      async def explained(name):
        """The help is open; Esc: the dialog is as it was"""
        await pilot.pause(0.3)
        there = isinstance(app.screen, ViewHelpScreen)
        await pilot.press("escape")
        await pilot.pause(0.2)
        check(name, there and app.screen is dialog and app.focused is field and field.value == "0", (there, app.screen, app.focused))
      check("(the window opens with the keyboard in a field for a number)", field.id == "array-start" and field.type == "integer", field)
      await pilot.press("question_mark")
      await explained("the ? key there opens the help")
      await pilot.click(".help-corner")
      await explained("a click on the ?: too, and the field keeps the keyboard")
      command = dialog.query_one("#array-command", TextArea).focus()
      before = command.text
      await pilot.press("question_mark")
      await pilot.pause(0.2)
      check("in a text ? is typed", app.screen is dialog and command.text.count("?") == before.count("?") + 1, command.text)
  asyncio.run(main())


def test_the_key_in_a_view(check, scratch): # noqa: F811
  """Old files in scratch: a field for the days, one for a directory"""
  from slurp.ui.app import Slurp
  from slurp.ui.screens.help import ViewHelpScreen
  from slurp.ui.screens.storage import ScratchScreen
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      await until(pilot, lambda: app.main is not None)
      app.action_scratch()
      await until(pilot, lambda: isinstance(app.screen, ScratchScreen) and app.screen.search is not None)
      view = app.screen
      days, directory = (view.query_one(name) for name in ("#scratch-days", "#scratch-dir"))
      days.focus()
      before = days.value
      await pilot.press("question_mark")
      check("in the field for the days it opens the help", await until(pilot, lambda: isinstance(app.screen, ViewHelpScreen)) and days.value == before, days.value)
      await pilot.press("escape")
      await until(pilot, lambda: app.screen is view)
      directory.focus()
      await pilot.press("question_mark")
      check("in the one for a directory it is typed", await until(pilot, lambda: directory.value.endswith("?")) and app.screen is view, directory.value)
  asyncio.run(main())

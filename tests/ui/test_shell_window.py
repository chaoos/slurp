"""A shell in its subtab while slurp's window changes: its terminal is as large as what is seen of it (it was told two rows and columns
more, those of the subtab's border: its last lines, the prompt with them, were not seen until another subtab was shown), and a view
that is scrolled back, and what is selected in it, stay on their lines"""
import asyncio

from slurp.ui.app import Slurp
from slurp.ui.terminal import TerminalSession, TerminalView


def test_a_shell_as_the_window_changes(check):
  async def main():
    app = Slurp()
    async with app.run_test(size=(100, 24)) as pilot:
      await pilot.pause(0.3)
      app.open_shell(["sh", "-c", "seq 1 40; printf 'prompt '; exec cat"], "sh", via=None)
      async def until(cond):
        for _ in range(100):
          if cond():
            return True
          await pilot.pause(0.05)
      view = lambda: next(iter(app.screen.query(TerminalView)))
      vt = lambda: view().session.vt
      assert await until(lambda: app.screen.query(TerminalView) and view().session and vt() is not None and "prompt" in "".join(vt().display))
      seen = lambda: ["".join(s.text for s in view().render_line(y)).rstrip() for y in range(view().size.height)]
      for size in ((100, 16), (80, 30), (100, 12)):
        await pilot.resize_terminal(*size)
        ok = await until(lambda: (vt().columns, vt().lines) == tuple(view().size))
        check(f"{size}: as large as what is seen of it", ok, ((vt().columns, vt().lines), view().size))
        check("…the prompt is in sight", "prompt" in seen(), seen()[-3:])
      view().scroll_by(20)
      await pilot.pause(0.1)
      first, top = view().row_at(0), seen()[0].split()[0] # (beside it: how far it is scrolled back)
      view().selection = ((first + 1, 0), (first + 2, 5))
      selected = view().selected_text()
      for size in ((100, 24), (100, 14), (100, 20)):
        await pilot.resize_terminal(*size)
        await until(lambda: (vt().columns, vt().lines) == tuple(view().size))
        await pilot.pause(0.1)
        check(f"{size}, scrolled back: what is selected stays on its lines", view().selected_text() == selected and "\n" in selected, (selected, view().selected_text()))
        check("…and so does what is in sight", seen()[0].split()[0] == top and top.isdigit(), (top, seen()[0]))
      view().session.terminate()
  asyncio.run(main())


def test_a_pane_beside_a_shell(check, monkeypatch):
  """A login in the pane while a shell's subtab is open: it was told the size that the pane has beside the job list, and beside a
  shell two rows and columns less were seen of it (a border as the subtab's shell has it)"""
  monkeypatch.setattr(Slurp, "login_visible", lambda self, c: c.login_terminal is not None)
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 24)) as pilot:
      await pilot.pause(0.3)
      async def until(cond):
        for _ in range(100):
          if cond():
            return True
          await pilot.pause(0.05)
      views = lambda: [v for v in app.screen.query(TerminalView) if v.session is not None and v.session.vt is not None]
      sizes = lambda: [((v.session.vt.columns, v.session.vt.lines), tuple(v.size)) for v in views()]
      login = app.cluster.login_terminal = app.shell = TerminalSession(app, ["cat"], "login")
      app.shell_changed()
      check("the login is in the pane", await until(lambda: [v.session for v in views()] == [login]), views())
      app.open_shell(["cat"], "sh", via=None)
      check("…a shell in a subtab beside it", await until(lambda: len(views()) == 2 and login in [v.session for v in views()]), views())
      await pilot.pause(0.3)
      check("…both are as large as what is seen of them", all(told == seen for told, seen in sizes()), sizes())
      await pilot.resize_terminal(140, 18)
      await until(lambda: all(told == seen for told, seen in sizes()))
      await pilot.pause(0.3)
      check("…in a lower window too", all(told == seen for told, seen in sizes()), sizes())
      for v in views():
        v.session.terminate()
      app.cluster.login_terminal = app.shell = None
  asyncio.run(main())

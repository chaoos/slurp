"""The file window (FilePickScreen): Reload (the button, r) lists the directory shown again (also with a directory
highlighted: not that one): a new file is there, one gone is not, the cursor stays on its entry"""
import asyncio

from slurp.ui.app import Slurp
from slurp.ui.screens.files import FilePickScreen


async def until(pilot, cond, t=8):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await pilot.pause(0.05)
  return False


def test_reload(check, tmp_path):
  (tmp_path / "a.log").write_text("a")
  (tmp_path / "b.log").write_text("b")
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None)
      picker = FilePickScreen("Choose a file", str(tmp_path / "b.log"), local=True)
      app.push_screen(picker)
      names = lambda: {e["name"] for e in picker.entries}
      async def reload():
        # (a button takes no click while it shows the last one, 0.2 s by a timer: on a slow runner that timer came
        # late, and the click after r was lost)
        button = picker.query_one("#fp-reload")
        await until(pilot, lambda: not button.has_class("-active"))
        await pilot.click("#fp-reload")
      ok = await until(pilot, lambda: names() == {"a.log", "b.log"} and (picker.current() or {}).get("name") == "b.log")
      check("listed, the cursor on the file", ok, (names(), picker.current()))
      check("…a Reload button", picker.query_one("#fp-reload").display)
      (tmp_path / "c.log").write_text("c")
      (tmp_path / "a.log").unlink()
      await reload()
      ok = await until(pilot, lambda: names() == {"b.log", "c.log"})
      check("Reload: the new file there, the one gone not", ok, names())
      check("…the cursor still on its file", (picker.current() or {}).get("name") == "b.log", picker.current())
      (tmp_path / "d.log").write_text("d")
      picker.query_one("#fp-list").focus()
      await pilot.press("r")
      ok = await until(pilot, lambda: "d.log" in names())
      check("r: the same", ok, names())
      (tmp_path / "sub").mkdir()
      (tmp_path / "sub" / "inner.log").write_text("i")
      await reload()
      ok = await until(pilot, lambda: "sub" in names())
      check("a new directory: there", ok, names())
      table = picker.query_one("#fp-list")
      table.move_cursor(row=table.get_row_index("sub")); await pilot.pause(0.1)
      check("…a directory highlighted", (picker.current() or {}).get("name") == "sub", picker.current())
      (tmp_path / "e.log").write_text("e")
      await reload()
      ok = await until(pilot, lambda: "e.log" in names())
      check("Reload with a directory highlighted: the directory shown again, not the highlighted one; the cursor stays on it",
            ok and picker.path == str(tmp_path) and (picker.current() or {}).get("name") == "sub", (picker.path, names(), picker.current()))
  asyncio.run(main())

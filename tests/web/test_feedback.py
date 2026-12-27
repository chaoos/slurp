"""The web UI's feedback (web/toast.py, web/busy.py, web/theme.py, web/pages.py): every notification is a toast of
one look (none goes to ui.notify by itself); a clicked control shows it waits and takes no second click, until the
change shows; the page has the theme's tokens and the pill for a lost connection; the config is read again only when
it changed."""
import asyncio
import json
import pathlib
import re

import pytest

pytest.importorskip("nicegui")

from slurp import config  # noqa: E402
from slurp.web import busy, pages, theme, toast  # noqa: E402


def test_toasts_one_look(check):
  quiet = toast.options()
  check("a toast: at the bottom right, quiet, an icon of its kind, 4 s", quiet["position"] == "bottom-right" and quiet["timeout"] == 4000
        and "slurp-toast-info" in quiet["classes"] and quiet["icon"] == "info", quiet)
  check("…a warning: its icon, not Quasar's yellow", toast.options("warning")["icon"] == "warning" and "type" not in toast.options("warning"))
  error = toast.options("negative", timeout=3000, caption="daint")
  check("…an error: red, stays at least 9 s, with its caption", "slurp-toast-negative" in error["classes"] and error["timeout"] == 9000
        and error["caption"] == "daint", error)
  check("…where its caller says (the links' dialogs: bottom left)", toast.options(position="bottom-left")["position"] == "bottom-left")
  web = pathlib.Path(toast.__file__).parent
  direct = [p.name for p in web.glob("*.py") if p.name != "toast.py" and re.search(r"\bui\.notify\(", p.read_text())]
  check("no view calls ui.notify by itself (toast does)", direct == [], direct)

def test_the_page_has_the_theme_and_the_pill(check):
  check("tokens for light and dark", ".body--light" in theme.CSS and ".body--dark" in theme.CSS and "--s-accent: #2f5fd0" in theme.CSS)
  check("the accent is Quasar's primary, the grounds of dark mode the tokens'", theme.colors() == {"primary": "#2f5fd0", "dark": "#1f1f22", "dark_page": "#161618"})
  check("the pill: shown while the socket is down, the page dimmed, NiceGUI's own popup hidden",
        "body.slurp-down #slurp-down" in theme.CSS and "body.slurp-down #app" in theme.CSS and "#popup" in theme.CSS)
  script = pages.GONE_SCRIPT
  check("…the page's script says it and its return", json.dumps(pages.DOWN) in script and json.dumps(pages.BACK) in script
        and "slurp-down" in script and "Quasar.Notify.create" in script)

def test_a_phones_page_has_its_own_script(check, core):
  """A page left open on a phone comes back by itself (test_web_phones.py: in a browser); one of a web link does not try:
  its link may be gone for good"""
  from test_pages import simulate
  async def scenario(user, server):
    page = lambda link: user.http_client.get("/", headers={"x-slurp-link": link} if link else {})
    phone, web, none = [(await page(link)).text for link in ("phone-3", "ab12", "")]
    check("a phone's page: it waits for slurp by itself, and says what to look at", json.dumps(pages.GONE_PHONE) in phone and json.dumps(pages.WAITS) in phone)
    app = ("/slurp.webmanifest", "/slurp-app-180.png", "/slurp-worker.js", 'name="theme-color"')
    check("... it is an app: its manifest, its icon, its service worker, the colour of the phone's bar", all(x in phone for x in app))
    check("a web link's, one without: nothing of that", not [x for x in (pages.GONE_PHONE, pages.WAITS, *app) if x in web + none])
  simulate(core, scenario)

def test_the_config_is_read_again_only_when_it_changed(check, tmp_path, monkeypatch):
  monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
  check("none: {}", config.load_config() == {})
  config.update_config(refresh_seconds=30)
  first = config.load_config()
  first["refresh_seconds"] = 5 # (a caller's own copy)
  check("read, and a copy of its own for each caller", config.load_config() == {"refresh_seconds": 30})
  reads = []
  real = open
  def counting(path, *a, **k):
    if str(path).endswith("config.json"):
      reads.append(path)
    return real(path, *a, **k)
  monkeypatch.setattr("builtins.open", counting)
  config.load_config()
  config.load_config()
  check("unchanged: not read again", reads == [], reads)
  monkeypatch.setattr("builtins.open", real)
  config.update_config(auto_refresh=False)
  check("changed: read again", config.load_config() == {"refresh_seconds": 30, "auto_refresh": False})
  pathlib.Path(config.config_path()).unlink()
  check("gone: {}", config.load_config() == {})

def test_a_busy_button(check, core):
  from test_pages import simulate
  async def scenario(user, server):
    from nicegui import ui
    await user.open("/")
    with user.client:
      button = ui.button("Go")
      other = ui.input("x")
      box = ui.element("div")
    runs, gate, shown = [], asyncio.Event(), {"done": False}
    async def press():
      async with busy.busy(button, other, fade=box, until=lambda: shown["done"]) as first:
        if not first:
          runs.append("refused")
          return
        runs.append("ran")
        await gate.wait()
    first = asyncio.ensure_future(press())
    await asyncio.sleep(0.05)
    check("while it waits: the button's spinner, the other control disabled, the part dimmed",
          "loading" in button.props and not other.enabled and "slurp-busy" in box.classes, (button.props, box.classes))
    await press()
    check("…a second click does nothing", runs == ["ran", "refused"], runs)
    gate.set()
    await asyncio.sleep(0.5)
    check("answered, the change not shown yet: still busy", "loading" in button.props and busy.is_busy(button))
    shown["done"] = True
    await asyncio.wait_for(first, 2)
    check("the change shown: as before", "loading" not in button.props and other.enabled and "slurp-busy" not in box.classes
          and not busy.is_busy(button))
    with user.client:
      off = ui.input("y")
    off.disable()
    async with busy.busy(off):
      pass
    check("a control disabled before stays so", not off.enabled)
    ok = await busy.settled(lambda: False, 0.3)
    check("until never true: it ends after settle seconds", ok is False)
  simulate(core, scenario)

def test_light_or_dark_in_the_web_ui(check, core, tmp_path, monkeypatch):
  from slurp import optionsview as OV
  monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
  shown = OV.values_of({"web_theme": "dark"})
  check("Options shows it", shown["web_theme"] == "dark")
  terminal = {k: v for k, v in shown.items() if k != "web_theme"} # (the terminal's dialog has no such field)
  changes, errors, _ = OV.validate(terminal, shown)
  check("the terminal's Save leaves it", "web_theme" not in changes and not errors, changes)
  changes, errors, _ = OV.validate({**shown, "web_theme": ""}, shown)
  check("a browser's Save: back to automatic", changes == {"web_theme": None}, changes)
  check("a choice as the page's dark mode", [theme.dark({}), theme.dark({"web_theme": "light"}), theme.dark({"web_theme": "dark"})] == [None, False, True])
  from test_pages import simulate
  async def scenario(user, server):
    from slurp.web import options
    await user.open("/")
    view = user.client.slurp_view
    check("a page: as the system at first", view.dark.value is None)
    config.update_config(web_theme="dark")
    with user.client:
      options.options_changed(view, {"keys": ["web_theme"], "by": "", "page": "other"})
    for _ in range(40):
      if view.dark.value is True:
        break
      await asyncio.sleep(0.05)
    check("saved by any view: the page follows at once", view.dark.value is True)
  simulate(core, scenario)

def test_a_busy_click(check, core):
  from test_pages import simulate
  async def scenario(user, server):
    from nicegui import ui

    from nicekit import emit
    await user.open("/")
    gate, runs, shown = asyncio.Event(), [], {"done": False}
    async def work():
      runs.append("ran")
      await gate.wait()
      return "answer"
    def at_once():
      runs.append("at once")
    with user.client:
      slow = ui.button("Slow", on_click=busy.busy_click(work, until=lambda value: value == "answer" and shown["done"]))
      quick = ui.button("Quick", on_click=busy.busy_click(at_once))
    emit(slow, "click", {})
    emit(slow, "click", {}) # (a double click)
    await asyncio.sleep(0.1)
    check("a coroutine: its button busy at once, a second click does nothing", runs == ["ran"] and "loading" in slow.props, (runs, slow.props))
    emit(quick, "click", {})
    check("what does its work at once: done at once, never busy", runs == ["ran", "at once"] and "loading" not in quick.props)
    gate.set()
    await asyncio.sleep(0.4)
    check("answered, the change not shown yet: still busy", "loading" in slow.props)
    shown["done"] = True
    for _ in range(20):
      if "loading" not in slow.props:
        break
      await asyncio.sleep(0.05)
    check("…shown: as before", "loading" not in slow.props and not busy.is_busy(slow))
  simulate(core, scenario)

def test_a_dialog_that_asks_first_opens_first(check, core):
  from test_pages import simulate
  async def scenario(user, server):
    from nicegui import ui
    await user.open("/")
    view = user.client.slurp_view
    def cards():
      return [e for e in user.client.elements.values() if "opening" in str(e.props.get("data-testid", ""))]
    async def quick():
      return "quick"
    with user.client:
      check("what answers at once: its dialog without a card in between", await busy.opening(view, quick()) == ("quick", False) and not cards())
      gate = asyncio.Event()
      async def slow():
        await gate.wait()
        return "slow"
      waiting = asyncio.ensure_future(busy.opening(view, slow()))
      await asyncio.sleep(0.4)
      check("what takes long: a card with a spinner meanwhile", len(cards()) == 1)
      gate.set()
      check("…answered: its result, the card gone", await asyncio.wait_for(waiting, 2) == ("slow", False) and not cards())
      gate = asyncio.Event()
      waiting = asyncio.ensure_future(busy.opening(view, slow()))
      await asyncio.sleep(0.4)
      dialog = next(e for e in user.client.elements.values() if isinstance(e, ui.dialog) and e.value)
      dialog.close() # (Esc, a click beside it)
      check("…the card closed: its dialog does not open", await asyncio.wait_for(waiting, 2) == (None, True) and not cards())
      gate.set()
  simulate(core, scenario)

def test_a_grid_draws_again_only_the_rows_that_changed(check, core):
  from test_pages import simulate
  async def scenario(user, server):
    from nicegui import ui

    from slurp.web.grid import RowGrid
    await user.open("/")
    with user.client:
      box = ui.grid(columns="auto 1fr")
    grid, drawn = RowGrid(box), []
    def draw(label, value):
      drawn.append(label)
      ui.label(label)
      ui.label(value)
    def texts():
      return [e.text for e in box.default_slot.children]
    grid.show([("a", "1"), ("b", "2"), ("c", "3")], draw)
    first = list(box.default_slot.children)
    check("drawn: label, value per row, in order", texts() == ["a", "1", "b", "2", "c", "3"] and drawn == ["a", "b", "c"], texts())
    drawn.clear()
    grid.show([("a", "1"), ("b", "two"), ("c", "3")], draw)
    after = list(box.default_slot.children)
    check("one row changed: only it is made again, in its place; the others stay as they are",
          texts() == ["a", "1", "b", "two", "c", "3"] and drawn == ["b"] and after[0] is first[0] and after[4] is first[4], (texts(), drawn))
    grid.show([("a", "1")], draw)
    check("another number of rows: all drawn again", texts() == ["a", "1"])
  simulate(core, scenario)

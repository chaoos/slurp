"""W where the web UI cannot run (nicegui not installed): it says once how to install it, and the web link opens the
terminal page; the Web dialog says that (this very screen, Take over), not the web UI's /terminal"""
import asyncio

from slurp.links import share as sh
from slurp.ui.app import Slurp
from slurp.ui.screens.links import LinkSetupScreen


async def until(pilot, cond, t=5):
  for _ in range(int(t / 0.05)):
    if cond():
      return True
    await pilot.pause(0.05)
  return False


def test_w_without_the_web_ui(check, monkeypatch):
  import slurp.links.holder as holder
  import slurp.web as web
  calls = []
  def fake(cmd, timeout=5, **kw):
    calls.append((cmd, kw))
    if cmd == "web_start":
      return {"port": 45678, "token": "tk42"}
    return {"ok": True}
  monkeypatch.setattr(web, "missing", lambda: 'the web UI needs the Python package nicegui (pip install "slurp-ui[web]")')
  monkeypatch.setattr(holder, "under_holder", lambda: True)
  monkeypatch.setattr(holder, "control", fake)
  async def main():
    app = Slurp()
    async with app.run_test(size=(140, 40)) as pilot:
      await until(pilot, lambda: app.main is not None)
      await pilot.press("W")
      ok = await until(pilot, lambda: isinstance(app.screen, LinkSetupScreen) and app.screen.query("#setup-web-intro"))
      notes = [n.message for n in app._notifications]
      check("W: the Web dialog, and how to install the web UI (the link opens the terminal page)",
            ok and any('pip install "slurp-ui[web]"' in m and "terminal page" in m for m in notes), notes)
      intro = str(app.screen.query_one("#setup-web-intro").render()) if ok else ""
      check("the dialog: the URL shows this same slurp, one view at a time (Take over); no web UI, no /terminal",
            "Take over" in intro and "web UI" not in intro and "/terminal" not in intro, intro)
      check("no web UI started or registered with the holder", not app.webui.running and not any(c == "web_app" for c, _ in calls), calls)
      await pilot.press("escape")
      await pilot.pause(0.3)
      await pilot.press("W")
      await until(pilot, lambda: isinstance(app.screen, LinkSetupScreen))
      told = [n.message for n in app._notifications if "pip install" in n.message]
      check("…said once, not at every W", len(told) == 1, told)
      await pilot.press("escape")
  asyncio.run(main())


def test_the_link_without_the_web_ui(check):
  link = sh.Link("web", "this slurp (test)", "Local", lambda: [], relay="ssh-j.com", uses=None, web_port=4567, web_token="t" * 24)
  link.relay_port = 2222
  without = sh.client_commands(link, web_ui=False)
  with_ui = sh.client_commands(link, web_ui=True)
  check("without the web UI: the URL opens the same slurp as here (Take over), no /terminal entry",
        not any("/terminal" in text for _, text, _ in without) and any("Take over" in note for _, _, note in without), without)
  check("with it: the URL opens the web UI, and the terminal page is at /terminal",
        any("web UI" in note for _, _, note in with_ui) and any(text.endswith("/terminal?token=" + "t" * 24) for _, text, _ in with_ui), with_ui)

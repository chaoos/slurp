"""The terminal's web link on the same machine (LinkSetupScreen, LinkScreen): the choice "same machine" (web links only),
no logins nor password, its intro and what it means; Create link makes it and opens its address in a browser on this
machine at once (linkview.open_here); its window has Open beside Copy, which opens it again; not opened: said."""
import asyncio

from textual.app import App
from textual.widgets import Button, RadioButton, Static

from slurp import linkview as LV
from slurp.links import share
from slurp.ui.screens.links import LinkScreen, LinkSetupScreen


class Host(App):
  def __init__(self, kind):
    super().__init__()
    self.kind, self.made = kind, []
    self.link_manager = share.ShareManager()

  def on_mount(self):
    self.push_screen(LinkSetupScreen(self.kind, "this slurp" if self.kind == "web" else "shell on x", "x", lambda: [],
                                     web=(8001, "T") if self.kind == "web" else None), self.made.append)

  def this_view(self, session):
    return False


def shown(screen, selector):
  return [w.display for w in screen.query(selector)]


def test_a_web_link_on_the_same_machine(check, monkeypatch):
  opened = []
  monkeypatch.setattr(LV, "open_here", lambda url: opened.append(url) or None)
  async def main():
    app = Host("web")
    async with app.run_test(size=(150, 60)) as pilot:
      await pilot.pause(0.2)
      screen = app.screen
      check("same machine: the first of a web link's relays", [b.id for b in screen.query("#setup-relays RadioButton")][0] == "setup-relay-local")
      screen.query_one("#setup-relay-local", RadioButton).value = True
      await pilot.pause(0.2)
      check("…no Logins, no Login with (the address is the key)", not any(shown(screen, ".setup-ssh-only")), shown(screen, ".setup-ssh-only"))
      box = str(screen.query_one("#setup-warning", Static).render())
      intro = str(screen.query_one("#setup-web-intro", Static).render())
      check("…what it means, its intro", box.startswith("Same machine:") and intro.startswith("This slurp in a browser on this very machine"), (box, intro))
      screen.query_one("#setup-create", Button).press()
      await pilot.pause(0.5)
      link = app.made[0] if app.made else None
      check("Create link: made, on localhost with the web view's port and token", link is not None and link.relay == "local"
            and link.url() == "http://localhost:8001/?token=T", link and link.url())
      check("…opened in a browser on this machine at once", opened == ["http://localhost:8001/?token=T"], opened)
      await pilot.pause(0.2)
      app.push_screen(LinkScreen(link))
      for _ in range(40): # (its commands come with its first refresh)
        await pilot.pause(0.1)
        buttons = list(app.screen.query(".lv-open").results(Button))
        if buttons:
          break
      check("its window: Open beside the address (no web UI here: the terminal page is what it opens)", [b.name for b in buttons] == ["command 0"], [b.name for b in buttons])
      buttons[0].press()
      await pilot.pause(0.5)
      check("…Open opens it again", opened == ["http://localhost:8001/?token=T"] * 2, opened)
      monkeypatch.setattr(LV, "open_here", lambda url: "no desktop on this machine: no display")
      buttons[0].press()
      await pilot.pause(0.5)
      said = [n.message for n in app._notifications]
      check("…not opened: said why, and where the address is", any(m.startswith("not opened in a browser here (no desktop on this machine: no display)") for m in said), said)
      app.link_manager.revoke(link)
      await pilot.pause(0.1)
  asyncio.run(main())


def test_a_shell_has_no_such_choice(check):
  async def main():
    app = Host("shell")
    async with app.run_test(size=(150, 60)) as pilot:
      await pilot.pause(0.2)
      check("a shell: no same machine", not app.screen.query("#setup-relay-local"))
  asyncio.run(main())

"""The machine slurp runs on is called so in the terminal too (decision 6 of M4: "this machine" and "here" read as the
browser's machine in a page, and the terminal says the same words): why the local tab has no drive, and what is said
when a page is opened with that machine's browser"""
import asyncio

from slurp import linkview as LV
from slurp.ui.app import Slurp
from slurp.ui.screens.links import DriveScreen


def test_the_machine_slurp_runs_on_in_the_terminals_words(check, monkeypatch):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      await pilot.pause(0.5)
      app.action_cluster_drive()
      for _ in range(100): # (mounted, not only pushed: closed before its Select had mounted, Textual raised NoMatches as
        # the Select's mount came after it was taken apart, at the test's end; CI)
        if isinstance(app.screen, DriveScreen) and any(s.is_mounted for s in app.screen.query("#drive-place")):
          break
        await pilot.pause(0.05)
      shown = isinstance(app.screen, DriveScreen)
      text = "\n".join(str(s.render()) for s in app.screen.query(".drive-text")) if shown else ""
      check("Map a directory on the local tab: why it has no drive, in the words the web UI says it in", shown and app.screen.local_reason == LV.LOCAL_TAB
            and "Not possible: this is the local tab: its files are already on the machine slurp runs on" in text and "already here" not in text, text)
      if shown:
        app.screen.dismiss(None)
        await pilot.pause(0.2)
      opened = []
      monkeypatch.setattr(app, "on_client", lambda: False)
      monkeypatch.setattr(app, "open_url", lambda url, **kw: opened.append(url))
      app.open_page("https://status.example.org")
      await pilot.pause(0.2)
      notes = [str(n.message) for n in app._notifications]
      check("a page opened without a browser showing slurp: with the browser of the machine slurp runs on", opened == ["https://status.example.org"]
            and any(n.startswith("opening https://status.example.org with the browser of the machine slurp runs on (none?") for n in notes)
            and not any("this machine's browser" in n for n in notes), notes)
  asyncio.run(main())

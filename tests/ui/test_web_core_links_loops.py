"""Create link of a web link changes the app's state on Textual's loop only (the sets of the web links being made and
of the pages with a setup open are walked and replaced by the app's tick: changed from NiceGUI's loop meanwhile, a
"Set changed size during iteration", or the entry lost with a set that was replaced)"""
import asyncio

import pytest

from slurp.links import share
from slurp.ui.app import Slurp
from test_web_core_links import DIRECT, web_runs

pytestmark = pytest.mark.skipif(share.asyncssh is None, reason="needs asyncssh")


def test_a_web_link_is_made_on_textuals_loop(check, monkeypatch):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await pilot.pause(0.5)
        local = app.clusters[0]
        core, pushed, server = web_runs(app, {"p1": "w1"})
        monkeypatch.setattr(core, "web_refusal", lambda can_link: "")
        inside, changes, during = [], [], []
        class Watched(set):
          def add(self, item):
            changes.append(("add", bool(inside)))
            super().add(item)
          def discard(self, item):
            changes.append(("discard", bool(inside)))
            super().discard(item)
        real_call, real_update = core.call, core.links_update
        async def call(fn, *args): # (what runs through it runs on Textual's loop)
          def marked(*a):
            inside.append(1)
            try:
              return fn(*a)
            finally:
              inside.pop()
          return await real_call(marked, *args)
        def update(*a, **kw): # (the app's tick replaces the set of the pages: watched again)
          real_update(*a, **kw)
          if not isinstance(app.web_setup_pages, Watched):
            app.web_setup_pages = Watched(app.web_setup_pages)
        core.call, core.links_update = call, update
        core.link_making, app.web_setup_pages = Watched(), Watched()
        def request(cmd, timeout=5, **kw):
          if cmd == "web_start":
            during.append((len(core.link_making), len(app.web_setup_pages)))
          return {"web_start": {"port": 8123, "token": "t"}, "web_link": {"token": "its-own"}, "web_unlink": {"ok": True}, "web_stop": {"ok": True}}.get(cmd)
        app.webui.request = request
        got = await core.link_create(local.uid, "web", {**DIRECT, "uses": 0}, by="w1")
        check("the link is made; while the holder was asked the web view was held", "link" in got and during == [(1, 1)], (got, during))
        check("held and let go: each change of the two sets on Textual's loop", sorted(changes) == [("add", True)] * 2 + [("discard", True)] * 2, changes)
        check("nothing is held after", not core.link_making and not app.web_setup_pages, (core.link_making, app.web_setup_pages))
        del changes[:], during[:]
        app.webui.request = lambda cmd, timeout=5, **kw: during.append(len(core.link_making)) if cmd == "web_start" else None
        got = await core.link_create(local.uid, "web", {**DIRECT, "uses": 0}, by="w1")
        check("a refused one (the holder does not answer): held meanwhile, let go, on Textual's loop too",
              "error" in got and during == [1] and sorted(changes) == [("add", True)] * 2 + [("discard", True)] * 2 and not core.link_making, (got, during, changes))
        del changes[:]
        got = await core.link_create(local.uid, "shell", DIRECT, by="w1")
        check("a shell link holds nothing", "link" in got and changes == [], (got, changes))
      finally:
        app.webui.server = None
        await app.link_manager.stopped()
  asyncio.run(main())

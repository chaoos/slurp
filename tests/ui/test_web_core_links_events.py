"""What the app does with the events of its links (ui/app.py: link_event), against the real app: the web tests' fake
says them in its own code (tests/web/fake_links.py), so the app's is tested here: a relay that is lost is said once per
loss; what a web link says goes to the terminal and to every browser, what a tab's link says to the terminal and to
the browsers that show its tab; and the terminal's connection window counts the pages of the web UI open through a web
link in its row."""
import asyncio

import pytest

from slurp import linkview as LV
from slurp.links import share
from slurp.ui.app import Slurp
from slurp.ui.screens.connection import ConnectionScreen
from test_web_core_links import notes, until, web_runs

pytestmark = pytest.mark.skipif(share.asyncssh is None, reason="needs asyncssh")


def links_of(app, local):
  """A shell link of the tab and a web link, in the manager without a server or a relay (ready: said so)"""
  shell = share.Link("shell", "shell on daint", local.name, lambda: ["true"], relay="ssh-j.com")
  web = share.Link("web", "this slurp on testhost", local.name, lambda: [], relay="ssh-j.com", web_port=8001, web_token="SECRET-TOKEN", uses=None)
  for link in (shell, web):
    link.relay_state, link.port = "ready", 40022
    app.link_manager.links.append(link)
  return shell, web


def test_a_relay_lost_is_said_once_per_loss(check):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await pilot.pause(0.5)
        local = app.clusters[0]
        core, pushed, server = web_runs(app)
        shell, web = links_of(app, local)
        lost = lambda link: [n for n in notes(app) if n.startswith(f"link {link.id} ({link.title}): relay lost: ")]  # noqa: E731
        heard = lambda topic: [d[1] for _, t, d in pushed if t == topic and "relay lost" in d[1]]  # noqa: E731
        for link, topic in ((shell, "notice"), (web, "link-notice")):
          link.relay_state = "broken"
          app.link_event("relay", link, None, "the tunnel ended")
          app.link_event("relay", link, None, "connection refused") # (its retries fail: the same loss)
          app.link_event("relay", link, None, "connection refused")
          await pilot.pause(0.2)
          check(f"a {link.kind} link's relay lost: said once in the terminal, however often its retries fail", lost(link) == [f"link {link.id} ({link.title}): relay lost: the tunnel ended"], lost(link))
          check(f"…and once to the browsers ({topic})", heard(topic) == [f"link {link.id} ({link.title}): relay lost: the tunnel ended"], heard(topic))
          link.relay_state = "ready"
          app.link_event("relay", link, None, "")
          await pilot.pause(0.1)
          check("…back: nothing said of that (the link's state shows it)", len(lost(link)) == 1 and link.warned is False, lost(link))
          link.relay_state = "broken"
          app.link_event("relay", link, None, "lost again")
          app.link_event("relay", link, None, "lost again")
          await pilot.pause(0.2)
          check("…lost again: said again, once", lost(link)[1:] == [f"link {link.id} ({link.title}): relay lost: lost again"] and len(heard(topic)) == 2, (lost(link), heard(topic)))
        check("the web link's loss went to every browser, the tab's link's to the browsers of its tab",
              [uid for uid, t, d in pushed if t == "link-notice" and "relay lost" in d[1]] == [None, None]
              and [uid for uid, t, d in pushed if t == "notice" and "relay lost" in d[1]] == [local.uid, local.uid], [(u, t) for u, t, d in pushed if d and "relay lost" in str(d)])
      finally:
        del app.link_manager.links[:]
        app.webui.server = None
        await app.link_manager.stopped()
  asyncio.run(main())


def test_who_hears_what_a_link_says(check):
  async def main():
    app = Slurp()
    async with app.run_test(size=(160, 45)) as pilot:
      try:
        await pilot.pause(0.5)
        local = app.clusters[0]
        core, pushed, server = web_runs(app)
        shell, web = links_of(app, local)
        for link in (shell, web):
          what = f"link {link.id} ({link.title})"
          before = len(pushed)
          app.link_event("failure", link, None, "wrong password from 192.0.2.7")
          app.link_event("locked", link, None, "")
          app.link_event("closed", link, None, "expired")
          app.link_event("closed", link, None, "revoked") # (said by who revoked it: not again)
          await pilot.pause(0.2)
          texts = [f"{what}: wrong password from 192.0.2.7", f"{what} locked after {share.MAX_FAILURES} wrong passwords", f"{what} takes no more logins: expired"]
          told = [n for n in notes(app) if n.startswith(what)]
          check(f"a {link.kind} link's failure, lock and end: said in the terminal, each once", told == texts, told)
          new = [(uid, topic, data) for uid, topic, data in pushed[before:] if topic in ("notice", "link-notice")]
          if link.kind == "web":
            check("…of a web link: to every browser, whatever tab it shows, with its severity and time (decision 10)",
                  new == [(None, "link-notice", (link.tab, texts[0], "warning", 8)), (None, "link-notice", (link.tab, texts[1], "error", 15)),
                          (None, "link-notice", (link.tab, texts[2], "information", 5))], new)
          else:
            check("…of a tab's link: to the browsers that show its tab", new == [(local.uid, "notice", (link.tab, texts[0], "warning")),
                  (local.uid, "notice", (link.tab, texts[1], "error")), (local.uid, "notice", (link.tab, texts[2], "information"))], new)
        orphan = share.Link("shell", "shell on gone", "a tab that is closed", lambda: ["true"], relay="ssh-j.com")
        before = len(pushed)
        app.link_event("failure", orphan, None, "wrong password")
        await pilot.pause(0.2)
        check("a link of a tab that is closed: the terminal hears it, no browser's tab does", any(n == f"link {orphan.id} (shell on gone): wrong password" for n in notes(app))
              and not [m for m in pushed[before:] if m[1] in ("notice", "link-notice")], pushed[before:])
        check("no password and no token in what was said", not any(s in repr(pushed) + repr(notes(app)) for s in (shell.password, web.password, "SECRET-TOKEN")))
      finally:
        del app.link_manager.links[:]
        app.webui.server = None
        await app.link_manager.stopped()
  asyncio.run(main())


def test_the_connection_window_counts_the_pages_of_a_web_link(check):
  async def main():
    app = Slurp()
    async with app.run_test(size=(200, 50)) as pilot:
      try:
        await pilot.pause(0.5)
        local = app.clusters[0]
        core, pushed, server = web_runs(app, {"p0": ""})
        shell, web = links_of(app, local)
        server.pages.update(p1=web.id, p2=web.id, p3=shell.id, p4="another")
        ok = await until(pilot, lambda: core.links()["pages"] == {web.id: 2})
        app.action_connection()
        shown = await until(pilot, lambda: isinstance(app.screen, ConnectionScreen) and app.screen.links_shown is not None)
        def sessions():
          return {LV.row_of(key)[1]: cells[7] for key, cells in (app.screen.links_shown or []) if LV.row_of(key)[0] == "link"}
        check("the terminal's table of links: the web link's row says how many pages of the web UI are open through it (decision 5)",
              ok and shown and sessions().get(web.id, "").endswith(" · 2 pages of the web UI open"), sessions())
        check("…a shell link's row counts none (a page cannot come through it)", "web UI" not in sessions().get(shell.id, "x"), sessions())
        server.pages.pop("p2")
        ok = await until(pilot, lambda: sessions().get(web.id, "").endswith(" · 1 page of the web UI open"), 6)
        check("…it follows: one page", ok, sessions())
        server.away = {"p1"} # (its socket dropped)
        ok = await until(pilot, lambda: "web UI" not in sessions().get(web.id, "web UI"), 6)
        check("…none with a socket: not said", ok, sessions())
        server.away = set()
        server.running = False # (the web UI stopped)
        ok = await until(pilot, lambda: "web UI" not in sessions().get(web.id, "web UI"), 6)
        check("the web UI does not run: no count", ok and app.webui.link_pages() == {}, sessions())
        app.screen.dismiss(None)
        await pilot.pause(0.2)
      finally:
        del app.link_manager.links[:]
        app.webui.server = None
        await app.link_manager.stopped()
  asyncio.run(main())

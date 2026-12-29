"""A page that was away, in a real browser (Playwright: Chromium on every run, all of --browser chromium --browser
firefox --browser webkit before a release): through a real holder to the real web UI, over a way that can be cut
(roadkit.py): nothing answers, or everything is swallowed (a phone between two networks). What is typed meanwhile:
test_web_typed.py.

What pages.py's script uses of NiceGUI and socket.io is tried here, each at least once: an update that changes it is
noticed."""
import asyncio

import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

from browserkit import PHONE, PULL # noqa: E402
from pullkit import DONE # noqa: E402
from roadkit import HIDE, pointer, silent # noqa: E402

NOTICE = "slurp is not reachable from here"


def test_a_drop_in_view(way, check):
  async def drop_in_view(w):
    await w.open()
    w.road.set("closed")
    check("the connection went: said within seconds, over the dimmed page", await w.until("document.body.classList.contains('slurp-down')", 5))
    top, bottom, height = await w.js("(() => { const r = document.getElementById('slurp-down').getBoundingClientRect(); return [r.top, innerHeight - r.bottom, r.height]; })()")
    check("…in one line, also on a phone", height < 40, height)
    check("…at the bottom; on a phone at the top: there the buttons of a dialog are at the bottom", 0 < (top if PHONE else bottom) < 20, (top, bottom))
    await w.picture("dimmed")
    await w.news("renamed")
    w.road.set("open")
    check("it is back: said", await w.shows("slurp is reachable again", 12))
    check("…the same page, with what came meanwhile", await w.same() and await w.shows("renamed") and not await w.js("document.body.classList.contains('slurp-down')"))
  way(drop_in_view)


def test_back_in_view(way, check):
  """A phone unlocked, another app left: it connects at once, not at socket.io's next try (up to 7 s apart), quietly"""
  async def back_in_view(w):
    await w.open()
    await w.js("""(() => { window.toasts = []; const say = Quasar.Notify.create;
      Quasar.Notify.create = o => { toasts.push(o.message); return say(o); }; })()""")
    await w.js("hide(true)")
    w.road.set("closed")
    await w.until("!window.socket.connected")
    await w.news("while away")
    await asyncio.sleep(9) # (its tries are seconds apart by now)
    check("away: nothing is said on a page nobody looks at", not await w.js("document.body.classList.contains('slurp-down')"))
    w.road.set("open")
    tries = w.road.sockets
    took = await w.connects("hide(false)")
    check("in view again: connected at once", took < 2500 and w.road.sockets == tries + 1, (took, w.road.sockets - tries))
    check("…the same page, with what came meanwhile", await w.shows("while away") and await w.same())
    await asyncio.sleep(1.5)
    check("…and no toast each time", await w.js("window.toasts") == [], await w.js("window.toasts"))
    await w.js("window.socket.io.reconnectionDelayMax(60000), window.socket.io.reconnectionDelay(60000), 0") # (none of its own meanwhile)
    for what, event in (("there is a network again", "new Event('online')"),
                        ("the browser shows the page as it kept it (Back)", "new PageTransitionEvent('pageshow', {persisted: true})")):
      w.road.set("closed")
      await w.until("!window.socket.connected")
      w.road.set("open")
      took = await w.connects(f"window.dispatchEvent({event})")
      check(f"{what}: connected at once too", took < 2500 and await w.same(), took)
  way(back_in_view)


def test_a_connection_that_died_unnoticed(way, check):
  """The page thinks it is connected (nothing said that it is not), slurp too: found by the silence, on its return"""
  async def died_unnoticed(w):
    await w.open()
    check("the page says now and then which messages it has (slurp keeps those after them)", await w.until("window.ackedMessageId > 1", 12))
    await w.js("hide(true)")
    w.road.set("swallows")
    await w.news("into the void")
    await asyncio.sleep(3.5)
    w.road.set("open")
    check("away over a network's change: the page still thinks it is connected", await w.js("window.socket.connected"))
    await w.js("hide(false)")
    check("in view again: a new connection, the same page; what was sent into the dead one comes again", await w.shows("into the void")
          and await w.same() and w.road.sockets == 2, w.road.sockets)
    w.road.set("closed")
    await w.until("!window.socket.connected")
    await asyncio.sleep(1)
    w.road.set("open")
    ok = await w.until("window.socket.connected", 12)
    check("…a drop after that: it reconnects by itself, as before", ok and await w.same())
    # a computer that slept with its page in view: no event says so
    before = w.road.sockets
    await w.js("(() => { const now = Date.now; Date.now = () => now.call(Date) + 3600000; })()")
    await asyncio.sleep(3)
    check("an hour's sleep: a new connection, no notice that slurp was not reachable for an hour", w.road.sockets == before + 1 and await w.same()
          and await w.js("window.socket.connected") and not await w.js(f"document.body.innerText.includes({NOTICE!r})"), w.road.sockets - before)
  way(died_unnoticed, {"SILENT = 20000": "SILENT = 3000"})


def test_what_a_page_missed_before_it_was_known_to_be_away(way, check, monkeypatch):
  """What changes in the seconds until slurp finds its connection dead goes nowhere, and may change again after them: the page
  shows it as it is when it is back"""
  from slurp.web import away
  monkeypatch.setattr(away, "RECONNECT", 5.0) # (it is found dead within 6 s)
  async def missed(w):
    from nicegui import Client
    server = w.front.server
    said = "document.querySelector('[data-testid=connection]').textContent"
    def takes(ms): # (the header's words of the tab's connection)
      server.core.rows[1]["connection"] = f"● healthy · {ms} ms"
      server.push(None, "tabs", server.core.tabs())
    await w.open()
    page = next(c for c in Client.instances.values() if c.id in server.pages)
    takes(21)
    check("the header says how the tab's connection is", await w.until(f"{said}.includes('21 ms')"))
    await w.js("hide(true)")
    w.road.set("swallows")
    takes(28)
    for _ in range(300):
      if away.away(page):
        break
      await asyncio.sleep(0.05)
    check("slurp finds the page's connection dead; what it said until then did not come", away.away(page) and "21 ms" in await w.js(said), await w.js(said))
    takes(35)
    w.road.set("open")
    await w.js("hide(false)")
    check("back: the same page, with what is so now", await w.until(f"{said}.includes('35 ms')", 12) and await w.same(), await w.js(said))
    await asyncio.sleep(1)
    check("…and not with what was so in between", "35 ms" in await w.js(said), await w.js(said))
  way(missed)


def test_a_network_that_swallows_everything(way, check):
  """NiceGUI loads the page anew when a try takes 20 s: here the browser would show its own error page, for good"""
  async def swallowed(w):
    await w.open()
    check("socket.io's own limit of a try is off", await w.until("window.socket.io.timeout() === false", 3))
    w.road.set("closed")
    await w.until("!window.socket.connected")
    w.road.set("swallows")
    before = w.road.sockets
    await asyncio.sleep(12)
    check("a try that hangs is given up for a new one", w.road.sockets - before >= 2, w.road.sockets - before)
    w.road.set("open")
    check("…so it is back soon after the network is, the same page", await w.until("window.socket.connected", 8) and await w.same())
  way(swallowed, {"SILENT = 20000": "SILENT = 3000"})


def test_only_time_in_view_counts(way, check):
  async def in_view(w):
    page = await w.open()
    w.road.set("closed")
    await w.until("!window.socket.connected")
    await w.js("hide(true)")
    await asyncio.sleep(6)
    await w.js("hide(false)")
    await asyncio.sleep(1.2)
    gone = f"document.body.innerText.includes({NOTICE!r})"
    check("in view again after minutes: not at once \"not reachable\" over the whole page", not await w.js(gone))
    check("…but once it was in view for a minute", await w.until(gone, 8))
    for scheme in ("light", "dark"):
      await w.js(f"document.body.className = document.body.className.replace(/body--(light|dark)/g, 'body--{scheme}')")
      await w.picture(f"notice-{scheme}")
      box, body = await w.js("[getComputedStyle(document.getElementById('slurp-gone')).backgroundColor, getComputedStyle(document.body).backgroundColor]")
      check(f"…its ground is the page's ({scheme})", box == body, (box, body))
    w.road.set("open")
    check("slurp answers again: the notice goes, the same page", await w.until(f"window.socket.connected && !({gone})", 12) and await w.same()
          and page is w.page)
  way(in_view, {"now - since > 60000": "now - since > 4000"})


def test_it_goes_on_asking_whether_its_page_is_there(way, check, monkeypatch):
  """Asked in the first moment of a drop the answer is yes, and NiceGUI asks no more: a page whose ticket ended after that
  stayed dimmed for good"""
  from slurp.links import holder
  monkeypatch.setattr(holder, "WEB_GRACE", 4.0)
  async def asks_again(w):
    await w.open()
    w.road.set("sockets closed")
    await w.until("!window.socket.connected")
    await asyncio.sleep(3)
    check("NiceGUI asked at once: the page is still there, nothing is loaded", await w.same())
    check("then its ticket ended: loaded anew by itself", await w.until("window.mark === undefined && window.socket", 15))
    w.road.set("open")
    check("…with its address, and it goes on", await w.until("window.socket && window.socket.connected", 15) and await w.js("location.href") == w.url,
          await w.js("location.href"))
  way(asks_again, {"LOOK = 15000": "LOOK = 3000"})


def test_a_page_whose_way_in_outlives_slurp(way, check):
  """Slurp quit and started again: a signed-in phone's page comes back by itself, as its key is good for the next slurp too
  (test_web_phones.py has it whole). Here the way in is a link that the holder still knows, which no link of a real slurp is
  then: it ends with slurp, and its page stays at "Session ended.", as at the end of this test"""
  async def started_again(w):
    await w.open()
    server, holder = w.front.server, w.front.holder
    def ended():
      server.end_link("L1")
      holder.web_ui_tickets.clear() # (the holder of the slurp before: this one does not know its tickets)
    await asyncio.to_thread(ended)
    check("slurp ends: the page says so", await w.shows("Session ended."))
    await w.js("hide(true)")
    await asyncio.sleep(1)
    check("…and stays so while nobody looks at it", await w.same())
    await w.js("hide(false)")
    ok = await w.until("window.mark === undefined && window.socket && window.socket.connected", 12)
    check("in view again, slurp is there with the same link: the page is loaded anew by itself", ok and await w.shows("daint"))
    await w.js("window.mark = 'this page'")
    await asyncio.to_thread(server.end_link, "L1")
    await w.front.command("web_unlink", link="L1")
    await w.shows("Session ended.")
    await w.js("hide(true)")
    await w.js("hide(false)")
    await asyncio.sleep(1.5)
    check("…its link ended: it stays as it is, no bare refusal in its place", await w.same() and await w.shows("Session ended."))
  way(started_again)


def test_a_page_whose_code_does_not_come(way, check, tmp_path):
  """The network went, or slurp was quit, while it was loading: NiceGUI does not begin. It stayed white, or said that it needs
  JavaScript (without Vue); the window of an iPhone's icon has no reload of its own"""
  async def half_loaded(w):
    async def page(ctx, url, answers, until):
      page = await ctx.new_page()
      await page.add_init_script(HIDE)
      for code, answer in answers.items():
        await page.route(f"**/static/{code}", answer)
      await page.goto(url, wait_until=until)
      return page
    async def opened(answers=None, url=w.url, until="load"):
      ctx = await w.browser.context()
      return await w.browser.run(lambda: page(ctx, url, answers or {}, until))
    whole = await w.open()
    (tmp_path / "saved.html").write_text(await w.browser.run(whole.content), encoding="utf-8")
    copy = await opened(url=(tmp_path / "saved.html").as_uri())
    fails = lambda route: route.abort()
    halves = {"one file of it did not come": await opened({"quasar.umd.prod.js": fails}), "nor Vue": await opened({"vue.esm-browser.prod.js": fails})}
    w.road.hangs = lambda line: b".js" in line
    halves["its scripts hang, in a network that swallows everything"] = await opened(until="commit")
    for name, w.page in halves.items():
      check(f"{name}: it says that slurp is not reachable", await w.shows(NOTICE, 15), await w.js("document.body.innerText"))
      drawn = await w.js("""new Promise((done) => { let n = 0; const frame = () => { n++; requestAnimationFrame(frame); };
        requestAnimationFrame(frame); setTimeout(() => done(n), 500); })""")
      check("…and it is drawn (WebKit draws a page that is still loading once it has enough words)", drawn > 1, drawn)
      look = await w.js("""["#slurp-gone", "#slurp-gone button"].map(e => getComputedStyle(document.querySelector(e))).map(s => [s.backgroundColor, s.borderTopStyle])""")
      check("…on a ground of its own (NiceGUI's words are under it), Reload has the frame of a button", look[0][0] == "rgb(255, 255, 255)" and look[1][1] == "solid", look)
      await w.js("hide(true)")
      await asyncio.sleep(1.5)
      await w.js("hide(false)")
      check("…also when one left it and is back", await w.shows(NOTICE, 0.3), await w.js("document.body.innerText"))
    w.page = copy
    check("a copy of a page that was saved says nothing of the kind", await w.shows("daint") and not await w.shows(NOTICE, 0.3))
    w.road.hangs = lambda line: False # (what hung stays dead)
    for name in ("nor Vue", "its scripts hang, in a network that swallows everything"):
      w.page = halves[name]
      await w.browser.run(w.page.unroute_all)
      await w.browser.run(lambda: w.page.get_by_role("button", name="Reload").click())
      check(f"{name}: Reload, and all of it comes: it is there", await w.until("window.socket && window.socket.connected", 12) and await w.shows("daint")
            and not await w.shows(NOTICE, 1))
    w.page = halves["one file of it did not come"]
    await w.browser.run(w.page.reload)
    await asyncio.to_thread(w.front.server.end_link, "L1")
    await w.front.command("web_unlink", link="L1")
    check("its link ended meanwhile: it says that", await w.shows("Session ended.", 10), await w.js("document.body.innerText"))
    w.browser.errors.clear() # (those of NiceGUI's scripts without the others)
  way(half_loaded, {"all ? 10000 : 60000": "all ? 10000 : 12000"})


def test_its_link_ended_while_it_was_away(way, check):
  """A link of an hour, a phone in a pocket: it said "slurp: this needs the link's URL, with its token" on a white page, with
  that URL in its address"""
  async def ended_meanwhile(w):
    await w.open()
    await w.js("hide(true)")
    w.road.set("closed")
    await w.until("!window.socket.connected")
    await asyncio.to_thread(w.front.server.end_link, "L1")
    await w.front.command("web_unlink", link="L1")
    w.road.set("open")
    await w.js("hide(false)")
    check("back: it says that its session ended, as a page that is looked at", await w.shows("Session ended.") and await w.same()
          and await w.js("document.body.innerText.trim().split(/\\s*\\n\\s*/)") == ["Session ended.", "Restart"], await w.js("document.body.innerText"))
    tries = w.road.sockets
    await asyncio.sleep(3)
    check("…and tries to connect no more", w.road.sockets == tries, w.road.sockets - tries)
  way(ended_meanwhile)


@pytest.mark.parametrize("kind", ["fine", "coarse"])
def test_a_reload(way, check, kind):
  """The page loaded anew is the same browser tab's, which has its shells: on a computer and on a phone. As a page goes its
  browser says that it is closed, then that it is hidden"""
  async def loaded_anew(w):
    page = await w.open(pointer(kind))
    tab = await w.js("sessionStorage.__nicegui_tab_id")
    for reload in ("a reload", "…and one more"):
      await w.js("window.mark = 'this page'")
      await w.browser.run(page.reload)
      ok = await w.until("window.mark === undefined && window.socket && window.socket.connected && window.did_handshake")
      check(f"{reload}: the same browser tab", ok and await w.js("sessionStorage.__nicegui_tab_id") == tab, (tab, await w.js("sessionStorage.__nicegui_tab_id")))
  way(loaded_anew)


@pytest.mark.parametrize("kind", ["fine", "coarse"])
@pytest.mark.parametrize("why", ["fails", "hangs"]) # (WebKit does not say that a page goes which is still loading: no pagehide)
def test_a_reload_that_did_not_come_whole(way, check, kind, why):
  """…loaded anew by the browser's own button, then by that of what it says: still the same browser tab, also on an iPhone (no
  beforeunload), and if each takes its time"""
  async def half_loaded(w):
    page = await w.open(pointer(kind), *[silent("beforeunload")] * (kind == "coarse"))
    tab, w.broken = await w.js("sessionStorage.__nicegui_tab_id"), True
    async def answer(route):
      if not w.broken:
        await route.continue_()
      elif why == "fails":
        await route.abort()
    await w.browser.run(lambda: page.route("**/static/" + {"fails": "socket.io.min.js", "hangs": "lang/*"}[why], answer)) # (nicegui.js has run by then)
    async def anew(reload):
      await w.js("window.mark = 'this page'")
      w.road.delay = 0.8 # (each way)
      await reload()
      await asyncio.sleep(2)
      w.road.delay = 0
    for _ in range(2):
      await anew(lambda: w.js("void setTimeout(() => location.reload(), 50)"))
      await w.until("window.mark === undefined && typeof TAB_ID !== 'undefined'")
      await asyncio.sleep(0.3)
    check("it says that slurp is not reachable", await w.shows(NOTICE, 8))
    w.broken = False
    await anew(lambda: w.browser.run(lambda: page.locator("#slurp-gone button").click())) # (slurp's own Reload is under it)
    ok = await w.until("window.socket && window.socket.connected && window.did_handshake", 12)
    check("Reload: it is there, the same browser tab's", ok and await w.js("sessionStorage.__nicegui_tab_id") == tab, (ok, tab, await w.js("sessionStorage.__nicegui_tab_id")))
    w.browser.errors.clear() # (NiceGUI's, without that file)
  way(half_loaded, {"all ? 10000 : 60000": "3000"})


def test_a_reload_that_was_not_announced(way, check):
  """iOS leaves beforeunload out: the page loaded anew must still be known as the same browser tab's (its shells)"""
  async def not_announced(w):
    page = await w.open(silent("beforeunload"), pointer("coarse"))
    tab = await w.js("sessionStorage.__nicegui_tab_id")
    check("in view: the page is open", tab and await w.js("sessionStorage.__nicegui_tab_closed") == "false")
    await w.browser.run(page.reload)
    ok = await w.until("window.mark === undefined && window.socket && window.socket.connected")
    check("a reload: the same browser tab", ok and await w.js("sessionStorage.__nicegui_tab_id") == tab, await w.js("sessionStorage.__nicegui_tab_id"))
    await w.js("hide(true)")
    check("out of view (a phone may throw the page away now): noted as closed", await w.js("sessionStorage.__nicegui_tab_closed") == "true")
    await w.js("hide(false)")
    check("…in view again: open", await w.js("sessionStorage.__nicegui_tab_closed") == "false")
    clients = list(w.front.server.browser_tabs.values())
    check("…slurp sees one browser tab", len(set(clients)) == 1, clients)
  way(not_announced)


def test_a_duplicate_of_a_tab_in_the_background(way, check):
  """A computer's browser copies what the tab noted into its duplicate (as into a window that a page opens): the duplicate
  is no reload of it, which would end it once both had lost their connection"""
  async def duplicated(w):
    page = await w.open(silent("beforeunload", "pagehide"), pointer("fine"))
    async def duplicate():
      async with page.expect_popup() as opened:
        await page.evaluate("window.open(location.href)")
      other = await opened.value
      await other.wait_for_function("window.socket && window.socket.connected && window.did_handshake")
      return await other.evaluate("sessionStorage.__nicegui_tab_id")
    tab = await w.js("sessionStorage.__nicegui_tab_id")
    ids = [tab, await w.browser.run(duplicate)]
    await w.js("hide(true)") # (another tab is in front)
    ids.append(await w.browser.run(duplicate))
    check("a duplicate, also of a tab that is not shown: a browser tab of its own", len(set(ids)) == 3, ids)
    # thrown away while it was not shown, to save memory: the browser says so in the next page only
    await w.browser.run(lambda: page.add_init_script("Object.defineProperty(document, 'wasDiscarded', {get: () => true})"))
    await w.browser.run(page.reload)
    ok = await w.until("window.mark === undefined && window.socket && window.socket.connected")
    check("a page that the browser threw away, loaded anew: the same browser tab", ok and await w.js("sessionStorage.__nicegui_tab_id") == tab)
  way(duplicated)


def test_a_duplicate_of_a_tab_that_stayed(way, check):
  """A script is being edited, the page reloaded or closed by mistake: the browser asks (scriptview.py), one stays. NiceGUI had
  noted then that the page is closed"""
  async def stayed(w):
    page = await w.open(pointer("fine"))
    await w.js("window.addEventListener('beforeunload', (e) => { e.preventDefault(); e.returnValue = ''; })")
    await w.browser.run(lambda: page.locator("body").click(position={"x": 5, "y": 5})) # (a browser asks only on a page that was used)
    await w.until("!navigator.userActivation || navigator.userActivation.hasBeenActive", 5)
    asked = []
    async def stay(dialog):
      asked.append(dialog.type)
      await dialog.dismiss()
    await w.browser.on(page, "dialog", lambda dialog: asyncio.ensure_future(stay(dialog)))
    await w.browser.run(lambda: page.close(run_before_unload=True))
    ok = await w.until("sessionStorage.__nicegui_tab_closed === 'false'", 5)
    check("the browser asked, one stayed: noted as open", asked == ["beforeunload"] and ok and await w.same(), (asked, await w.js("sessionStorage.__nicegui_tab_closed")))
  way(stayed)


@pytest.mark.parametrize("kind", ["fine", "coarse"])
def test_a_page_that_stays_while_it_loads(way, check, browser_name, kind):
  """…a page that works, but one of its files hangs: once it is loaded, or was stopped, it is noted as open, also where one was
  asked before that and stayed"""
  async def loading(w):
    page, hung, asked = await w.open(pointer(kind)), [], []
    async def hang(route):
      hung.append(route)
    await w.browser.run(lambda: page.route("**/*.woff2", hang))
    async def anew():
      await w.js("window.mark = 'this page'")
      await w.browser.run(lambda: page.reload(wait_until="commit"))
      ok = await w.until("window.mark === undefined && window.socket && window.socket.connected && window.did_handshake")
      check("it works, and is not loaded yet", ok and hung and await w.js("document.readyState") == "interactive", hung)
    is_open = "sessionStorage.__nicegui_tab_closed === 'false'"
    await anew()
    await w.js("window.addEventListener('beforeunload', (e) => { if (!window.stopped) { e.preventDefault(); e.returnValue = ''; } })")
    await w.browser.run(lambda: page.mouse.click(5, 5)) # (a browser asks only on a page that was used. A Locator's click waits until the page is drawn,
    # which WebKit does not do while its fonts hang, if it has less than some 200 characters)
    async def stay(dialog):
      asked.append(dialog.type)
      await dialog.dismiss()
    await w.browser.on(page, "dialog", lambda dialog: asyncio.ensure_future(stay(dialog)))
    await w.js("void setTimeout(() => location.reload(), 50)")
    await asyncio.sleep(1.5) # (one who does not stay is gone by then)
    async def loaded():
      while hung:
        await hung.pop().abort()
    await w.browser.run(loaded)
    ok = await w.until(is_open, 3)
    check("the browser asked, one stayed, and it is loaded: noted as open", asked == ["beforeunload"] and ok, (asked, await w.js("sessionStorage.__nicegui_tab_closed")))
    await w.js("window.stopped = true")
    await anew()
    await w.js("window.stop()")
    if kind == "fine" or browser_name != "webkit": # (it does not say so: a phone's stays noted as closed there)
      await asyncio.sleep(0.5)
      check("stopped: noted as open", await w.js(is_open))
  way(loading)


async def pulled_page(w):
  """A phone's page of a tab whose job list was pulled down once -> (what pulls it down, how often the list was loaded)"""
  from slurp.state import ClusterState
  core = w.front.server.core
  core.clusters[11] = ClusterState("daint", "daint")
  page = await w.open(phone=True)
  pull = lambda: w.browser.run(lambda: page.evaluate(PULL, {}))
  await pull()
  await w.until(NO_ARROW)
  await w.js("window.socket.io.reconnectionDelayMax(60000), window.socket.io.reconnectionDelay(60000), 0") # (none of its own meanwhile)
  return pull, lambda: core.calls.count(("reload", 11))

NO_ARROW, TURNS = f"({DONE})()", """document.querySelector("#slurp-pull")?.dataset.is === "asked\""""


def test_pulled_down_without_a_connection(way, check):
  """A view that is pulled down on a phone (web/pull.py) while slurp does not answer: it connects at once, then loads again.
  Where the page says that slurp is not there, a pull is a tap on its Reload"""
  async def pulled_down(w):
    pull, loads = await pulled_page(w)
    check("connected: loaded again", loads() == 1, loads())
    w.road.set("closed")
    await w.until("document.body.classList.contains('slurp-down')")
    w.road.set("open")
    await asyncio.sleep(1)
    check("the page is dimmed", not await w.js("window.socket.connected") and loads() == 1, loads())
    await pull()
    check("pulled down: connected at once, and loaded again", await w.until("window.socket.connected", 2.5) and await w.until(NO_ARROW, 5) and loads() == 2 and await w.same(), loads())
    w.road.set("closed")
    await w.until("document.body.classList.contains('slurp-down')")
    await pull()
    await asyncio.sleep(1)
    check("no way to slurp: the arrow turns, nothing is loaded", await w.js(TURNS) and loads() == 2, loads())
    check("…until the page says so", await w.shows(NOTICE, 8) and await w.until(NO_ARROW, 3), await w.js("document.body.innerText"))
    w.road.set("sockets closed") # (it stays there)
    under = await w.js("(document.body.style.minHeight = '3000px', window.scrollTo(0, 300), window.scrollY)")
    await pull()
    anew = await w.until("window.mark === undefined && document.readyState !== 'loading'", 10)
    w.road.set("open")
    check("that pulled down, over a page that is scrolled: its Reload", under > 200 and anew and await w.until("window.socket && window.socket.connected && window.did_handshake", 15), (under, anew))
  way(pulled_down, {"now - since > 60000 && !box": "now - since > 4000 && !box"})


def test_pulled_down_over_a_dead_connection(way, check):
  """…that died, and nobody noticed: what the pull asked for is asked again over the new one"""
  async def pulled_down(w):
    pull, loads = await pulled_page(w)
    w.road.set("swallows")
    w.road.set("open")
    await pull()
    check("the arrow turns", await w.js(TURNS) and loads() == 1, loads())
    check("…until there is a new connection, and it is loaded again", await w.until(NO_ARROW, 15) and loads() == 2 and await w.same(), loads())
  way(pulled_down, {"SILENT = 20000": "SILENT = 3000"})

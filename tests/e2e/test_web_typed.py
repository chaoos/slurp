"""What is typed in a browser gets to slurp whole, and what one sees is what a button takes: over a slow way (a phone's data,
Tailscale through a relay), and over a connection that has died before anyone noticed (a tunnel, a phone between two
networks). An editor of NiceGUI's says only what changes, by its place in the text: one of these lost, or slurp's older text
put over what is just being typed, and Save writes a garbled script. And what does something (a tap, a command in a shell)
while slurp is not reachable is not done later. In a real browser, over roadkit.py's road."""
import asyncio
import json
import os
from dataclasses import replace

import pytest

pytest.importorskip("nicegui")
pytest.importorskip("playwright")

from browserkit import PHONE # noqa: E402

SCRIPT = "#!/bin/bash\n#SBATCH --nodes=1\n#SBATCH --mem=8\n#SBATCH --time=00:10:00\nsrun ./app --input a.h5\nsrun ./post --input b.h5\n"
APP, POST = 4, 5 # (the lines typed at)


async def on_web(fn):
  """fn() on the web UI's own loop -> its result"""
  from nicegui import core
  async def step():
    return fn()
  return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(step(), core.loop))


def local_tab(w):
  """The tab of this machine, open in the terminal too (a browser opens it first), whose files can be read"""
  from slurp.state import ClusterState
  core = w.front.server.core
  core.rows[0] = dict(core.rows[0], in_tui=True)
  core.clusters[10] = ClusterState("Local")


class Editing:
  """A script opened in the page and being edited"""

  def __init__(self, w, path):
    self.w, self.path = w, path

  async def open(self, edit=True):
    from nicekit import of_page
    from slurp.web.view import TabPanel
    local_tab(self.w)
    self.page = page = await self.w.open()
    self.keys = page.keyboard
    self.lines = page.locator(".slurp-script-text .cm-line")
    panel = await on_web(lambda: of_page(TabPanel))
    def opened():
      with panel.view.client:
        panel.open_path(str(self.path))
    await on_web(opened)
    def checked(): # (what the file is is asked first; Edit needs a check's findings)
      self.view = panel.views[f"path {self.path}"][2]
      return self.view is not None and self.view.ctx is not None and self.view.findings
    for _ in range(100):
      if await on_web(checked):
        break
      await asyncio.sleep(0.1)
    if edit:
      await self.press("Edit")
      await self.w.browser.run(lambda: self.button("Save").wait_for())
    return self

  def button(self, name):
    return self.page.get_by_role("button", name=name, exact=True)

  async def stays(self):
    """Asked by the browser whether to leave the page, one stays -> what it asked"""
    asked = []
    async def stay(dialog):
      asked.append(dialog.type)
      await dialog.dismiss()
    await self.w.browser.on(self.page, "dialog", lambda dialog: asyncio.ensure_future(stay(dialog)))
    return asked

  async def press(self, name):
    await self.w.browser.run(lambda: self.button(name).click())

  async def at_end_of(self, line):
    await self.w.browser.run(lambda: self.lines.nth(line).click())
    # (a tap moves the browser's caret, the editor hears of it a moment later: End would go from the line where it was)
    await self.w.until(f"(({{state: s}}) => s.doc.lineAt(s.selection.main.head).number)(getElement({self.view.editor.id}).editor) === {line + 1}", 5)
    for _ in range(3): # (on a phone the lines wrap: first to the end of what is in one row)
      await self.w.browser.run(lambda: self.keys.press("End"))

  async def type(self, text, delay=20):
    await self.w.browser.run(lambda: self.keys.type(text, delay=delay))

  async def key(self, name):
    await self.w.browser.run(lambda: self.keys.press(name))
    await asyncio.sleep(0.2) # (CodeMirror waits on Android for what the phone's keyboard makes of Enter)

  async def seen(self):
    """The text as the browser shows it"""
    return await self.w.js("[...document.querySelectorAll('.slurp-script-text .cm-line')].map(l => l.textContent).join('\\n')")

  async def slurps(self):
    return await on_web(self.view.current_text)

  async def saved(self):
    await self.press("Save")
    for _ in range(60):
      if await on_web(lambda: self.view.saved_text == self.view.current_text()):
        break
      await asyncio.sleep(0.1)
    return self.path.read_text()

  async def same(self, check, what, wanted):
    """The browser, slurp and (saved) the file have that text"""
    seen, slurps = await self.seen(), await self.slurps()
    check(f"{what}: the editor has what was typed", seen == wanted, seen)
    check("…slurp has it too", slurps == wanted, slurps)
    saved = await self.saved()
    check("…and Save writes just that", saved == wanted, saved)


# (in the page) what the browser copies, as window.copied
COPIES = """document.addEventListener("copy", () => { const t = document.activeElement;
  window.copied = "selectionStart" in t ? t.value.slice(t.selectionStart, t.selectionEnd) : String(getSelection()); }, true)"""


async def give_up(w, e, ticket="live"):
  """slurp has the page no more, which is away (for more than five minutes; ticket "ended": slurp was started again)"""
  from nicegui import Client
  await on_web(lambda: Client.instances[e.view.client.id].delete())
  if ticket == "ended":
    w.front.holder.web_ui_tickets.clear()


@pytest.fixture
def script(tmp_path):
  path = tmp_path / "job.sh"
  path.write_text(SCRIPT)
  return path


def test_a_script_over_a_slow_way(way, check, script):
  """While one types the lines are marked by what the checks find (a pause of 0.6 s each time)"""
  async def slow(w):
    e = await Editing(w, script).open()
    w.road.delay = 0.15
    await e.at_end_of(APP)
    words = [" --epochs", " 10", " --lr", " 0.1", " --name", " first"]
    for word in words:
      await e.type(word, delay=110)
      await asyncio.sleep(0.7)
    await asyncio.sleep(1.5)
    check("the marks came meanwhile", await w.js("document.querySelectorAll('.slurp-script-text .cm-line.bg-red-1, .slurp-script-text .cm-line.bg-amber-1').length") > 0)
    await e.same(check, "typed over a slow way", SCRIPT.replace("a.h5", "a.h5" + "".join(words)))
    # what slurp puts into the editor while letters are under way: the browser's text is the one that counts after it
    await e.at_end_of(POST)
    def put():
      e.view.set_editor(e.view.current_text().replace("#SBATCH --nodes=1\n", ""))
    await asyncio.gather(e.type(" --plot --all", delay=40), on_web(put))
    await asyncio.sleep(1.5)
    seen, slurps = await e.seen(), await e.slurps()
    check("slurp changed the text while one typed: both have the same one", seen == slurps and "--nodes" not in seen and "srun ./post --input b.h5" in seen, (seen, slurps))
  way(slow)


def test_a_script_typed_in_a_tunnel(way, check, script, monkeypatch):
  """In view all the time: nothing says for seconds that the connection is gone (18 s; here 6), and one types on, also once
  the page says so"""
  from slurp.web import away
  monkeypatch.setattr(away, "RECONNECT", 5.0)
  async def tunnel(w):
    e = await Editing(w, script).open()
    await e.at_end_of(APP)
    await e.type(" --epochs 10")
    await asyncio.sleep(1)
    w.road.set("swallows")
    await e.type(" --lr 0.1")
    check("typed as the connection is gone: the page does not know it yet", await w.js("window.socket.connected"))
    ok = await w.until("!window.socket.connected", 12)
    await e.type(" --amp")
    await e.key("Enter")
    await e.type("echo done")
    await asyncio.sleep(1.5)
    w.road.set("open")
    ok = ok and await w.until("window.socket.connected", 15)
    check("back: the same page", ok and await w.same())
    await e.at_end_of(POST + 1)
    await e.type(" --plot")
    await asyncio.sleep(1.5)
    await e.same(check, "typed in a tunnel", SCRIPT.replace("a.h5", "a.h5 --epochs 10 --lr 0.1 --amp\necho done").replace("b.h5", "b.h5 --plot"))
  way(tunnel, {"SILENT = 20000": "SILENT = 3000"})


def test_a_tap_in_a_script_as_its_findings_are_marked(way, check, script, monkeypatch):
  """They are marked about a second after one stops typing, which is when one taps elsewhere. On a touch screen the editor hears of a
  tap by an event after it; the marks that came before that put the caret back to its old line, and what was typed then stood there"""
  from slurp.web import findings_list
  async def tapped_meanwhile(w):
    e = await Editing(w, script).open()
    editor = e.view.editor
    def marking(line): # (what slurp sends the page to mark that line)
      sent, found = [], e.view.findings[0]
      with monkeypatch.context() as m:
        m.setattr(type(editor.client), "run_javascript", lambda self, code, **_: sent.append(code))
        findings_list.mark_lines(editor, [replace(found, line=line)])
      return sent
    caret = f"getElement({editor.id}).editor.state.selection.main.head"
    for line, marked in ((APP, 3), (1, 4), (POST, 2), (2, 5)):
      sent = await on_web(lambda marked=marked: marking(marked))
      await w.js(f"document.addEventListener('click', () => {json.dumps(sent)}.forEach(code => new Function(code)()), {{capture: true, once: true}})")
      await w.browser.run(lambda line=line: e.lines.nth(line).click())
      there = await w.until(f"getElement({editor.id}).editor.state.doc.lineAt({caret}).number === {line + 1}", 2)
      check(f"line {line + 1} tapped as the findings are marked: the caret is there", there, await w.js(caret))
      check("…they are marked", await w.until(f"document.querySelectorAll('.slurp-script-text .cm-line')[{marked - 1}].matches('[class*=bg-]')", 2))
  way(tapped_meanwhile)


def test_a_script_typed_as_the_network_went(way, check, script):
  """…then the phone was locked: only keys that are no letters (Enter, Tab), and nothing typed after it"""
  async def locked(w):
    e = await Editing(w, script).open()
    await e.at_end_of(APP)
    w.road.set("swallows")
    await e.key("Enter")
    await e.key("Tab")
    await w.js("hide(true)")
    await asyncio.sleep(3.5)
    w.road.set("open")
    await w.js("hide(false)")
    check("back: the same page", await w.until("window.socket.connected", 12) and await w.same())
    await asyncio.sleep(0.5)
    seen = await e.seen()
    check("the editor has a new line, indented", seen.splitlines()[APP + 1].isspace(), seen)
    await e.same(check, "typed as the network went", seen)
  way(locked, {"SILENT = 20000": "SILENT = 3000"})


def test_a_field_typed_as_the_network_went(way, check, tmp_path):
  """A field says the whole of what is in it with each letter: the last one lost, a button takes less than one sees"""
  for name in ("results", "results-new"):
    (tmp_path / name).mkdir()
    (tmp_path / name / f"a_file_of_{name}.txt").write_text("x\n")
  async def typed(w):
    local_tab(w)
    page = await w.open()
    field = page.locator(".q-dialog input")
    if PHONE: # (there it is in ⋮)
      await w.browser.run(lambda: page.get_by_test_id("tab-actions").filter(visible=True).click())
      await w.browser.run(lambda: page.get_by_test_id("tab-action-directory").filter(visible=True).click())
    else:
      await w.browser.run(lambda: page.get_by_role("button", name="Open a directory…").filter(visible=True).first.click())
    await w.browser.run(lambda: field.fill(str(tmp_path / "results")))
    await asyncio.sleep(0.5)
    w.road.set("swallows")
    await w.browser.run(lambda: page.keyboard.type("-new", delay=20))
    await w.js("hide(true)")
    await asyncio.sleep(3.5)
    w.road.set("open")
    await w.js("hide(false)")
    check("back: the same page", await w.until("window.socket.connected", 12) and await w.same())
    check("the field shows what was typed", await w.browser.run(field.input_value) == str(tmp_path / "results-new"))
    await w.browser.run(lambda: page.locator(".q-dialog").get_by_role("button", name="Open", exact=True).click())
    check("Open opens that directory", await w.shows("a_file_of_results-new", 10), await w.js("document.body.innerText"))
  way(typed, {"SILENT = 20000": "SILENT = 3000"})



@pytest.mark.parametrize("ticket", ["ended", "live"]) # (slurp was started again; another tab of this browser is open)
def test_a_page_that_slurp_gave_up_shows_what_was_not_saved(way, check, script, ticket):
  """It was away for more than five minutes: such a page is loaded anew, but not with the edits in it. The browser asked
  whether to leave it, and again with each try, on a page that was dimmed for good; an iPhone's does not even ask"""
  async def given_up(w):
    e = await Editing(w, script).open()
    asked = await e.stays()
    await e.at_end_of(APP)
    await e.type(" --an-hour-of-work")
    await w.until("window.slurpUnsaved().length")
    if ticket == "live": # (a window of slurp's is open: Quasar's takes the focus back from what is beside it)
      await e.press("Done")
      await w.browser.run(e.page.locator(".q-dialog").get_by_text("Leave without saving?").wait_for)
    await w.js("hide(true)")
    w.road.set("closed")
    await w.until("!window.socket.connected")
    await give_up(w, e, ticket)
    w.road.set("open")
    await w.js("hide(false)")
    text = e.page.locator("#slurp-gone textarea")
    check("back: the page says that it has ended", await w.shows("This page has ended", 10), await w.js("document.body.innerText"))
    check("…and shows the script as it was edited, by its path", "a.h5 --an-hour-of-work\n" in await w.browser.run(text.input_value) and await w.shows(str(script)))
    await w.picture(f"edits-of-a-page-given-up-{ticket}")
    await asyncio.sleep(3)
    check("the browser asked nothing, nothing is loaded", not asked and await w.same(), asked)
    button = lambda name: e.page.locator("#slurp-gone").get_by_role("button", name=name)
    await w.browser.run(button("Reload").click)
    await asyncio.sleep(1)
    check("Reload before they were copied: the browser asks", asked == ["beforeunload"] and await w.same(), asked)
    await w.js(COPIES)
    await w.browser.run(button("Copy").click)
    check("Copy: all of it", await w.shows("Copied") and await w.js("window.copied") == await w.browser.run(text.input_value), await w.js("window.copied"))
    await w.browser.run(button("Reload").click)
    check("Reload after that: loaded anew, without a question", await w.until("window.mark === undefined && window.socket && window.socket.connected", 15)
          and len(asked) == 1, asked)
  way(given_up)


def test_a_link_that_ends_while_one_edits(way, check, script):
  """The page in view was worse off than one that was away: "Session ended." stood in place of the edits"""
  async def ended(w):
    e = await Editing(w, script).open()
    await e.at_end_of(APP)
    await e.type(" --an-hour-of-work")
    await w.until("window.slurpUnsaved().length")
    server = w.front.server
    await asyncio.to_thread(server.end_link, "L1")
    await w.front.command("web_unlink", link="L1")
    text = e.page.locator("#slurp-gone textarea")
    check("the page says that it has ended", await w.shows("This page has ended"), await w.js("document.body.innerText"))
    check("…and shows the script as it was edited", "a.h5 --an-hour-of-work\n" in await w.browser.run(text.input_value))
    check("slurp heard that it was told", server.told == (1, 1), server.told)
    await asyncio.sleep(1)
    tries = w.road.sockets
    await asyncio.sleep(3)
    check("it stays so, and tries to connect no more", w.road.sockets == tries and await w.same() and await w.browser.run(text.is_visible), w.road.sockets - tries)
    for name in ("Copy", "Reload"):
      await w.browser.run(e.page.locator("#slurp-gone").get_by_role("button", name=name).click)
    check("Reload, once they are copied: what the page says without edits, not the refusal at the address of a link that ended", await w.shows("Session ended.") and await w.same(),
          await w.js("document.body.innerText"))
  way(ended)


def test_edits_that_slurp_never_heard_of(way, check, script):
  """The first letters since Edit, typed as the connection went: slurp cannot say that they are not saved"""
  async def unheard(w):
    e = await Editing(w, script).open()
    await e.at_end_of(APP)
    check("nothing is edited yet", await w.js("window.slurpUnsaved().length") == 0)
    w.road.set("swallows")
    await e.type(" --an-hour-of-work")
    check("the page knows of them, slurp does not", await w.js("window.slurpUnsaved().length") == 1 and await e.slurps() == SCRIPT)
    await w.js("hide(true)")
    await asyncio.sleep(3.5)
    w.road.set("closed") # (the dead connection ends, as when a phone finds another network)
    await give_up(w, e)
    w.road.set("open")
    await w.js("hide(false)")
    check("the page was given up: it shows them", await w.shows("This page has ended", 10) and "a.h5 --an-hour-of-work\n" in await w.browser.run(e.page.locator("#slurp-gone textarea").input_value),
          await w.js("document.body.innerText.slice(0, 200)"))
  way(unheard, {"SILENT = 20000": "SILENT = 3000"})


def test_a_minute_without_slurp_while_one_edits(way, check, script):
  """The notice that is over the page then has Reload, which loses them (an iPhone's browser does not ask): it shows them, and
  says that they stay"""
  async def minute(w):
    e = await Editing(w, script).open()
    await e.at_end_of(APP)
    await e.type(" --an-hour-of-work")
    await w.until("window.slurpUnsaved().length")
    w.road.set("closed")
    text = e.page.locator("#slurp-gone textarea")
    check("a notice, with the edits", await w.shows("stay on this page until you reload it", 12) and "a.h5 --an-hour-of-work\n" in await w.browser.run(text.input_value),
          await w.js("document.body.innerText.slice(0, 200)"))
    await w.picture("a-minute-with-edits")
    asked = await e.stays()
    button = lambda name: e.page.locator("#slurp-gone").get_by_role("button", name=name)
    await w.browser.run(button("Reload").click)
    await asyncio.sleep(1)
    check("Reload: the browser asks, one stays (what follows is as if one had not pressed it)", asked == ["beforeunload"] and await w.same(), asked)
    await w.js(COPIES)
    await w.browser.run(button("Copy").click)
    check("…to copy", await w.shows("Copied") and "a.h5 --an-hour-of-work\n" in (await w.js("window.copied") or ""), await w.js("window.copied"))
    w.road.set("open")
    check("slurp answers again: the notice goes, the same page", await w.until("window.socket.connected && !document.getElementById('slurp-gone')", 12) and await w.same())
    check("copied is not saved: the browser asks about them again", await w.js("window.slurpUnsaved().length") == 1)
    await e.at_end_of(POST)
    await e.type(" --plot")
    await asyncio.sleep(1.5)
    await e.same(check, "typed on", SCRIPT.replace("a.h5", "a.h5 --an-hour-of-work").replace("b.h5", "b.h5 --plot"))
    check("saved: nothing is left to ask about", await w.until("!window.slurpUnsaved().length", 3))
    await e.at_end_of(APP)
    await e.type(" --more")
    await w.until("window.slurpUnsaved().length")
    core = w.front.server.core
    del core.rows[0] # (its tab is closed: what was edited there is asked about by slurp then)
    w.front.server.push(None, "tabs", core.tabs())
    check("…nor of a tab that was closed", await w.until("!window.slurpUnsaved().length", 5))
  way(minute, {"now - since > 60000": "now - since > 3000"})


def test_reload_while_it_connects_and_one_stays(way, check, script):
  """Reload stops all that loads: in Firefox the try to connect too, and nobody is told. The page came back after 25 seconds"""
  async def connecting(w):
    e = await Editing(w, script).open()
    asked = await e.stays()
    await e.at_end_of(APP)
    await e.type(" --an-hour-of-work")
    await w.until("window.slurpUnsaved().length")
    w.road.set("closed")
    check("a notice, with the edits", await w.shows("stay on this page until you reload it", 12), await w.js("document.body.innerText.slice(0, 200)"))
    w.road.delay = 1.5 # (each way)
    w.road.set("open")
    ok = await w.until("window.socket.io.engine && window.socket.io.engine.readyState === 'opening'", 12)
    await w.browser.run(e.page.locator("#slurp-gone").get_by_role("button", name="Reload").click)
    await asyncio.sleep(1)
    w.road.delay = 0
    check("Reload while it connects, one stays: it is back soon, the same page", ok and asked == ["beforeunload"] and await w.until("window.socket.connected", 10) and await w.same(), (ok, asked))
  way(connecting, {"now - since > 60000": "now - since > 3000"})


def test_undo_goes_back_to_the_file(way, check, script):
  """…and not beyond: that slurp put the text in is no edit; undone once too often, the editor was empty, and Save wrote that"""
  async def undone(w):
    e = await Editing(w, script).open()
    await e.at_end_of(APP)
    await e.type(" --x")
    for _ in range(3):
      await e.key("ControlOrMeta+z")
    check("the script as it is in the file", await e.seen() == SCRIPT, await e.seen())
    await e.key("ControlOrMeta+Shift+z")
    check("…and Redo brings the word back", "a.h5 --x" in await e.seen(), await e.seen())
    await e.same(check, "after Undo and Redo", SCRIPT.replace("a.h5", "a.h5 --x"))
  way(undone)


def test_a_long_script_typed_in_a_tunnel(way, check, script):
  """slurp takes 1 MB in one message at most: with all of such a script in one the page connected and was hung up on, again and
  again"""
  long = SCRIPT + "".join(f"# {i:05} a comment, as long as a line of a script that somebody else's program wrote\n" for i in range(12000))
  script.write_text(long)
  async def tunnel(w):
    e = await Editing(w, script).open()
    await e.at_end_of(APP)
    w.road.set("swallows")
    await e.type(" --amp")
    await w.js("hide(true)")
    await asyncio.sleep(3.5)
    w.road.set("open")
    await w.js("hide(false)")
    check("back: the same page", await w.until("window.socket.connected", 12) and await w.same())
    tries = w.road.sockets
    await asyncio.sleep(3)
    check("…and it stays connected", await w.js("window.socket.connected") and w.road.sockets == tries, w.road.sockets - tries)
    await e.at_end_of(POST)
    await e.type(" --plot")
    await asyncio.sleep(1.5)
    want = long.replace("a.h5", "a.h5 --amp").replace("b.h5", "b.h5 --plot")
    slurps, saved = await e.slurps(), await e.saved()
    check("slurp has all of it, as typed", 1e6 < len(long) < 1 << 20 and slurps == want, (len(slurps), len(want))) # (it reads 1 MiB of a script)
    check("…and the file", saved == want, (len(saved), len(want)))
  way(tunnel, {"SILENT = 20000": "SILENT = 3000"})


def test_a_log_scrolled_as_the_network_went(way, check, tmp_path):
  """What is in sight is said only as it changes: at the end of what is loaded one cannot scroll on, and nothing more came"""
  log = tmp_path / "run.txt"
  log.write_text("".join(f"line {i} of a long file\n" for i in range(60000)))
  async def scrolled(w):
    from nicekit import of_page
    from slurp.web.view import TabPanel
    local_tab(w)
    await w.open()
    panel = await on_web(lambda: of_page(TabPanel))
    def opened():
      with panel.view.client:
        panel.open_path(str(log))
    await on_web(opened)
    async def loaded():
      view = await on_web(lambda: panel.views[f"path {log}"][2])
      return len(view.lines) if view is not None else 0
    check("the start of the file", await w.shows("line 3 of a long file", 10))
    await asyncio.sleep(1)
    before = await loaded()
    w.road.set("swallows")
    await w.js("[...document.querySelectorAll('.slurp-pager')].find(e => e.offsetParent).scrollTop = 1e9")
    await w.js("new Promise(r => setTimeout(r, 1000))")
    await w.js("hide(true)")
    await asyncio.sleep(3.5)
    check("scrolled to the end of what is loaded, which slurp does not know", await loaded() == before, (before, await loaded()))
    w.road.set("open")
    await w.js("hide(false)")
    check("back: the same page", await w.until("window.socket.connected", 12) and await w.same())
    for _ in range(50):
      if await loaded() > before:
        break
      await asyncio.sleep(0.1)
    check("what comes after it is loaded, without another scroll", await loaded() > before, (before, await loaded()))
  way(scrolled, {"SILENT = 20000": "SILENT = 3000"})


# ---- what does something while slurp is not reachable: not done, also not later
async def not_reachable(w):
  """The way is cut, and the page says so"""
  w.road.set("closed")
  assert await w.until("document.body.classList.contains('slurp-down')", 5)


async def tapped(w, button):
  """The button tapped (clicked) as far as it takes one; then by the keyboard, as one that has the focus"""
  try:
    await w.browser.run(lambda: button.click(timeout=1000))
    return True
  except Exception: # (Playwright's: something else gets it)
    return False
  finally:
    await w.browser.run(button.focus)
    await w.browser.run(lambda: w.page.keyboard.press("Enter"))


def test_a_tap_as_the_page_connects(way, check):
  """A phone just unlocked, whose page connects again: nothing on it says so, and what one taps is done. In the first moment of a
  drop nothing says so either; but then the page is dimmed, or locked, and it is not done when slurp is back"""
  async def early(w):
    local_tab(w)
    page = await w.open()
    dialog = "document.querySelector('.q-dialog__inner > *')"
    at = await w.browser.run(page.locator('[data-testid^="help-"]').filter(visible=True).first.bounding_box)
    x, y = at["x"] + at["width"] / 2, at["y"] + at["height"] / 2
    tap = lambda: w.browser.run(lambda: page.touchscreen.tap(x, y) if PHONE else page.mouse.click(x, y)) # (at once: a button's own waits for it to stand still)
    dimmed = "document.body.classList.contains('slurp-down')"
    async def dropped():
      w.road.set("closed")
      await w.until("!window.socket.connected")
    await w.js(f"""window.down = 0; new MutationObserver(() => {{ window.down += {dimmed}; }}).observe(document.body, {{attributes: true, attributeFilter: ["class"]}})""")
    for _ in range(5): # (again where all that took a second, as on a busy machine: the page is dimmed then)
      await dropped()
      await w.js("hide(true)")
      await asyncio.sleep(1)
      w.road.set("held") # (it is connected after the tap, however long that takes)
      await w.js(f"window.down = {dimmed}; hide(false)")
      await tap()
      before = await w.js("!window.socket.connected && !window.down")
      w.road.set("open")
      await w.until("window.socket.connected", 12)
      await asyncio.sleep(1.5)
      if not await w.js("window.down"):
        break
    check("tapped before it is connected, on a page that looks as ever", before and not await w.js("window.down"))
    check("…it is done once it is", await w.until(dialog, 5) and await w.same())
    await w.browser.run(lambda: page.locator(".q-dialog").get_by_role("button", name="Close").first.click())
    await w.until(f"!{dialog}")
    await asyncio.sleep(0.5)

    await dropped()
    await tap()
    check("tapped as the connection went, before the page is dimmed", not await w.js(dimmed) and await w.until(dimmed, 4))
    w.road.set("open")
    check("back: the same page", await w.until("window.socket.connected", 12) and await w.same())
    await asyncio.sleep(1.5)
    check("…it is not done", not await w.js(f"!!{dialog}"))

    await dropped()
    await tap()
    await w.js("hide(true)")
    await asyncio.sleep(1)
    w.road.set("open")
    await w.js("hide(false)")
    check("tapped, then locked at once; back: the same page", await w.until("window.socket.connected", 12) and await w.same())
    await asyncio.sleep(1.5)
    check("…it is not done", not await w.js(f"!!{dialog}"))
  way(early)


def test_submit_while_slurp_is_not_reachable(way, check, script, tmp_path, monkeypatch):
  """Tapped, then given up: no job may be submitted when slurp is back, minutes later"""
  calls, sbatch = tmp_path / "calls", tmp_path / "bin" / "sbatch"
  sbatch.parent.mkdir()
  calls.write_text("")
  sbatch.write_text(f'#!/bin/sh\necho "$@" >> {calls}\necho "Submitted batch job 4711"\n')
  sbatch.chmod(0o755)
  monkeypatch.setenv("PATH", f"{sbatch.parent}:{os.environ['PATH']}")
  submitted = lambda: "job.sh" in calls.read_text()
  async def submit(w):
    e = await Editing(w, script).open(edit=False)
    dialog = e.page.locator(".q-dialog")
    in_dialog = lambda name: dialog.get_by_role("button", name=name, exact=True)
    await w.browser.run(lambda: e.page.get_by_role("button", name="Submit…").filter(visible=True).first.click())
    await w.browser.run(in_dialog("Submit").wait_for)
    await asyncio.sleep(0.5)
    await not_reachable(w)
    check("not reachable: a dialog's button takes no tap, as the page's", not await tapped(w, in_dialog("Submit")))
    await w.picture("dialog-while-not-reachable")
    await tapped(w, in_dialog("Cancel"))
    w.road.set("open")
    check("back: the same page", await w.until("window.socket.connected", 15) and await w.same())
    await asyncio.sleep(2)
    check("nothing was submitted", not submitted(), calls.read_text())
    await w.browser.run(lambda: in_dialog("Submit").click())
    for _ in range(50):
      if submitted():
        break
      await asyncio.sleep(0.1)
    check("now it is", calls.read_text().count("job.sh") == 1, calls.read_text())
  way(submit)


def test_a_shell_while_slurp_is_not_reachable(way, check, tmp_path, monkeypatch):
  """"cd" typed as the connection dies is lost: what is typed after it must not run where one was before"""
  from slurp.web import away
  monkeypatch.setattr(away, "RECONNECT", 5.0)
  (tmp_path / "old_run").mkdir()
  (tmp_path / "results.tmp").write_text("the results\n")
  async def shell(w):
    from nicegui import background_tasks
    from nicekit import of_page
    from slurp.web.shells import open_in
    from slurp.web.view import TabPanel
    local_tab(w)
    page = await w.open()
    panel = await on_web(lambda: of_page(TabPanel))
    def opened():
      with panel.view.client:
        background_tasks.create(open_in(panel, ["sh", "-c", f"cd {tmp_path}; PS1='$ ' exec bash --norc -i"], "sh"), name="sh")
    await on_web(opened)
    term = page.locator(".slurp-term .xterm:visible")
    prompt = lambda n: f"[...document.querySelectorAll('.slurp-term .xterm-rows > div')].filter(l => l.textContent.trim().startsWith('$')).length >= {n}"
    check("a shell", await w.until(prompt(1), 10))
    type_ = lambda text: w.browser.run(lambda: page.keyboard.type(text, delay=20))
    await w.browser.run(term.click)
    await type_("pwd\n")
    await w.until(prompt(2))
    w.road.set("swallows")
    await type_("cd old_run\n")
    size = page.viewport_size # (…and the phone is turned, or its keyboard goes)
    await w.browser.run(lambda: page.set_viewport_size({"width": size["width"] * 2 // 3, "height": size["height"] * 2 // 3}))
    await asyncio.sleep(0.5)
    check("typed as the connection is gone: the page does not know it yet", await w.js("window.socket.connected"))
    check("then it does", await w.until("!window.socket.connected", 12))
    await type_("rm -f *.tmp\n")
    w.road.set("open")
    check("back: the same page", await w.until("window.socket.connected", 12) and await w.same())
    await asyncio.sleep(1.5)
    check("what was typed after the lost command did not run", (tmp_path / "results.tmp").exists())
    await type_("stty size > it_goes_on\n")
    await asyncio.sleep(1)
    seen = await w.js("(() => { const t = Object.values(window.slurpShells)[0].terminal; return t.rows + ' ' + t.cols; })()")
    shell = (tmp_path / "it_goes_on").read_text().strip() if (tmp_path / "it_goes_on").exists() else None
    check("the shell goes on, as high and wide as its terminal is now", shell == seen, (shell, seen))
  way(shell, {"SILENT = 20000": "SILENT = 3000"})
